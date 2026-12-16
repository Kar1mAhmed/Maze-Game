"""Shared colours and text helpers so every screen looks consistent."""

from __future__ import annotations

import pygame

from maze_rescue import assets

BG = (24, 26, 43)
FLOOR = (43, 45, 66)
WALL = (237, 242, 244)
TEXT = (255, 255, 255)
MUTED = (160, 164, 190)
PANEL = (16, 17, 30)
ACCENT = (58, 134, 255)
ACCENT_2 = (131, 56, 236)
DANGER = (255, 0, 110)
SUCCESS = (56, 176, 0)
WARNING = (255, 190, 11)

# Colours used when visualising search algorithms.
FRONTIER = (255, 190, 11)
VISITED = (58, 134, 255)
CURRENT = (255, 0, 110)
PATH = (56, 176, 0)

SOLVER_COLORS = {
    "bfs": (255, 89, 94),
    "dfs": (255, 202, 58),
}
DEFAULT_SOLVER_COLOR = (138, 201, 38)


def solver_color(key: str) -> tuple[int, int, int]:
    return SOLVER_COLORS.get(key, DEFAULT_SOLVER_COLOR)


def draw_text(
    surface: pygame.Surface,
    text: str,
    size: int,
    color: tuple[int, int, int] = TEXT,
    *,
    background: tuple[int, int, int] | None = None,
    padding: int = 0,
    **anchor: object,
) -> pygame.Rect:
    """Render ``text`` and blit it using a rect anchor, e.g. ``center=(x, y)``."""
    surf = assets.font(size).render(text, True, color)
    rect = surf.get_rect(**anchor) if anchor else surf.get_rect()
    if background is not None:
        pygame.draw.rect(surface, background, rect.inflate(padding * 2, padding * 2), border_radius=6)
    surface.blit(surf, rect)
    return rect
