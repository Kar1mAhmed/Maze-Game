"""The Algorithm Lab scene: animated generation, solver races and weighted terrain.

Flow: a generator builds the maze step by step (one pane), then 1-4 solvers
race on the same maze in split panes, advancing in lockstep (one expansion
each per tick). When every solver is done a results table is shown.

Work per frame is bounded: steps are processed in batches until either the
speed setting's quota or a ~8 ms budget is used up, then the async main loop
gets control back. Views repaint only the cells that changed.
"""

from __future__ import annotations

import math
import random
import time
from enum import Enum, auto
from functools import cache

import pygame

from maze_rescue.algorithms import GENERATORS, SOLVERS
from maze_rescue.app import App, Scene
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.lab import style
from maze_rescue.lab.controls import LogSlider, PushButton, Selector, Toggle, Widget, speed_from_slider
from maze_rescue.lab.renderer import GenerationPainter, MazeView, SolvePainter, cell_size_for
from maze_rescue.lab.runner import AlgorithmRun, GenerationRun, Race, make_terrain

SIZES: list[tuple[str, int, int]] = [("Small", 15, 20), ("Medium", 25, 35), ("Large", 40, 55)]
DEFAULT_RACE = ("bfs", "dfs", "astar", "dijkstra")
MAX_PANES = 4
BRAID = 0.6
FRAME_BUDGET = 0.008
"""Seconds of algorithm work per frame before yielding back to the main loop."""
BATCH = 8
"""Ticks between repaints when running many ticks per frame."""
PATH_REVEAL_SECONDS = 0.6

SCREEN_W, SCREEN_H = 1280, 720
PANEL_X = 960
MAZE_AREA = pygame.Rect(12, 58, PANEL_X - 24, SCREEN_H - 58 - 10)
HEADER_H = 26
STATS_H = 22
GAP = 12


class Phase(Enum):
    GENERATING = auto()
    RACING = auto()
    FINISHED = auto()


def default_race(available: list[str]) -> list[str]:
    picked = [k for k in DEFAULT_RACE if k in available]
    picked += [k for k in available if k not in picked]
    return picked[:MAX_PANES]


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


@cache
def _shade() -> pygame.Surface:
    shade = pygame.Surface(MAZE_AREA.size, pygame.SRCALPHA)
    shade.fill((8, 8, 16, 150))
    return shade


class Pane:
    """One maze view plus its header/stats chrome."""

    def __init__(self, key: str, rect: pygame.Rect, view: MazeView, run: AlgorithmRun, color: style.Color) -> None:
        self.key = key
        self.rect = rect
        self.view = view
        self.run = run
        self.color = color
        self.reveal = 0.0


