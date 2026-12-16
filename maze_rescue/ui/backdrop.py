"""Animated backdrop shared by the title, options and results screens.

Three layers, all rendered once and cached:

* the low-poly art, blurred and darkened with a vignette so cards and text on
  top stay readable;
* a faint procedurally generated maze that drifts slowly (parallax);
* optionally, a solver path that traces itself through that maze, in the
  colour of a different power each loop.

The drift is driven by ``pygame.time.get_ticks()`` rather than a scene clock,
so switching between screens never makes the background jump.
"""

from __future__ import annotations

import math

import pygame

from maze_rescue import assets
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.ui import theme

CELL = 64
DRIFT = 40
"""Pixels the maze layer can travel in each direction."""
WALL_COLOR = (150, 160, 230)
WALL_ALPHA = 30
TRACE_SECONDS = 9.0
"""One trace loop: draw the path, hold it, fade it out."""
TRACE_ORDER = ("astar", "bfs", "greedy", "dfs", "dijkstra", "bidirectional")


@theme.cached_surface
def art() -> pygame.Surface:
    """The low-poly art, softened (downscale + upscale blur), darkened and vignetted."""
    w, h = WINDOW_SIZE
    raw = assets.image("Background3.png")
    small = pygame.transform.smoothscale(raw, (w // 10, h // 10))
    surf = pygame.transform.smoothscale(small, (w, h))
    if pygame.display.get_surface() is not None:
        surf = surf.convert()
    surf.blit(theme.veil((w, h), theme.BG, 150), (0, 0))
    # Vignette: a tiny radial alpha map scaled up is smooth and cheap to build.
    vw, vh = 32, 18
    vig = pygame.Surface((vw, vh), pygame.SRCALPHA)
    for y in range(vh):
        for x in range(vw):
            dx, dy = (x + 0.5) / vw * 2 - 1, (y + 0.5) / vh * 2 - 1
            d = min(1.0, math.hypot(dx, dy) / math.sqrt(2))
            vig.set_at((x, y), (*theme.INK, round(200 * d**2.2)))
    surf.blit(pygame.transform.smoothscale(vig, (w, h)), (0, 0))
    return surf


def _maze():
    from maze_rescue.algorithms import generate_maze

    w, h = WINDOW_SIZE
    cols, rows = (w + 2 * DRIFT) // CELL + 1, (h + 2 * DRIFT) // CELL + 1
    return generate_maze(rows, cols, "backtracker", seed=7, braid=0.2)


@theme.cached_surface
def maze_layer() -> pygame.Surface:
    """Faint maze walls on black, blitted additively.

    An additive blit of an opaque surface is ~5x cheaper than an alpha or
    colour-keyed one (it matters in the browser build), and on the dark
    backdrop it looks the same as translucent walls.
    """
    from maze_rescue.core.maze import Direction

    maze = _maze()
    color = tuple(round(c * WALL_ALPHA / 255) for c in WALL_COLOR)
    surf = pygame.Surface((maze.cols * CELL + 4, maze.rows * CELL + 4))
    surf.fill((0, 0, 0))
    for row, col in maze.cells():
        x, y = col * CELL + 2, row * CELL + 2
        if maze.has_wall((row, col), Direction.S):
            pygame.draw.line(surf, color, (x, y + CELL), (x + CELL, y + CELL), 3)
        if maze.has_wall((row, col), Direction.E):
            pygame.draw.line(surf, color, (x + CELL, y), (x + CELL, y + CELL), 3)
    return surf.convert() if pygame.display.get_surface() is not None else surf


@theme.cached_surface
def trace_points() -> tuple[tuple[int, int], ...]:
    """Pixel points (in maze-layer space) of a corner-to-corner solver path."""
    from maze_rescue.algorithms import solve

    maze = _maze()
    path = solve(maze, (0, 0), [(maze.rows - 1, maze.cols - 1)], "astar").path
    return tuple((c * CELL + CELL // 2 + 2, r * CELL + CELL // 2 + 2) for r, c in path)


def offset(seconds: float) -> tuple[int, int]:
    """Top-left of the maze layer on screen: a slow Lissajous drift, always covering the window."""
    return (
        round(-DRIFT - DRIFT * math.sin(seconds * 0.09)),
        round(-DRIFT - DRIFT * math.sin(seconds * 0.061 + 1.3)),
    )


def draw(surface: pygame.Surface, *, trace: bool = False, seconds: float | None = None) -> None:
    t = pygame.time.get_ticks() / 1000 if seconds is None else seconds
    surface.blit(art(), (0, 0))
    ox, oy = offset(t)
    surface.blit(maze_layer(), (ox, oy), special_flags=pygame.BLEND_RGB_ADD)
    if trace:
        _draw_trace(surface, t, (ox, oy))


def _draw_trace(surface: pygame.Surface, t: float, origin: tuple[int, int]) -> None:
    pts = trace_points()
    if len(pts) < 2:
        return
    loop, phase = divmod(t / TRACE_SECONDS, 1.0)
    key = TRACE_ORDER[int(loop) % len(TRACE_ORDER)]
    color = theme.solver_color(key)
    grow = theme.ease_out(phase / 0.6)  # 0..60%: draw, then hold, then fade
    fade = 1.0 - max(0.0, (phase - 0.85) / 0.15)
    n = max(2, round(len(pts) * grow))
    ox, oy = origin
    shown = [(x + ox, y + oy) for x, y in pts[:n]]
    pygame.draw.lines(surface, theme.mix(theme.BG, color, 0.3 * fade), False, shown, 3)
    if grow < 1:
        hx, hy = shown[-1]
        pygame.draw.circle(surface, theme.mix(theme.BG, color, 0.45), (hx, hy), 7)
        pygame.draw.circle(surface, theme.mix(theme.BG, (255, 255, 255), 0.7), (hx, hy), 3)
