"""The Algorithm Lab scene: a guided, self-narrating story in three steps.

1. **Build a maze** - a generator carves the maze cell by cell (one big pane).
2. **Race the algorithms** - 1-4 solvers race from START to GOAL on identical
   copies of the maze, one explored cell each per tick.
3. **Compare results** - two honest awards (shortest/cheapest route and fewest
   cells explored) plus a generated summary sentence.

On entry everything autoplays at a watchable pace, with a caption bar that
explains what is on screen. The panel on the right groups the controls (Maze,
Racers, Playback); keyboard shortcuts live in a "?" overlay.

Work per frame is bounded: ticks run in batches until the speed's quota or a
small time budget is used, then the async main loop gets control back (the
same code runs in WebAssembly, 3-5x slower). Maze views repaint only the cells
that changed; the control panel is cached and redrawn only when it changes.
"""

from __future__ import annotations

import math
import random
import time

import pygame

from maze_rescue.algorithms import GENERATORS, SOLVERS
from maze_rescue.app import App, Scene
from maze_rescue.config import IS_WEB
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.lab import story, style
from maze_rescue.lab.controls import PushButton, Segmented, Selector, SolverCard, Toggle, Widget
from maze_rescue.lab.renderer import GenerationPainter, MazeView, SolvePainter, cell_size_for
from maze_rescue.lab.runner import AlgorithmRun, GenerationRun, Race, make_terrain
from maze_rescue.lab.story import Phase, Summary

SIZES: list[tuple[str, int, int]] = [("Small", 13, 13), ("Medium", 21, 21), ("Large", 31, 31)]
DEFAULT_SIZE = 1
DEFAULT_RACE = ("bfs", "dfs", "astar")
DEFAULT_GENERATOR = "prim"
MAX_PANES = 4
BRAID = 0.6
SPEEDS: list[tuple[str, float]] = [("Slow", 0.4), ("Normal", 1.0), ("Fast", 3.0), ("Max", 10.0)]
DEFAULT_SPEED = 1
GEN_SECONDS = 7.0
"""How long building the maze takes at Normal speed, whatever the generator or size."""
RACE_SECONDS = 9.0
"""Roughly how long a race over the whole maze takes at Normal speed."""
COUNTDOWN = 3.0
"""Seconds on the start line before an autoplaying race begins."""
TIP_SECONDS = 12.0
FRAME_BUDGET = 0.005 if IS_WEB else 0.0025
"""Seconds of algorithm work per frame before yielding back to the main loop."""
BATCH = {Phase.BUILD: 4, Phase.RACE: 8}
"""Ticks between repaints (and time checks) when running many ticks per frame."""
PATH_REVEAL_SECONDS = 0.8

SCREEN_W, SCREEN_H = 1280, 720
PANEL_X = 964
PANEL = pygame.Rect(PANEL_X, 0, SCREEN_W - PANEL_X, SCREEN_H)
CAPTION = pygame.Rect(12, 60, PANEL_X - 24, 54)
STAGE = pygame.Rect(12, 124, PANEL_X - 24, 556)
"""Where the single maze pane goes while building."""
RACE_STAGE = pygame.Rect(12, 124, PANEL_X - 24, 356)
"""Where the racers' panes go (the scoreboard sits below them)."""
BOARD = pygame.Rect(12, 512, PANEL_X - 24, 200)
HEADER_H = 28
STATS_H = 24
GAP = 14

_session = {"tip_seen": False}
"""First-visit state for this run of the game (the intro card shows once per session)."""


def default_race(available: list[str]) -> list[str]:
    picked = [k for k in DEFAULT_RACE if k in available]
    return picked or available[:3]


def pane_layout(n: int, area: pygame.Rect, rows: int, cols: int, chrome: int) -> list[pygame.Rect]:
    """Split ``area`` into ``n`` panes, choosing the grid that gives the biggest cells."""
    best: tuple[int, int, list[pygame.Rect]] | None = None
    for gc in range(1, n + 1):
        gr = math.ceil(n / gc)
        w = (area.w - GAP * (gc - 1)) // gc
        h = (area.h - GAP * (gr - 1)) // gr
        cs = cell_size_for(rows, cols, w, h - chrome)
        waste = gc * gr - n
        if best is None or (cs, -waste) > (best[0], best[1]):
            rects = []
            for i in range(n):
                r, c = divmod(i, gc)
                in_row = min(gc, n - r * gc)
                x0 = area.x + (area.w - (in_row * w + (in_row - 1) * GAP)) // 2
                rects.append(pygame.Rect(x0 + c * (w + GAP), area.y + r * (h + GAP), w, h))
            best = (cs, -waste, rects)
    assert best is not None
    return best[2]


class Pane:
    """One maze view plus its header/stats chrome."""

    def __init__(self, key: str, rect: pygame.Rect, view: MazeView, run: AlgorithmRun, color: style.Color) -> None:
        self.key = key
        self.rect = rect
        self.view = view
        self.run = run
        self.color = color
        self.reveal = 0.0


def count_ticks(generator: str, rows: int, cols: int, seed: int) -> int:
    """Ticks a generator needs for this maze (a quick dry run), so every build takes the same time."""
    maze = Maze(rows, cols)
    run = GenerationRun(GENERATORS[generator].func(maze, random.Random(seed)), maze)
    n = 0
    while not run.done:
        run.tick()
        n += 1
    return max(1, n)