class LabScene(Scene):
    def __init__(self, app: App, *, seed: int | None = None) -> None:
        super().__init__(app)
        style.clear_caches()
        self.seeds = random.Random(seed)
        self.gen_keys = list(GENERATORS)
        preferred = getattr(app.settings, "generator", None)
        self.gen_index = self.gen_keys.index(preferred) if preferred in self.gen_keys else 0
        self.solver_keys = list(SOLVERS)
        self.selected: list[str] = default_race(self.solver_keys)
        self.focus = self.selected[0] if self.selected else ""
        self.colors = style.solver_colors(self.solver_keys)
        self.size_index = 1
        self.loops = True
        self.weighted = False
        self.slider = 0.7
        self.playing = True
        self.skipping = False
        self.show_results = True
        self.acc = 0.0
        self.toast = ("", 0.0)
        self.frame_ms = 0.0

        self.phase = Phase.GENERATING
        self.maze_seed = 0
        self.base: Maze = Maze(1, 1)
        self.maze: Maze = self.base
        self.gen: GenerationRun | None = None
        self.race: Race | None = None
        self.panes: list[Pane] = []
        self.start: Cell = (0, 0)
        self.goal: Cell = (0, 0)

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
        return speed_from_slider(self.slider)

    def notify(self, message: str) -> None:
        self.toast = (message, 1.6)

    def new_maze(self) -> None:
        self.maze_seed = self.seeds.randrange(2**31)
        _, rows, cols = self.size
        self.start, self.goal = (0, 0), (rows - 1, cols - 1)
        self.start_generation()

    def start_generation(self) -> None:
        _, rows, cols = self.size
        self.base = Maze(rows, cols)
        rng = random.Random(self.maze_seed)
        self.gen = GenerationRun(GENERATORS[self.generator_key].func(self.base, rng), self.base)
        self.race = None
        self.phase = Phase.GENERATING
        self.acc = 0.0
        self.skipping = False
        rect = pane_layout(1, MAZE_AREA, rows, cols, HEADER_H + STATS_H)[0]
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
        if self.gen is None or not self.gen.done:
            return
        self._derive_maze()
        goals = frozenset({self.goal})
        keys = [k for k in self.selected if k in SOLVERS] or self.solver_keys[:1]
        runs = [(k, AlgorithmRun(SOLVERS[k].func(self.maze, self.start, goals), self.maze)) for k in keys]
        self.race = Race(runs)
        self.phase = Phase.RACING
        self.acc = 0.0
        self.skipping = False
        self.show_results = True
        rects = pane_layout(len(runs), MAZE_AREA, self.maze.rows, self.maze.cols, HEADER_H + STATS_H)
        self.panes = []
        walls = None
        for (key, run), rect in zip(runs, rects, strict=True):
            painter = SolvePainter(run, self.maze, weighted=self.weighted)
            view = MazeView(self.maze, self._maze_rect(rect), painter, static_walls=True, walls=walls)
            walls = view.walls
            self.panes.append(Pane(key, rect, view, run, self.colors.get(key, style.ACCENT)))

    def reset(self) -> None:
        if self.phase is Phase.GENERATING:
            self.start_generation()
        else:
            self.start_race()

    @staticmethod
    def _maze_rect(pane: pygame.Rect) -> pygame.Rect:
        return pygame.Rect(pane.x, pane.y + HEADER_H, pane.w, pane.h - HEADER_H - STATS_H)

    # ============================================================== stepping
    def advance(self) -> bool:
        """One tick of the active phase. Returns False when there is nothing left to do."""
        if self.phase is Phase.GENERATING:
            assert self.gen is not None
            self.gen.tick()
            if self.gen.done:
                self.panes[0].view.flush()
                self.start_race()
            return True
        if self.phase is Phase.RACING:
            assert self.race is not None
            self.race.tick()
            if self.race.done:
                self.phase = Phase.FINISHED
                self.skipping = False
            return True
        return False

    def step(self) -> None:
        """Single-step (pauses playback)."""
        self.playing = False
        if self.phase is Phase.FINISHED:
            self.notify("Finished - press R to rerun")
        self.advance()
        self.flush()

    def flush(self) -> None:
        for pane in self.panes:
            pane.view.flush()

    def update(self, dt: float) -> None:
        t0 = time.perf_counter()
        deadline = t0 + FRAME_BUDGET
        if self.playing or self.skipping:
            rate = math.inf if self.skipping else self.speed
            if math.isinf(rate):
                todo = math.inf
            else:
                self.acc += dt * rate
                todo = int(self.acc)
                self.acc -= todo
            # Advance in small batches and repaint after each one, so painting
            # counts against the frame budget too.
            done = 0
            while done < todo:
                batch = 0
                while batch < BATCH and done < todo and self.advance():
                    batch += 1
                    done += 1
                self.flush()
                if batch < BATCH and done < todo:
                    break  # nothing left to run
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
    def toggle_play(self) -> None:
        if self.phase is Phase.FINISHED:
            self.start_race()
            self.playing = True
            return
        self.playing = not self.playing

    def skip(self) -> None:
        self.skipping = True

    def set_speed(self, v: float) -> None:
        self.slider = 1.0 if v >= 0.97 else max(0.0, min(1.0, v))

    def nudge_speed(self, delta: float) -> None:
        self.set_speed(self.slider + delta)
        self.notify(f"Speed: {self.speed_label()}")

    def speed_label(self) -> str:
        s = self.speed
        return "instant" if math.isinf(s) else f"{s:.0f} steps/s" if s >= 2 else f"{s:.1f} step/s"

    def cycle_generator(self, delta: int) -> None:
        self.gen_index = (self.gen_index + delta) % len(self.gen_keys)
        self.notify(f"Generator: {GENERATORS[self.generator_key].name}")
        self.new_maze()

    def cycle_size(self, delta: int = 1) -> None:
        self.size_index = (self.size_index + delta) % len(SIZES)
        _, rows, cols = self.size
        self.notify(f"Size: {self.size[0]} {rows}x{cols}")
        self.new_maze()

    def toggle_loops(self) -> None:
        self.loops = not self.loops
        self.notify("Loops on: solvers can find different routes" if self.loops else "Loops off: perfect maze")
        self.start_race()

    def toggle_weighted(self) -> None:
        self.weighted = not self.weighted
        self.notify("Weighted terrain: cells cost 1-9" if self.weighted else "Uniform terrain: every cell costs 1")
        self.start_race()

    def toggle_solver(self, key: str) -> None:
        self.focus = key
        if key in self.selected:
            if len(self.selected) == 1:
                self.notify("At least one solver must race")
                return
            self.selected.remove(key)
        else:
            if len(self.selected) >= MAX_PANES:
                self.notify(f"Up to {MAX_PANES} solvers at once")
                return
            self.selected.append(key)
        self.selected.sort(key=self.solver_keys.index)
        self.start_race()

    def set_solvers(self, keys: list[str]) -> None:
        self.selected = [k for k in keys if k in SOLVERS][:MAX_PANES] or self.selected
        self.start_race()

    def set_endpoint(self, cell: Cell, *, goal: bool) -> None:
        if self.phase is Phase.GENERATING:
            self.notify("Wait for the maze to finish (Enter skips)")
            return
        if cell == (self.start if goal else self.goal):
            return
        if goal:
            self.goal = cell
        else:
            self.start = cell
        self.start_race()

    def back_to_menu(self) -> None:
        from maze_rescue.scenes.menu import MenuScene

        self.app.switch(MenuScene(self.app))

    # ================================================================ input
    def handle_event(self, event: pygame.event.Event) -> None:
        for widget in self.widgets:
            if widget.handle_event(event):
                return
        if event.type == pygame.MOUSEMOTION:
            for key, rect in self.solver_rows:
                if rect.collidepoint(event.pos):
                    self.focus = key
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3):
            for key, rect in self.solver_rows:
                if rect.collidepoint(event.pos) and event.button == 1:
                    self.toggle_solver(key)
                    return
            for pane in self.panes:
                cell = pane.view.cell_at(event.pos)
                if cell is not None and pane.view.rect.collidepoint(event.pos):
                    self.set_endpoint(cell, goal=event.button == 3)
                    return
            if self.phase is Phase.FINISHED and self.show_results:
                self.show_results = False
        elif event.type == pygame.KEYDOWN:
            self._handle_key(event)

    def _handle_key(self, event: pygame.event.Event) -> None:
        key = event.key
        shift = bool(event.mod & pygame.KMOD_SHIFT)
        if key == pygame.K_ESCAPE:
            self.back_to_menu()
        elif key == pygame.K_SPACE:
            self.toggle_play()
        elif key in (pygame.K_RIGHT, pygame.K_PERIOD):
            self.step()
        elif key in (pygame.K_RETURN, pygame.K_KP_ENTER):
            self.skip()
        elif key == pygame.K_r:
            self.reset()
        elif key == pygame.K_n:
            self.new_maze()
        elif key == pygame.K_s:
            self.cycle_size(-1 if shift else 1)
        elif key == pygame.K_g:
            self.cycle_generator(-1 if shift else 1)
        elif key == pygame.K_l:
            self.toggle_loops()
        elif key == pygame.K_w:
            self.toggle_weighted()
        elif key == pygame.K_t:
            self.show_results = not self.show_results
        elif key in (pygame.K_MINUS, pygame.K_KP_MINUS):
            self.nudge_speed(-1 / 12)
        elif key in (pygame.K_EQUALS, pygame.K_PLUS, pygame.K_KP_PLUS):
            self.nudge_speed(1 / 12)
        elif pygame.K_1 <= key <= pygame.K_9:
            i = key - pygame.K_1
            if i < len(self.solver_keys):
                self.toggle_solver(self.solver_keys[i])

    # ================================================================ panel
    def _build_panel(self) -> None:
        x, w = PANEL_X + 14, SCREEN_W - PANEL_X - 28
        self.px, self.pw = x, w
        self.gen_selector = Selector(
            (x, 34, w, 32),
            lambda: GENERATORS[self.generator_key].name,
            lambda: self.cycle_generator(-1),
            lambda: self.cycle_generator(1),
        )
        self.solver_top = 140
        row_h = 23 if len(self.solver_keys) <= 7 else 19
        self.solver_rows = [
            (key, pygame.Rect(x, self.solver_top + i * row_h, w, row_h - 2)) for i, key in enumerate(self.solver_keys)
        ]
        y = self.solver_top + len(self.solver_keys) * row_h + 6
        self.solver_desc_y = y
        y += 56
        half = (w - 8) // 2
        self.loops_toggle = Toggle((x, y, half, 30), "Loops", lambda: self.loops, self.toggle_loops, hint="L")
        self.weight_toggle = Toggle(
            (x + half + 8, y, half, 30), "Weighted", lambda: self.weighted, self.toggle_weighted, hint="W"
        )
        y += 38
        self.size_selector = Selector(
            (x, y, w, 30),
            lambda: f"{self.size[0]}  {self.size[1]}x{self.size[2]}",
            lambda: self.cycle_size(-1),
            lambda: self.cycle_size(1),
        )
        y += 40
        self.speed_slider = LogSlider((x, y, w, 36), lambda: self.slider, self.set_speed, self.speed_label)
        y += 46
        bw = (w - 3 * 6) // 4
        labels = [
            (lambda: "Pause" if self.playing else "Play", self.toggle_play, "Space"),
            ("Step", self.step, ". / >"),
            ("Reset", self.reset, "R"),
            ("New", self.new_maze, "N"),
        ]
        self.buttons = [
            PushButton((x + i * (bw + 6), y, bw, 40), label, cb, hint=hint)
            for i, (label, cb, hint) in enumerate(labels)
        ]
        self.legend_y = y + 50
        self.widgets: list[Widget] = [
            self.gen_selector,
            self.loops_toggle,
            self.weight_toggle,
            self.size_selector,
            self.speed_slider,
            *self.buttons,
        ]

    def _draw_panel(self, surface: pygame.Surface) -> None:
        x, w = self.px, self.pw
        surface.fill(style.PANEL, (PANEL_X, 0, SCREEN_W - PANEL_X, SCREEN_H))
        pygame.draw.line(surface, style.BORDER, (PANEL_X, 0), (PANEL_X, SCREEN_H))

        style.blit_text(surface, "GENERATOR", 13, style.MUTED, topleft=(x, 14))
        style.blit_text(surface, "G / shift+G", 12, style.DIM, topright=(x + w, 15))
        self.gen_selector.draw(surface)
        desc = GENERATORS[self.generator_key].description
        for i, line in enumerate(style.wrap(desc, 14, w)[:2]):
            style.blit_text(surface, line, 14, style.MUTED, topleft=(x, 72 + i * 17))

        style.blit_text(surface, "SOLVERS", 13, style.MUTED, topleft=(x, self.solver_top - 22))
        style.blit_text(
            surface, f"1-9 toggle, up to {MAX_PANES}", 12, style.DIM, topright=(x + w, self.solver_top - 21)
        )
        for i, (key, rect) in enumerate(self.solver_rows):
            info = SOLVERS[key]
            on = key in self.selected
            if key == self.focus:
                pygame.draw.rect(surface, style.CARD, rect, border_radius=6)
            box = pygame.Rect(rect.x + 6, rect.centery - 7, 14, 14)
            color = self.colors.get(key, style.ACCENT)
            if on:
                pygame.draw.rect(surface, color, box, border_radius=4)
            else:
                pygame.draw.rect(surface, style.DIM, box, 2, border_radius=4)
            label = f"{i + 1}  {info.name}" if i < 9 else info.name
            style.blit_text(
                surface, label, 15, style.TEXT if on else style.MUTED, midleft=(box.right + 8, rect.centery + 1)
            )
            tags = " ".join(t for t, ok in (("weighted", info.weighted), ("optimal", info.optimal)) if ok)
            if tags:
                style.blit_text(surface, tags, 11, style.DIM, midright=(rect.right - 6, rect.centery + 1))
        if self.focus in SOLVERS:
            for i, line in enumerate(style.wrap(SOLVERS[self.focus].description, 14, w)[:3]):
                style.blit_text(surface, line, 14, style.MUTED, topleft=(x, self.solver_desc_y + i * 17))

        for widget in self.widgets:
            if widget is not self.gen_selector:
                widget.draw(surface)
        style.blit_text(surface, "S", 12, style.DIM, midright=(x + w - 36, self.size_selector.rect.centery + 1))
        self._draw_legend(surface, self.legend_y)
        hints = "Left click: start   Right click: goal"
        style.blit_text(surface, hints, 12, style.DIM, midbottom=(PANEL_X + (SCREEN_W - PANEL_X) // 2, SCREEN_H - 24))
        hints = "Enter: skip   T: results   Esc: menu"
        style.blit_text(surface, hints, 12, style.DIM, midbottom=(PANEL_X + (SCREEN_W - PANEL_X) // 2, SCREEN_H - 8))

    def _draw_legend(self, surface: pygame.Surface, y: int) -> None:
        x, w = self.px, self.pw
        style.blit_text(surface, "LEGEND", 13, style.MUTED, topleft=(x, y))
        y += 20
        if self.phase is Phase.GENERATING:
            items = [
                ("Carved", style.FLOOR),
                ("Unvisited", style.ROCK),
                ("Frontier", style.GEN_FRONTIER),
                ("Head", style.CURRENT),
            ]
        else:
            items = [
                ("Frontier", style.FRONTIER),
                ("Current", style.CURRENT),
                ("Start", style.START),
                ("Goal", style.GOAL),
            ]
        col_w = w // 2
        for i, (label, color) in enumerate(items):
            cx = x + (i % 2) * col_w
            cy = y + (i // 2) * 20
            box = pygame.Rect(cx, cy + 2, 14, 14)
            pygame.draw.rect(surface, color, box, border_radius=3)
            pygame.draw.rect(surface, style.BORDER, box, 1, border_radius=3)
            style.blit_text(surface, label, 14, style.TEXT, midleft=(box.right + 7, box.centery + 1))
        y += 44
        if self.phase is not Phase.GENERATING:
            self._gradient_bar(surface, pygame.Rect(x, y, w, 10), style.HEAT, "Visited: early", "late")
            y += 30
            if self.weighted:
                ramp = [style.terrain_floor(c) for c in range(1, 10)]
                self._gradient_bar(surface, pygame.Rect(x, y, w, 10), ramp, "Terrain cost: 1", "9")

    @staticmethod
    def _gradient_bar(
        surface: pygame.Surface, rect: pygame.Rect, colors: list[style.Color], left: str, right: str
    ) -> None:
        n = len(colors)
        for i in range(rect.w):
            pygame.draw.line(surface, colors[i * n // rect.w], (rect.x + i, rect.y), (rect.x + i, rect.bottom - 1))
        pygame.draw.rect(surface, style.BORDER, rect, 1)
        style.blit_text(surface, left, 12, style.MUTED, topleft=(rect.x, rect.bottom + 2))
        style.blit_text(surface, right, 12, style.MUTED, topright=(rect.right, rect.bottom + 2))

    # ================================================================= draw
    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(style.ROCK)
        self._draw_top_bar(surface)
        for pane in self.panes:
            self._draw_pane(surface, pane)
        if self.phase is Phase.FINISHED and self.show_results and self.race is not None:
            self._draw_results(surface)
        self._draw_panel(surface)
        self._draw_toast(surface)

    def _draw_toast(self, surface: pygame.Surface) -> None:
        msg, left = self.toast
        if msg and left > 0:
            surf = style.text(msg, 15, style.TEXT)
            rect = surf.get_rect(midtop=(MAZE_AREA.centerx, MAZE_AREA.y + 34))
            bg = rect.inflate(24, 12)
            pygame.draw.rect(surface, style.CARD, bg, border_radius=10)
            pygame.draw.rect(surface, style.ACCENT, bg, 1, border_radius=10)
            surface.blit(surf, rect)

    def _draw_top_bar(self, surface: pygame.Surface) -> None:
        style.blit_text(surface, "ALGORITHM LAB", 30, style.TEXT, topleft=(14, 10))
        _, rows, cols = self.size
        if self.phase is Phase.GENERATING:
            status = f"Generating  ·  {rows}x{cols}"
        elif self.phase is Phase.RACING:
            assert self.race is not None
            status = f"Racing  ·  tick {self.race.ticks}  ·  {rows}x{cols}"
        else:
            assert self.race is not None
            status = f"Finished in {self.race.ticks} ticks  ·  {rows}x{cols}"
        extras = [t for t, on in (("loops", self.loops), ("weighted", self.weighted)) if on]
        if extras and self.phase is not Phase.GENERATING:
            status += "  ·  " + " + ".join(extras)
        style.blit_text(surface, status, 17, style.MUTED, midleft=(282, 29))
        state = "PLAYING" if self.playing else "PAUSED"
        if self.phase is Phase.FINISHED:
            state = "DONE"
        state_color = style.START if state == "PLAYING" else style.FRONTIER if state == "PAUSED" else style.MUTED
        r = style.blit_text(surface, state, 15, state_color, topright=(PANEL_X - 14, 11))
        style.blit_text(surface, self.speed_label(), 13, style.DIM, topright=(PANEL_X - 14, r.bottom + 2))

    def _draw_pane(self, surface: pygame.Surface, pane: Pane) -> None:
        view, run = pane.view, pane.run
        view.draw(surface)
        bar = pygame.Rect(view.rect.x, view.rect.y - HEADER_H, view.rect.w, HEADER_H - 4)
        pygame.draw.rect(surface, style.CARD, bar, border_radius=6)
        pygame.draw.rect(
            surface, pane.color, (bar.x, bar.y, 5, bar.h), border_top_left_radius=6, border_bottom_left_radius=6
        )
        stats_y = view.rect.bottom + 4

        if self.phase is Phase.GENERATING:
            info = GENERATORS[pane.key]
            style.blit_text(surface, info.name, 16, style.TEXT, midleft=(bar.x + 12, bar.centery + 1))
            if run.current:
                view.draw_cells(surface, run.current, style.CURRENT)
            stats = (
                f"steps {run.steps}   passages {run.carved}   walls {run.walls_added}   frontier {run.frontier_size}"
            )
            style.blit_text(surface, stats, 14, style.MUTED, topleft=(bar.x + 2, stats_y))
            return

        info = SOLVERS[pane.key]
        style.blit_text(surface, info.name, 16, style.TEXT, midleft=(bar.x + 12, bar.centery + 1))
        if run.current:
            view.draw_cells(surface, run.current, style.CURRENT)
        view.draw_marker(surface, self.start, style.START)
        view.draw_marker(surface, self.goal, style.GOAL)
        if run.found:
            view.draw_path(surface, run.path, pane.color, pane.reveal)
            view.draw_marker(surface, self.start, style.START)
            view.draw_marker(surface, self.goal, style.GOAL)

        assert self.race is not None
        rank = self.race.ranks().get(pane.key)
        if run.done:
            if rank is not None:
                badge_color = style.RANK_COLORS.get(rank, style.MUTED)
                label = f"#{rank}  FINISHED"
            else:
                badge_color, label = style.GOAL, "NO PATH"
            surf = style.text(label, 13, style.OUTLINE)
            r = surf.get_rect(midright=(bar.right - 10, bar.centery + 1))
            pygame.draw.rect(surface, badge_color, r.inflate(12, 6), border_radius=8)
            surface.blit(surf, r)
        else:
            style.blit_text(surface, "searching...", 13, style.DIM, midright=(bar.right - 10, bar.centery + 1))

        parts = [f"visited {run.visited}", f"frontier {run.frontier_size}"]
        if run.found:
            parts.append(f"path {run.path_length}")
            if self.weighted:
                parts.append(f"cost {run.path_cost}")
        parts.append(f"steps {run.steps}")
        stats = "   ".join(parts)
        if style.text(stats, 14).get_width() > bar.w:
            stats = "  ".join(parts)
        if style.text(stats, 14).get_width() > bar.w:
            stats = "  ".join(parts[:-1])
        style.blit_text(surface, stats, 14, style.MUTED, topleft=(bar.x + 2, stats_y))

    def _draw_results(self, surface: pygame.Surface) -> None:
        assert self.race is not None
        rows = self.race.results()
        best_len = min((r.path_length for r in rows if r.found), default=0)
        best_cost = min((r.path_cost for r in rows if r.found), default=0)
        cols = [
            ("#", 40),
            ("Solver", 230),
            ("Visited", 90),
            ("Frontier", 90),
            ("Path", 80),
            ("Cost", 80),
            ("Steps", 90),
        ]
        width = sum(w for _, w in cols) + 40
        height = 120 + 34 * len(rows)
        card = pygame.Rect(0, 0, width, height)
        card.center = MAZE_AREA.center
        surface.blit(_shade(), MAZE_AREA.topleft)
        pygame.draw.rect(surface, style.PANEL, card, border_radius=14)
        pygame.draw.rect(surface, style.BORDER, card, 1, border_radius=14)
        style.blit_text(surface, "RACE RESULTS", 24, style.TEXT, topleft=(card.x + 20, card.y + 16))
        sub = f"Same maze, same start and goal, one expansion per solver per tick ({self.race.ticks} ticks)"
        style.blit_text(surface, sub, 13, style.MUTED, topleft=(card.x + 20, card.y + 46))
        y = card.y + 76
        x = card.x + 20
        for name, w in cols:
            style.blit_text(surface, name.upper(), 12, style.DIM, topleft=(x, y))
            x += w
        y += 22
        for row in rows:
            x = card.x + 20
            rank_color = style.RANK_COLORS.get(row.rank or 0, style.MUTED)
            cells = [
                (str(row.rank) if row.rank else "-", rank_color),
                (SOLVERS[row.key].name, style.TEXT),
                (str(row.visited), style.TEXT),
                (str(row.frontier), style.TEXT),
                (
                    str(row.path_length) if row.found else "-",
                    style.START if row.path_length == best_len else style.TEXT,
                ),
                (str(row.path_cost) if row.found else "-", style.START if row.path_cost == best_cost else style.TEXT),
                (str(row.steps), style.TEXT),
            ]
            pygame.draw.circle(surface, self.colors.get(row.key, style.ACCENT), (x + 46, y + 10), 5)
            for i, ((value, color), (_, w)) in enumerate(zip(cells, cols, strict=True)):
                style.blit_text(surface, value, 17, color, topleft=(x + (16 if i == 1 else 0), y))
                x += w
            y += 34
        foot = "green = best path length / cost     T: hide     R: rerun     N: new maze"
        style.blit_text(surface, foot, 12, style.DIM, bottomleft=(card.x + 20, card.bottom - 12))
