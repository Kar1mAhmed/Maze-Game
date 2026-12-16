"""Solver "powers": run a path-finding algorithm and animate what it explored.

A power records the solver's step events once (which cells entered the
frontier and when each was expanded), then plays them back over a fixed time:

1. **explore**: explored cells spread out from the hero in the solver's colour;
2. **path**: the final route draws itself from the hero to the kid;
3. **fade**: the exploration fades away and only the route stays.

Drawing only touches cells inside the camera view, so the cost per frame is
bounded by the screen size, not the maze size (no maze-sized overlay surface).
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

import pygame

from maze_rescue.algorithms import SOLVERS
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import StepKind
from maze_rescue.ui import theme

if TYPE_CHECKING:
    from maze_rescue.game.level import Level

EXPLORE_TIME = 0.55
PATH_TIME = 0.3
FADE_TIME = 0.45
REVEAL_FLASH = 0.15  # newly explored cells start brighter for this long

# Keys 1-7 trigger these solvers (when registered); Q and E stay as BFS / DFS aliases.
POWER_ORDER = ("bfs", "dfs", "astar", "dijkstra", "greedy", "bidirectional", "wall_follower")
SHORT_NAMES = {
    "bfs": "BFS",
    "dfs": "DFS",
    "astar": "A*",
    "dijkstra": "Dijkstra",
    "greedy": "Greedy",
    "bidirectional": "Bidirectional",
    "wall_follower": "Wall follower",
}


def short_name(key: str) -> str:
    return SHORT_NAMES.get(key, key.replace("_", " ").title())


def power_slots() -> dict[int, str]:
    """Number key (1-9) -> solver key, for the solvers that are currently registered.

    Slots follow :data:`POWER_ORDER` and keep their number even when an earlier
    solver is missing; any extra registered solvers take the remaining numbers.
    """
    slots = {i + 1: key for i, key in enumerate(POWER_ORDER) if key in SOLVERS}
    extras = [key for key in SOLVERS if key not in POWER_ORDER]
    free = [n for n in range(1, 10) if n not in slots and n > len(POWER_ORDER)]
    slots.update(zip(free, extras, strict=False))
    return dict(sorted(slots.items()))


@dataclass
class Power:
    """The recorded run of one solver and its playback state."""

    key: str
    path: tuple[Cell, ...]
    frontier_at: dict[Cell, float]
    """Cell -> playback time (seconds) it joined the frontier."""
    visit_at: dict[Cell, float]
    """Cell -> playback time it was expanded."""
    t: float = 0.0
    _segments: list[tuple[pygame.Rect, int, list[tuple[int, int]]]] = field(default_factory=list, repr=False)

    @classmethod
    def run(cls, maze: Maze, start: Cell, goals: Iterable[Cell], key: str) -> Power:
        events: list[tuple[StepKind, Cell]] = []
        path: tuple[Cell, ...] = ()
        for step in SOLVERS[key].func(maze, start, frozenset(goals)):
            if step.kind is StepKind.PATH:
                path = step.cells
            elif step.kind in (StepKind.FRONTIER, StepKind.VISIT):
                events.extend((step.kind, cell) for cell in step.cells)
        frontier: dict[Cell, float] = {}
        visit: dict[Cell, float] = {}
        # Spread the events evenly over the exploration phase, in the order the solver emitted them.
        n = max(len(events), 1)
        for i, (kind, cell) in enumerate(events):
            at = EXPLORE_TIME * i / n
            target = visit if kind is StepKind.VISIT else frontier
            target.setdefault(cell, at)
        return cls(key, tuple(path), frontier, visit)

    # ---------------------------------------------------------------- timeline
    @property
    def explored(self) -> int:
        return len(self.visit_at)

    @property
    def path_steps(self) -> int:
        return max(len(self.path) - 1, 0)

    @property
    def color(self) -> theme.Color:
        return theme.solver_color(self.key)

    @property
    def name(self) -> str:
        return short_name(self.key)

    @property
    def finished(self) -> bool:
        return self.t >= EXPLORE_TIME + PATH_TIME + FADE_TIME

    @property
    def path_progress(self) -> float:
        return max(0.0, min(1.0, (self.t - EXPLORE_TIME) / PATH_TIME))

    @property
    def explore_alpha(self) -> float:
        """Opacity multiplier of the exploration layer (fades out at the end)."""
        return 1.0 - max(0.0, min(1.0, (self.t - EXPLORE_TIME - PATH_TIME) / FADE_TIME))

    def update(self, dt: float) -> None:
        self.t += dt

    def stats(self, *, with_name: bool = True) -> str:
        """E.g. ``"BFS explored 143 cells · path 27"``."""
        route = f"path {self.path_steps}" if self.path else "no path"
        text = f"explored {self.explored} cells · {route}"
        return f"{self.name} {text}" if with_name else text

    # ----------------------------------------------------------------- drawing
    def draw(self, surface: pygame.Surface, level: Level, offset: tuple[int, int], view: pygame.Rect) -> None:
        """Draw onto ``surface``; ``level`` supplies geometry, ``offset`` is the camera position."""
        if self.explore_alpha > 0:
            self._draw_exploration(surface, level, offset, view)
        if self.path and self.path_progress > 0:  # a solver may find no route at all
            self._draw_path(surface, level, offset, view)

    def _draw_exploration(
        self, surface: pygame.Surface, level: Level, offset: tuple[int, int], view: pygame.Rect
    ) -> None:
        # Hot path (runs every frame for every visible cell): plain ints and dict lookups only,
        # no Rect objects, and each tile surface is looked up once per alpha level per frame.
        fade = self.explore_alpha
        t = self.t
        color = self.color
        visit_get = self.visit_at.get
        frontier_get = self.frontier_at.get
        ring = _tile(color, _quantise(150 * fade), filled=False)
        filled: dict[int, pygame.Surface | None] = {}
        settled = _tile(color, _quantise(95 * fade), filled=True)  # explored and done flashing
        flash_end = REVEAL_FLASH
        blits = []
        append = blits.append
        origin = level.cell_rect((0, 0))
        x0, y0, tile_px = origin.x + offset[0], origin.y + offset[1], origin.w
        (r0, c0), (r1, c1) = level.visible_cells(offset, view)
        for row in range(r0, r1 + 1):
            y = y0 + row * tile_px
            for col in range(c0, c1 + 1):
                cell = (row, col)
                at = visit_get(cell)
                if at is not None and at <= t:
                    age = t - at
                    if age >= flash_end:
                        tile = settled
                    else:
                        alpha = _quantise((95 + 110 * (1 - age / flash_end)) * fade)
                        tile = filled.get(alpha)
                        if tile is None and alpha not in filled:
                            tile = filled[alpha] = _tile(color, alpha, filled=True)
                else:
                    at = frontier_get(cell)
                    if at is None or at > t:
                        continue
                    tile = ring
                if tile is not None:
                    append((tile, (x0 + col * tile_px, y)))
        if blits:
            surface.fblits(blits)

    def _draw_path(self, surface: pygame.Surface, level: Level, offset: tuple[int, int], view: pygame.Rect) -> None:
        if not self._segments:
            self._segments = _segment(self.path, level)
        visible_pts = round(len(self.path) * self.path_progress)
        ox, oy = offset
        local_view = view.move(-ox, -oy).inflate(16, 16)
        color = self.color
        for bounds, first, pts in self._segments:
            count = min(len(pts), visible_pts - first)
            if count <= 0:
                break
            if not bounds.colliderect(local_view):
                continue
            shown = [(x + ox, y + oy) for x, y in pts[:count]]
            if len(shown) > 1:
                pygame.draw.lines(surface, (10, 10, 20), False, [(x + 1, y + 2) for x, y in shown], 9)
                pygame.draw.lines(surface, color, False, shown, 7)
            for p in shown:
                pygame.draw.circle(surface, color, p, 4)
        if self.path and self.path_progress >= 1:
            gx, gy = level.cell_center(self.path[-1])
            pulse = abs((self.t * 2) % 2 - 1)
            pygame.draw.circle(surface, color, (gx + ox, gy + oy), 22 + round(4 * pulse), width=3)


def _segment(
    path: tuple[Cell, ...], level: Level, size: int = 24
) -> list[tuple[pygame.Rect, int, list[tuple[int, int]]]]:
    """Split the path into chunks with bounding boxes so off-screen parts are skipped cheaply."""
    pts = [level.cell_center(c) for c in path]
    out: list[tuple[pygame.Rect, int, list[tuple[int, int]]]] = []
    if not pts:
        return out
    for i in range(0, max(len(pts) - 1, 1), size):
        chunk = pts[i : i + size + 1]
        xs, ys = [p[0] for p in chunk], [p[1] for p in chunk]
        out.append((pygame.Rect(min(xs), min(ys), max(xs) - min(xs) + 1, max(ys) - min(ys) + 1), i, chunk))
    return out


def _quantise(alpha: float) -> int:
    return max(0, min(255, int(alpha) // 12 * 12))


@theme.cached_surface
def _tile(color: theme.Color, alpha: int, filled: bool) -> pygame.Surface | None:
    """A translucent rounded square covering one cell (cached per colour/alpha: bounded memory)."""
    from maze_rescue.config import TILE

    if alpha <= 0:
        return None
    surf = pygame.Surface((TILE, TILE), pygame.SRCALPHA)
    inner = surf.get_rect().inflate(-10, -10)
    if filled:
        pygame.draw.rect(surf, (*color, alpha), inner, border_radius=10)
    else:
        pygame.draw.rect(surf, (*color, alpha), inner.inflate(-8, -8), width=3, border_radius=8)
    return surf