class LabScene(Scene):
    def __init__(
        self, app: App, *, seed: int | None = None, generator: str | None = None, show_tip: bool | None = None
    ) -> None:
        super().__init__(app)
        style.clear_caches()
        self.seeds = random.Random(seed)
        self.gen_keys = list(GENERATORS)
        wanted = generator or DEFAULT_GENERATOR
        self.gen_index = self.gen_keys.index(wanted) if wanted in self.gen_keys else 0
        self.solver_keys = list(SOLVERS)
        self.selected: list[str] = default_race(self.solver_keys)
        self.colors = style.solver_colors(self.solver_keys)
        self.size_index = DEFAULT_SIZE
        self.loops = True
        self.weighted = False
        self.speed_index = DEFAULT_SPEED
        self.playing = True
        self.skipping = False
        self.help_open = False
        self.tip_left = 0.0
        if show_tip if show_tip is not None else not _session["tip_seen"]:
            self.tip_left = TIP_SECONDS
            _session["tip_seen"] = True
        self.acc = 0.0
        self.toast = ("", 0.0)
        self.frame_ms = 0.0
        self.countdown = COUNTDOWN
        self.race_elapsed = 0.0
        self.finish_order: list[str] = []
        self.summary: Summary | None = None

        self.phase = Phase.BUILD
        self.maze_seed = 0
        self.gen_total = 1
        self.base: Maze = Maze(1, 1)
        self.maze: Maze = self.base
        self.gen: GenerationRun | None = None
        self.race: Race | None = None
        self.panes: list[Pane] = []
        self.start: Cell = (0, 0)
        self.goal: Cell = (0, 0)

        self._panel_surf = pygame.Surface((SCREEN_W, SCREEN_H))
        self._panel_key: tuple[object, ...] | None = None
        self._build_panel()
        self.new_maze()

    # ================================================================ state
    @property
    def size(self) -> tuple[str, int, int]:
        return SIZES[self.size_index]

    @property
    def generator_key(self) -> str:
        return self.gen_keys[self.gen_index]

    @property
    def speed(self) -> float:
        """Ticks per second for the current phase and speed setting."""
        mult = SPEEDS[self.speed_index][1]
        if self.phase is Phase.BUILD:
            return self.gen_total / GEN_SECONDS * mult
        return max(8.0, len(self.maze) * 0.9 / RACE_SECONDS) * mult

    @property
    def tip_visible(self) -> bool:
        return self.tip_left > 0

    def notify(self, message: str) -> None:
        self.toast = (message, 1.8)

    def new_maze(self) -> None:
        self.maze_seed = self.seeds.randrange(2**31)
        _, rows, cols = self.size
        self.start, self.goal = (0, 0), (rows - 1, cols - 1)
        self.start_generation()

    def start_generation(self) -> None:
        _, rows, cols = self.size
        self.gen_total = count_ticks(self.generator_key, rows, cols, self.maze_seed)
        self.base = Maze(rows, cols)
        self.maze = self.base
        rng = random.Random(self.maze_seed)
        self.gen = GenerationRun(GENERATORS[self.generator_key].func(self.base, rng), self.base)
        self.race = None
        self.summary = None
        self.phase = Phase.BUILD
        self.acc = 0.0
        self.skipping = False
        rect = pane_layout(1, STAGE, rows, cols, HEADER_H + STATS_H)[0]
        view = MazeView(self.base, self._maze_rect(rect), GenerationPainter(self.gen, self.base))
        self.panes = [Pane(self.generator_key, rect, view, self.gen, style.ACCENT)]

    def _derive_maze(self) -> None:
        maze = self.base.copy()
        if self.loops:
            maze.braid(BRAID, random.Random(self.maze_seed + 1))
        if self.weighted:
            make_terrain(maze, random.Random(self.maze_seed + 2))
        self.maze = maze

    def start_race(self) -> None:
        """Put the racers on the start line (phase READY) on a fresh copy of the built maze."""
        if self.gen is None or not self.gen.done:
            return
        self._derive_maze()
        goals = frozenset({self.goal})
        keys = [k for k in self.selected if k in SOLVERS] or self.solver_keys[:1]
        runs = [(k, AlgorithmRun(SOLVERS[k].func(self.maze, self.start, goals), self.maze)) for k in keys]
        self.race = Race(runs)
        self.phase = Phase.READY
        self.countdown = COUNTDOWN
        self.race_elapsed = 0.0
        self.finish_order = []
        self.summary = None
        self.acc = 0.0
        self.skipping = False
        self._layout_race(RACE_STAGE)

    def _layout_race(self, stage: pygame.Rect) -> None:
        assert self.race is not None
        entries = self.race.entries
        rects = pane_layout(len(entries), stage, self.maze.rows, self.maze.cols, HEADER_H + STATS_H)
        self.panes = []
        walls = None
        for entry, rect in zip(entries, rects, strict=True):
            color = self.colors.get(entry.key, style.ACCENT)
            painter = SolvePainter(entry.run, self.maze, weighted=self.weighted, color=color)
            view = MazeView(
                self.maze, self._maze_rect(rect), painter, static_walls=True, walls=walls, terrain=self.weighted
            )
            walls = view.walls
            self.panes.append(Pane(entry.key, rect, view, entry.run, color))

    def begin_race(self) -> None:
        if self.phase is Phase.READY:
            self.phase = Phase.RACE
            self.acc = 0.0

    def finish_race(self) -> None:
        assert self.race is not None
        self.phase = Phase.RESULTS
        self.skipping = False
        self.summary = story.summarize(self.race.results(), weighted=self.weighted)

    def race_again(self) -> None:
        self.start_race()
        self.begin_race()
        self.playing = True

    @staticmethod
    def _maze_rect(pane: pygame.Rect) -> pygame.Rect:
        return pygame.Rect(pane.x, pane.y + HEADER_H, pane.w, pane.h - HEADER_H - STATS_H)

    # ============================================================== stepping
    def advance(self) -> bool:
        """One tick of the active phase. Returns False when there is nothing to run right now."""
        if self.phase is Phase.BUILD:
            assert self.gen is not None
            self.gen.tick()
            if self.gen.done:
                self.start_race()  # (the build view is replaced, so it needs no final repaint)
            return True
        if self.phase is Phase.RACE:
            assert self.race is not None
            self.race.tick()
            for e in self.race.entries:
                if e.run.done and e.key not in self.finish_order:
                    self.finish_order.append(e.key)
            if self.race.done:
                self.flush()
                self.finish_race()
            return True
        return False

    def step(self) -> None:
        """Single-step (pauses playback)."""
        self.playing = False
        if self.phase is Phase.READY:
            self.begin_race()
        elif self.phase is Phase.RESULTS:
            self.notify("The race is over: press Race again or New maze")
        self.advance()
        self.flush()

    def flush(self) -> None:
        for pane in self.panes:
            pane.view.flush()

    def update(self, dt: float) -> None:
        t0 = time.perf_counter()
        deadline = t0 + FRAME_BUDGET
        if self.tip_left > 0:
            self.tip_left = max(0.0, self.tip_left - dt)
        if self.phase is Phase.READY and self.playing and not self.help_open:
            self.countdown -= dt
            if self.countdown <= 0:
                self.begin_race()
        if self.phase is Phase.RACE:
            self.race_elapsed += dt
        if (self.playing or self.skipping) and self.phase in (Phase.BUILD, Phase.RACE):
            phase = self.phase
            if self.skipping:
                todo = math.inf
            else:
                self.acc += dt * self.speed
                todo = int(self.acc)
                self.acc -= todo
            # Advance in small batches and repaint after each one, so painting
            # counts against the frame budget too.
            done = 0
            size = BATCH[phase]
            while done < todo and self.phase is phase:
                batch = 0
                while batch < size and done < todo and self.phase is phase and self.advance():
                    batch += 1
                    done += 1
                self.flush()
                if time.perf_counter() > deadline:
                    self.acc = 0.0  # drop the backlog instead of spiralling
                    break
        self.flush()
        for pane in self.panes:
            if pane.run.found:
                pane.reveal = min(1.0, pane.reveal + dt / PATH_REVEAL_SECONDS)
        msg, left = self.toast
        self.toast = (msg, max(0.0, left - dt))
        self.frame_ms = (time.perf_counter() - t0) * 1000

    # ============================================================== actions
    def primary_label(self) -> str:
        if self.phase is Phase.BUILD:
            assert self.gen is not None
            if self.playing:
                return "Finish maze now"
            return "Build maze" if self.gen.ticks == 0 else "Resume building"
        if self.phase is Phase.READY:
            return "Start race"
        if self.phase is Phase.RACE:
            return "Skip to results" if self.playing else "Resume race"
        return "Race again"

    def primary_action(self) -> None:
        if self.phase in (Phase.BUILD, Phase.RACE):
            if self.playing:
                self.skip()
            self.playing = True
        elif self.phase is Phase.READY:
            self.begin_race()
            self.playing = True
        else:
            self.race_again()

    def toggle_play(self) -> None:
        if self.phase is Phase.RESULTS:
            self.race_again()
            return
        self.playing = not self.playing
        self.skipping = self.skipping and self.playing

    def skip(self) -> None:
        if self.phase is Phase.READY:
            self.begin_race()
        self.skipping = True

    def set_speed(self, index: int) -> None:
        self.speed_index = max(0, min(len(SPEEDS) - 1, index))

    def nudge_speed(self, delta: int) -> None:
        self.set_speed(self.speed_index + delta)
        self.notify(f"Speed: {SPEEDS[self.speed_index][0]}")

    def cycle_generator(self, delta: int) -> None:
        self.gen_index = (self.gen_index + delta) % len(self.gen_keys)
        self.new_maze()

    def cycle_size(self, delta: int = 1) -> None:
        self.size_index = (self.size_index + delta) % len(SIZES)
        self.new_maze()

    def _restart_if_racing(self) -> None:
        if self.phase is not Phase.BUILD:
            self.start_race()

    def toggle_loops(self) -> None:
        self.loops = not self.loops
        self.notify("Shortcuts on: more than one route to the goal" if self.loops else "Shortcuts off: one route only")
        self._restart_if_racing()

    def toggle_weighted(self) -> None:
        self.weighted = not self.weighted
        self.notify("Mud on: brown cells cost up to 9x more" if self.weighted else "Mud off: every step costs 1")
        if self.weighted and "dfs" in self.selected and "dijkstra" in SOLVERS and "dijkstra" not in self.selected:
            # DFS ignores mud and its orange reads like mud; Dijkstra makes the mud story clearer.
            self.selected[self.selected.index("dfs")] = "dijkstra"
            self.selected.sort(key=self.solver_keys.index)
            self.notify("Mud on: Dijkstra joins the race, as it knows mud is slow")
        self._restart_if_racing()

    def toggle_solver(self, key: str) -> None:
        if key in self.selected:
            if len(self.selected) == 1:
                self.notify("At least one racer is needed")
                return
            self.selected.remove(key)
        else:
            if len(self.selected) >= MAX_PANES:
                self.notify(f"Up to {MAX_PANES} racers at once: untick one first")
                return
            self.selected.append(key)
        self.selected.sort(key=self.solver_keys.index)
        self._restart_if_racing()

    def set_solvers(self, keys: list[str]) -> None:
        self.selected = [k for k in keys if k in SOLVERS][:MAX_PANES] or self.selected
        self._restart_if_racing()

    def set_endpoint(self, cell: Cell, *, goal: bool) -> None:
        if self.phase is Phase.BUILD:
            self.notify("Wait for the maze to finish, then click to move START / GOAL")
            return
        if cell == (self.start if goal else self.goal):
            return
        if goal:
            self.goal = cell
        else:
            self.start = cell
        self.start_race()

    def toggle_help(self) -> None:
        self.help_open = not self.help_open
        self.tip_left = 0.0

    def dismiss_tip(self) -> None:
        self.tip_left = 0.0

    def back_to_menu(self) -> None:
        from maze_rescue.scenes.menu import MenuScene

        self.app.switch(MenuScene(self.app))

    # ============================================================ narration
    def narration(self) -> str:
        return story.narrate(
            self.phase,
            generator=self.generator_key,
            racers=[p.key for p in self.panes] if self.phase is not Phase.BUILD else self.selected,
            mud=self.weighted,
            loops=self.loops,
            countdown=self.countdown if self.playing and self.phase is Phase.READY else None,
            finished=self.finish_order,
            elapsed=self.race_elapsed,
            summary=self.summary,
        )

    def legend_items(self) -> list[str]:
        gen = self.gen
        return story.legend(
            self.phase,
            mud=self.weighted,
            has_frontier=bool(gen and gen.max_frontier),
            has_head=bool(gen and gen.has_head),
            prefilled=bool(gen and gen.prefilled),
        )

    # ================================================================ input
    def handle_event(self, event: pygame.event.Event) -> None:
        if self.help_open:
            if event.type == pygame.MOUSEBUTTONDOWN or (
                event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_h, pygame.K_F1, pygame.K_SLASH)
            ):
                self.help_open = False
            return
        if self.tip_visible:
            if event.type == pygame.MOUSEBUTTONDOWN:
                self.dismiss_tip()
                if self._tip_rect().collidepoint(event.pos):
                    return
            elif event.type == pygame.KEYDOWN:
                self.dismiss_tip()
                if event.key in (pygame.K_ESCAPE, pygame.K_RETURN, pygame.K_KP_ENTER):
                    return
        for widget in self.widgets:
            if widget.handle_event(event):
                return
        if event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
            for pane in self.panes:
                if pane.view.rect.collidepoint(event.pos):
                    cell = pane.view.cell_at(event.pos)
                    if cell is not None:
                        self.set_endpoint(cell, goal=event.button == 3)
                    return
        elif event.type == pygame.KEYDOWN:
            self._handle_key(event)

    def _handle_key(self, event: pygame.event.Event) -> None:
        key = event.key
        shift = bool(event.mod & pygame.KMOD_SHIFT)
        if key == pygame.K_ESCAPE:
            self.back_to_menu()
        elif key in (pygame.K_h, pygame.K_F1, pygame.K_SLASH, pygame.K_QUESTION):
            self.toggle_help()
        elif key == pygame.K_SPACE:
            self.toggle_play()
        elif key in (pygame.K_RIGHT, pygame.K_PERIOD):
            self.step()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.primary_action()
        elif key == pygame.K_r:
            if self.phase is Phase.BUILD:
                self.start_generation()
            else:
                self.race_again()
        elif key == pygame.K_n:
            self.new_maze()
        elif key == pygame.K_s:
            self.cycle_size(-1 if shift else 1)
        elif key == pygame.K_g:
            self.cycle_generator(-1 if shift else 1)
        elif key == pygame.K_l:
            self.toggle_loops()
        elif key in (pygame.K_m, pygame.K_w):
            self.toggle_weighted()
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.nudge_speed(-1)
        elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
            self.nudge_speed(1)
        elif pygame.K_1 <= key <= pygame.K_9:
            i = key - pygame.K_1
            if i < len(self.solver_keys):
                self.toggle_solver(self.solver_keys[i])

    # ================================================================ panel
    def _build_panel(self) -> None:
        x, w = PANEL_X + 16, SCREEN_W - PANEL_X - 32
        self.px, self.pw = x, w
        half = (w - 8) // 2
        self.menu_button = PushButton((x, 14, 92, 30), "< Menu", self.back_to_menu, size=14)
        self.help_button = PushButton(
            (x + w - 92, 14, 92, 30), "? Help", self.toggle_help, size=14, active=lambda: self.help_open
        )
        self.primary = PushButton((x, 58, w, 52), self.primary_label, self.primary_action, primary=True, size=22)
        self.primary.visible = lambda: self.phase is not Phase.RESULTS
        self.again_button = PushButton((x, 58, half + 30, 52), "Race again", self.race_again, primary=True, size=20)
        self.new_button = PushButton((x + half + 38, 58, w - half - 38, 52), "New maze", self.new_maze, size=18)
        for b in (self.again_button, self.new_button):
            b.visible = lambda: self.phase is Phase.RESULTS

        y = 140
        self.maze_y = y - 18
        self.gen_selector = Selector(
            (x, y, w, 30),
            lambda: GENERATORS[self.generator_key].name,
            lambda: self.cycle_generator(-1),
            lambda: self.cycle_generator(1),
        )
        y += 36
        self.size_selector = Selector(
            (x, y, half, 30), lambda: self.size[0], lambda: self.cycle_size(-1), lambda: self.cycle_size(1)
        )
        self.loops_toggle = Toggle(
            (x + half + 8, y, w - half - 8, 30), "Shortcuts", lambda: self.loops, self.toggle_loops
        )
        y += 36
        self.mud_toggle = Toggle(
            (x, y, w, 30), "Mud", lambda: self.weighted, self.toggle_weighted, note="(some cells cost more)"
        )
        y += 54
        self.racers_y = y - 18
        n = len(self.solver_keys)
        card_h = 38 if n <= 7 else max(24, (300 - 4 * n) // n)
        self.cards: list[SolverCard] = []
        for i, key in enumerate(self.solver_keys):
            card = SolverCard(
                (x, y + i * (card_h + 4), w, card_h),
                SOLVERS[key].name,
                story.one_liner(key),
                self.colors.get(key, style.ACCENT),
                lambda k=key: k in self.selected,
                lambda k=key: self.toggle_solver(k),
            )
            self.cards.append(card)
        y += n * (card_h + 4) + 26
        self.playback_y = y - 18
        self.play_button = PushButton(
            (x, y, half, 32),
            lambda: "Pause" if self.playing and self.phase is not Phase.RESULTS else "Play",
            self.toggle_play,
            size=15,
        )
        self.step_button = PushButton((x + half + 8, y, w - half - 8, 32), "Step  >", self.step, size=15)
        y += 40
        self.speed_picker = Segmented((x, y, w, 30), [s[0] for s in SPEEDS], lambda: self.speed_index, self.set_speed)
        self.widgets: list[Widget] = [
            self.menu_button,
            self.help_button,
            self.primary,
            self.again_button,
            self.new_button,
            self.gen_selector,
            self.size_selector,
            self.loops_toggle,
            self.mud_toggle,
            *self.cards,
            self.play_button,
            self.step_button,
            self.speed_picker,
        ]

    def _panel_state(self) -> tuple[object, ...]:
        return (self.phase, tuple(w.state() for w in self.widgets if w.visible()))

    def _draw_panel(self, surface: pygame.Surface) -> None:
        key = self._panel_state()
        if key != self._panel_key:
            self._panel_key = key
            self._render_panel(self._panel_surf)
        surface.blit(self._panel_surf, PANEL.topleft, PANEL)

    def _render_panel(self, surface: pygame.Surface) -> None:
        x, w = self.px, self.pw
        surface.fill(style.PANEL, PANEL)
        pygame.draw.line(surface, style.BORDER, (PANEL_X, 0), (PANEL_X, SCREEN_H))

        def heading(label: str, y: int, note: str = "") -> None:
            style.blit_text(surface, label, 13, style.MUTED, topleft=(x, y))
            if note:
                style.blit_text(surface, note, 12, style.DIM, topright=(x + w, y + 1))

        heading("MAZE", self.maze_y)
        heading("RACERS", self.racers_y, f"pick up to {MAX_PANES}")
        heading("PLAYBACK", self.playback_y)
        for widget in self.widgets:
            if widget.visible():
                widget.draw(surface)

    # ================================================================= draw
    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(style.ROCK, (0, 0, PANEL_X, SCREEN_H))
        self._draw_steps(surface)
        self._draw_caption(surface)
        for pane in self.panes:
            self._draw_pane(surface, pane)
        self._draw_legend(surface)
        if self.phase is not Phase.BUILD and self.race is not None:
            self._draw_board(surface)
        self._draw_panel(surface)
        self._draw_toast(surface)
        if self.tip_visible:
            self._draw_tip(surface)
        if self.help_open:
            self._draw_help(surface)

    def _draw_steps(self, surface: pygame.Surface) -> None:
        style.blit_text(surface, "ALGORITHM LAB", 24, style.TEXT, midleft=(16, 30))
        current = story.STEP_OF[self.phase]
        x = 236
        for i, label in enumerate(story.STEPS):
            done, active = i < current, i == current
            center = (x + 13, 30)
            if active:
                pygame.draw.circle(surface, style.ACCENT, center, 13)
            elif done:
                pygame.draw.circle(surface, style.START, center, 13)
            else:
                pygame.draw.circle(surface, style.BORDER, center, 13, 2)
            if done:
                pts = [(center[0] - 6, 30), (center[0] - 2, 35), (center[0] + 6, 25)]
                pygame.draw.lines(surface, style.OUTLINE, False, pts, 3)
            else:
                style.blit_text(surface, str(i + 1), 15, style.TEXT if active else style.DIM, center=(center[0], 31))
            color = style.TEXT if active else style.MUTED if done else style.DIM
            r = style.blit_text(surface, label, 18 if active else 16, color, midleft=(x + 33, 31))
            if active:
                pygame.draw.line(surface, style.ACCENT, (x, 50), (r.right, 50), 3)
            x = r.right + 18
            if i < len(story.STEPS) - 1:
                cx = x + 4
                pygame.draw.lines(surface, style.DIM, False, [(cx - 4, 24), (cx + 3, 30), (cx - 4, 36)], 2)
                x += 24

    def _draw_caption(self, surface: pygame.Surface) -> None:
        rect = CAPTION
        pygame.draw.rect(surface, style.CARD, rect, border_radius=10)
        accent = style.GOLD if self.phase is Phase.RESULTS else style.ACCENT
        pygame.draw.rect(
            surface, accent, (rect.x, rect.y, 5, rect.h), border_top_left_radius=10, border_bottom_left_radius=10
        )
        text = self.narration()
        for size, gap in ((17, 4), (15, 3), (14, 1)):
            lines = style.wrap(text, size, rect.w - 36)
            if len(lines) * (size + gap) <= rect.h - 4:
                break
        lines = lines[: (rect.h - 4) // (size + gap)]
        top = rect.centery - len(lines) * (size + gap) // 2 + 1
        for i, line in enumerate(lines):
            style.blit_text(surface, line, size, style.TEXT, topleft=(rect.x + 20, top + i * (size + gap)))

    def _draw_toast(self, surface: pygame.Surface) -> None:
        msg, left = self.toast
        if msg and left > 0:
            surf = style.text(msg, 15, style.TEXT)
            rect = surf.get_rect(midtop=(STAGE.centerx, STAGE.y + 36))
            bg = rect.inflate(24, 12)
            pygame.draw.rect(surface, style.CARD, bg, border_radius=10)
            pygame.draw.rect(surface, style.ACCENT, bg, 1, border_radius=10)
            surface.blit(surf, rect)

    def _header(self, surface: pygame.Surface, pane: Pane) -> pygame.Rect:
        view = pane.view
        bar = pygame.Rect(view.rect.x, view.rect.y - HEADER_H, view.rect.w, HEADER_H - 4)
        pygame.draw.rect(surface, style.CARD, bar, border_radius=6)
        pygame.draw.rect(
            surface, pane.color, (bar.x, bar.y, 6, bar.h), border_top_left_radius=6, border_bottom_left_radius=6
        )
        return bar

    def _badge(self, surface: pygame.Surface, label: str, color: style.Color, right: int, cy: int) -> int:
        surf = style.text(label, 12, style.OUTLINE)
        r = surf.get_rect(midright=(right - 6, cy + 1))
        pygame.draw.rect(surface, color, r.inflate(12, 6), border_radius=8)
        surface.blit(surf, r)
        return r.left - 14

    def _draw_pane(self, surface: pygame.Surface, pane: Pane) -> None:
        view, run = pane.view, pane.run
        view.draw(surface)
        bar = self._header(surface, pane)
        stats_y = view.rect.bottom + 5

        if self.phase is Phase.BUILD:
            assert self.gen is not None
            style.blit_text(surface, GENERATORS[pane.key].name, 16, style.TEXT, midleft=(bar.x + 14, bar.centery + 1))
            if run.current:
                view.draw_cells(surface, run.current, style.CURRENT)
            progress = min(1.0, self.gen.ticks / self.gen_total) if not self.gen.done else 1.0
            label = f"Building the maze...  {progress:.0%}"
            style.blit_text(surface, label, 13, style.MUTED, midright=(bar.right - 10, bar.centery + 1))
            track = pygame.Rect(view.rect.x, stats_y + 6, view.rect.w, 8)
            pygame.draw.rect(surface, style.CARD, track, border_radius=4)
            fill = track.copy()
            fill.w = max(8, int(track.w * progress))
            pygame.draw.rect(surface, style.ACCENT, fill, border_radius=4)
            return

        if run.current:
            view.draw_cells(surface, run.current, style.CURRENT)
        if run.found:
            view.draw_path(surface, run.path, style.ROUTE, pane.reveal)
        view.draw_marker(surface, self.start, style.START)
        view.draw_marker(surface, self.goal, style.GOAL)
        view.draw_tag(surface, self.start, "START", style.START)
        view.draw_tag(surface, self.goal, "GOAL", style.GOAL)

        right = bar.right - 4
        if self.phase is Phase.RESULTS and self.summary is not None:
            s = self.summary
            if s.explored and pane.key in s.explored.winners:
                right = self._badge(surface, "FEWEST CELLS", style.SILVER, right, bar.centery)
            if s.route and pane.key in s.route.winners:
                right = self._badge(surface, s.route.title.split()[0].upper(), style.GOLD, right, bar.centery)
        elif run.done:
            label = "reached goal" if run.found else "no route"
            style.blit_text(
                surface, label, 13, style.START if run.found else style.GOAL, midright=(right - 6, bar.centery + 1)
            )
        elif self.phase is Phase.RACE:
            style.blit_text(surface, "searching...", 13, style.DIM, midright=(right - 6, bar.centery + 1))
        else:
            style.blit_text(surface, "ready", 13, style.DIM, midright=(right - 6, bar.centery + 1))
        name = SOLVERS[pane.key].name
        short = story.short_name(pane.key)
        room = right - bar.x - 24 if right < bar.right - 4 else bar.w - 110
        title = name if short in name else f"{name} ({short})"
        for candidate in (title, name, short):
            if style.text(candidate, 16).get_width() <= room:
                title = candidate
                break
        else:
            title = style.fit(short, 16, room)
        style.blit_text(surface, title, 16, style.TEXT, midleft=(bar.x + 14, bar.centery + 1))

        options = [f"Explored {run.visited} cells"]
        if run.found:
            route = f"{run.path_length} steps"
            if self.weighted:
                options = [
                    f"Explored {run.visited} cells   ·   Route {route}, cost {run.path_cost}",
                    f"Explored {run.visited}  ·  Route {route}, cost {run.path_cost}",
                    f"Explored {run.visited}  ·  Route cost {run.path_cost}",
                ]
            else:
                options = [
                    f"Explored {run.visited} cells   ·   Route {route}",
                    f"Explored {run.visited}  ·  Route {route}",
                ]
        stats = next((o for o in options if style.text(o, 14).get_width() <= view.rect.w), options[-1])
        style.blit_text(surface, stats, 14, style.MUTED, topleft=(view.rect.x + 2, stats_y))

    # ---------------------------------------------------------------- legend
    def _legend_swatch(self, surface: pygame.Surface, item: str, box: pygame.Rect) -> str:
        if item == "digger":
            pygame.draw.rect(surface, style.CURRENT, box, border_radius=4)
            return "Working here"
        if item == "candidate":
            pygame.draw.rect(surface, style.GEN_FRONTIER, box, border_radius=3)
            return "Candidates"
        if item == "built":
            pygame.draw.rect(surface, style.FLOOR, box)
            pygame.draw.rect(surface, style.WALL, box, 1)
            return "Maze so far"
        if item == "rock":
            pygame.draw.rect(surface, style.ROCK, box)
            pygame.draw.rect(surface, style.WALL_DIM, box, 1)
            return "Solid rock"
        if item in ("start", "goal"):
            color = style.START if item == "start" else style.GOAL
            pygame.draw.circle(surface, style.OUTLINE, box.center, 8)
            pygame.draw.circle(surface, color, box.center, 7)
            return item.upper()
        if item == "explored":
            colors = [self.colors.get(p.key, style.ACCENT) for p in self.panes] or [style.ACCENT]
            ramp = style.explored_ramp(colors[0], 4)
            w = box.w * 2
            for i, c in enumerate(ramp):
                surface.fill(c, (box.x + i * w // 4, box.y, w // 4 + 1, box.h))
            box.w = w
            return "Explored (darker = earlier)"
        if item == "next":
            pygame.draw.rect(surface, style.FLOOR, box)
            surface.fill(style.NEXT_DOT, box.inflate(-9, -9))
            return "Next to check"
        if item == "now":
            pygame.draw.rect(surface, style.CURRENT, box.inflate(-2, -2), border_radius=4)
            return "Checking now"
        if item == "route":
            y = box.centery
            pygame.draw.line(surface, style.OUTLINE, (box.x - 2, y), (box.right + 10, y), 7)
            pygame.draw.line(surface, style.ROUTE, (box.x, y), (box.right + 8, y), 3)
            box.w += 10
            return "Route found"
        if item == "mud":
            surface.fill(style.terrain_floor(5), box)
            surface.set_clip(box)
            for off in (4, 11):
                pygame.draw.line(
                    surface, style.MUD_STRIPE, (box.x + off - 8, box.bottom + 4), (box.x + off + 10, box.y - 6), 3
                )
            surface.set_clip(None)
            return "Mud: more stripes = slower (up to 9x)"
        return item

    def _draw_legend(self, surface: pygame.Surface) -> None:
        y = (STAGE if self.phase is Phase.BUILD else RACE_STAGE).bottom + 8
        x = STAGE.x + 4
        style.blit_text(surface, "KEY", 12, style.DIM, midleft=(x, y + 8))
        x += 34
        for item in self.legend_items():
            box = pygame.Rect(x, y + 1, 14, 14)
            label = self._legend_swatch(surface, item, box)
            r = style.blit_text(surface, label, 14, style.MUTED, midleft=(box.right + 7, y + 9))
            x = r.right + 22

    # ---------------------------------------------------------------- results
    def _draw_board(self, surface: pygame.Surface) -> None:
        """Scoreboard under the panes: awards on the left, a live comparison on the right."""
        assert self.race is not None
        s = self.summary
        board = BOARD
        pygame.draw.rect(surface, style.PANEL, board, border_radius=12)
        pygame.draw.rect(surface, style.BORDER, board, 1, border_radius=12)

        # Awards (decided once everyone has finished).
        x, y = board.x + 14, board.y + 12
        route_title = "Cheapest path" if self.weighted else "Shortest path"
        tiles = (
            (s.route if s else None, route_title, style.GOLD),
            (s.explored if s else None, "Fewest cells explored", style.SILVER),
        )
        for award, title, color in tiles:
            tile = pygame.Rect(x, y, 300, 84)
            pygame.draw.rect(surface, style.CARD, tile, border_radius=10)
            pygame.draw.rect(surface, color if award else style.BORDER, tile, 1, border_radius=10)
            medal = color if award else style.BORDER
            self._medal(surface, (tile.x + 30, tile.centery), medal)
            style.blit_text(
                surface, title.upper(), 13, color if award else style.DIM, topleft=(tile.x + 60, tile.y + 10)
            )
            if award is None:
                waiting = "Decided when everyone finishes" if self.phase is Phase.RACE else "Race not started yet"
                waiting = style.fit(waiting, 15, tile.w - 70)
                style.blit_text(surface, waiting, 15, style.DIM, topleft=(tile.x + 60, tile.y + 38))
            else:
                names = story.join_names([story.short_name(k) for k in award.winners])
                size = 24 if style.text(names, 24).get_width() <= tile.w - 72 else 17
                names = style.fit(names, size, tile.w - 72)
                style.blit_text(surface, names, size, style.TEXT, midleft=(tile.x + 60, tile.y + 44))
                style.blit_text(surface, award.detail, 15, style.MUTED, topleft=(tile.x + 60, tile.y + 58))
            y += 92

        # Comparison: route and cells explored per racer (bars grow live during the race).
        left = board.x + 336
        right = board.right - 16
        top = board.y + 12
        route_x = left + 236
        bar_x = route_x + 124
        style.blit_text(surface, "RACER", 12, style.DIM, topleft=(left, top))
        style.blit_text(surface, "ROUTE COST" if self.weighted else "ROUTE", 12, style.DIM, topleft=(route_x, top))
        style.blit_text(surface, "CELLS EXPLORED  (share of the maze)", 12, style.DIM, topleft=(bar_x, top))
        total = len(self.maze)
        entries = self.race.entries
        row_h = min(42, (board.bottom - top - 26) // max(1, len(entries)))
        y = top + 22
        for e in entries:
            run = e.run
            color = self.colors.get(e.key, style.ACCENT)
            cy = y + row_h // 2
            pygame.draw.circle(surface, color, (left + 7, cy - 6), 6)
            style.blit_text(surface, story.short_name(e.key), 17, style.TEXT, midleft=(left + 20, cy - 6))
            blurb = style.fit(story.one_liner(e.key), 12, route_x - left - 30)
            style.blit_text(surface, blurb, 12, style.DIM, midleft=(left + 20, cy + 11))
            if run.found:
                value = run.path_cost if self.weighted else run.path_length
                text = f"{value}" if self.weighted else f"{value} steps"
                rr = style.blit_text(surface, text, 17, style.TEXT, midleft=(route_x, cy + 1))
                if s is not None and s.route is not None:
                    pct = s.longer_pct.get(e.key, 0)
                    if e.key in s.route.winners:
                        style.blit_text(surface, "best", 13, style.GOLD, midleft=(rr.right + 8, cy + 1))
                    elif pct:
                        style.blit_text(surface, f"+{pct}%", 13, style.GOAL, midleft=(rr.right + 8, cy + 1))
            elif run.done:
                style.blit_text(surface, "no route", 16, style.GOAL, midleft=(route_x, cy + 1))
            else:
                style.blit_text(surface, "-", 17, style.DIM, midleft=(route_x, cy + 1))
            bar_w = right - bar_x - 70
            track = pygame.Rect(bar_x, cy - 8, bar_w, 16)
            pygame.draw.rect(surface, style.CARD, track, border_radius=5)
            if run.visited:
                fill = track.copy()
                fill.w = max(6, int(bar_w * run.visited / total))
                pygame.draw.rect(surface, color, fill, border_radius=5)
            label = f"{run.visited}  ({run.visited / total:.0%})"
            style.blit_text(surface, label, 14, style.MUTED, midleft=(track.right + 10, cy + 1))
            y += row_h

    @staticmethod
    def _medal(surface: pygame.Surface, center: tuple[int, int], color: style.Color) -> None:
        cx, cy = center
        pygame.draw.polygon(
            surface,
            style.lerp(color, style.OUTLINE, 0.35),
            [(cx - 9, cy - 20), (cx - 2, cy - 20), (cx - 2, cy - 4), (cx - 9, cy - 6)],
        )
        pygame.draw.polygon(
            surface,
            style.lerp(color, style.OUTLINE, 0.35),
            [(cx + 9, cy - 20), (cx + 2, cy - 20), (cx + 2, cy - 4), (cx + 9, cy - 6)],
        )
        pygame.draw.circle(surface, style.OUTLINE, (cx, cy + 5), 15)
        pygame.draw.circle(surface, color, (cx, cy + 5), 13)
        pygame.draw.circle(surface, style.lerp(color, (255, 255, 255), 0.45), (cx, cy + 5), 7, 2)

    # ---------------------------------------------------------------- overlays
    @staticmethod
    def _tip_rect() -> pygame.Rect:
        rect = pygame.Rect(0, 0, 620, 150)
        rect.midbottom = (STAGE.centerx, STAGE.bottom - 16)
        return rect

    def _draw_tip(self, surface: pygame.Surface) -> None:
        card = self._tip_rect()
        pygame.draw.rect(surface, style.OUTLINE, card.move(0, 4), border_radius=14)
        pygame.draw.rect(surface, style.PANEL, card, border_radius=14)
        pygame.draw.rect(surface, style.ACCENT, card, 2, border_radius=14)
        style.blit_text(surface, "Welcome to the Algorithm Lab", 20, style.TEXT, topleft=(card.x + 20, card.y + 14))
        lines = [
            "1.  Watch a maze get built, one cell at a time.",
            "2.  Then path-finding algorithms race from START to GOAL.",
            "3.  See who found the shortest route, and who explored the least.",
        ]
        for i, line in enumerate(lines):
            style.blit_text(surface, line, 16, style.MUTED, topleft=(card.x + 22, card.y + 48 + i * 24))
        hint = "Click or press any key to dismiss"
        style.blit_text(surface, hint, 12, style.DIM, bottomright=(card.right - 16, card.bottom - 10))

    def _draw_help(self, surface: pygame.Surface) -> None:
        shade = pygame.Surface((SCREEN_W, SCREEN_H), pygame.SRCALPHA)
        shade.fill((8, 8, 16, 170))
        surface.blit(shade, (0, 0))
        card = pygame.Rect(0, 0, 600, 430)
        card.center = (SCREEN_W // 2, SCREEN_H // 2)
        pygame.draw.rect(surface, style.PANEL, card, border_radius=14)
        pygame.draw.rect(surface, style.BORDER, card, 1, border_radius=14)
        style.blit_text(surface, "Keyboard and mouse", 22, style.TEXT, topleft=(card.x + 24, card.y + 18))
        rows = [
            ("Enter", "Next step (the big blue button)"),
            ("Space", "Play / pause"),
            ("Right arrow", "Advance one tick"),
            ("- / +", "Slower / faster"),
            ("N", "New maze"),
            ("R", "Race again on the same maze"),
            ("G / Shift+G", "Next / previous maze builder"),
            ("S", "Maze size"),
            ("L", "Shortcuts (extra routes) on / off"),
            ("M", "Mud on / off"),
            ("1 - 9", "Add / remove a racer"),
            ("Left click maze", "Move START"),
            ("Right click maze", "Move GOAL"),
            ("Esc", "Back to the menu"),
        ]
        y = card.y + 58
        for k, desc in rows:
            style.blit_text(surface, k, 15, style.ACCENT, topleft=(card.x + 28, y))
            style.blit_text(surface, desc, 15, style.MUTED, topleft=(card.x + 210, y))
            y += 25
        style.blit_text(
            surface, "Click anywhere to close", 12, style.DIM, bottomright=(card.right - 18, card.bottom - 12)
        )
