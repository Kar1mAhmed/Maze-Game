"""Design tokens (colours, type scale, spacing) and small drawing helpers.

Every screen draws through these so the game looks like one product: change a
token here and the menu, HUD, options and Algorithm Lab all follow.
"""

from __future__ import annotations

import math
from functools import lru_cache

import pygame

from maze_rescue import assets

Color = tuple[int, int, int]

# --------------------------------------------------------------------- colours
BG = (24, 26, 43)
FLOOR = (43, 45, 66)
FLOOR_ALT = (47, 49, 72)
WALL = (237, 242, 244)
WALL_SHADOW = (20, 21, 36)
TEXT = (255, 255, 255)
MUTED = (160, 164, 190)
SUBTLE = (110, 114, 145)
PANEL = (16, 17, 30)
PANEL_LIGHT = (34, 36, 58)
PANEL_BORDER = (70, 74, 110)
ACCENT = (58, 134, 255)
ACCENT_2 = (131, 56, 236)
DANGER = (255, 0, 110)
SUCCESS = (56, 176, 0)
WARNING = (255, 190, 11)
GOLD = (255, 200, 60)
PRIMARY = ACCENT
"""Fill of the one main action on a screen (Play, Resume, Play again)."""
INK = (8, 9, 18)
"""Near-black used for drop shadows and dimming veils."""

# Colours used when visualising search algorithms.
FRONTIER = (255, 190, 11)
VISITED = (58, 134, 255)
CURRENT = (255, 0, 110)
PATH = (56, 176, 0)

# One colour per solver "power". Based on the Okabe-Ito palette, which stays
# distinguishable for the common kinds of colour blindness, brightened a little
# to read on the dark maze floor.
SOLVER_COLORS: dict[str, Color] = {
    "bfs": (86, 180, 233),  # sky blue
    "dfs": (230, 159, 0),  # orange
    "astar": (0, 190, 140),  # bluish green
    "dijkstra": (214, 130, 180),  # reddish purple
    "greedy": (240, 228, 66),  # yellow
    "bidirectional": (235, 105, 40),  # vermillion
    "wall_follower": (150, 150, 255),  # periwinkle
}
DEFAULT_SOLVER_COLOR = (138, 201, 38)

# ------------------------------------------------------------------ type scale
FONT_DISPLAY = 96
FONT_H1 = 64
FONT_H2 = 44
FONT_H3 = 32
FONT_BODY = 24
FONT_SMALL = 18
FONT_TINY = 14

# --------------------------------------------------------------------- spacing
SPACE_XS = 4
SPACE_S = 8
SPACE_M = 16
SPACE_L = 24
SPACE_XL = 32
SPACE_XXL = 48

RADIUS = 16
RADIUS_S = 8
PANEL_ALPHA = 215


def solver_color(key: str) -> Color:
    return SOLVER_COLORS.get(key, DEFAULT_SOLVER_COLOR)


# --------------------------------------------------------------------- helpers
def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def mix(a: Color, b: Color, t: float) -> Color:
    """Blend two colours; ``t=0`` gives ``a``, ``t=1`` gives ``b``."""
    t = max(0.0, min(1.0, t))
    return (round(lerp(a[0], b[0], t)), round(lerp(a[1], b[1], t)), round(lerp(a[2], b[2], t)))


def ease_out(t: float) -> float:
    t = max(0.0, min(1.0, t))
    return 1 - (1 - t) ** 3


@lru_cache(maxsize=512)
def text_surface(text: str, size: int, color: Color) -> pygame.Surface:
    """Rendered text, cached: HUD labels are redrawn every frame."""
    return assets.font(size).render(text, True, color)


def draw_text(
    surface: pygame.Surface,
    text: str,
    size: int,
    color: Color = TEXT,
    *,
    background: Color | None = None,
    padding: int = 0,
    shadow: bool = False,
    alpha: int = 255,
    **anchor: object,
) -> pygame.Rect:
    """Render ``text`` and blit it using a rect anchor, e.g. ``center=(x, y)``."""
    surf = text_surface(text, size, tuple(color))
    rect = surf.get_rect(**anchor) if anchor else surf.get_rect()
    if background is not None:
        pygame.draw.rect(surface, background, rect.inflate(padding * 2, padding * 2), border_radius=6)
    if alpha < 255:
        surf = surf.copy()
        surf.set_alpha(alpha)
    if shadow:
        offset = max(2, size // 24)
        shade = text_surface(text, size, (0, 0, 0)).copy()
        shade.set_alpha(min(alpha, 140))
        surface.blit(shade, rect.move(offset, offset))
    surface.blit(surf, rect)
    return rect


def text_size(text: str, size: int) -> tuple[int, int]:
    return assets.font(size).size(text)


@lru_cache(maxsize=64)
def _panel_surface(
    size: tuple[int, int], color: Color, alpha: int, radius: int, border: Color | None
) -> pygame.Surface:
    surf = pygame.Surface(size, pygame.SRCALPHA)
    rect = surf.get_rect()
    pygame.draw.rect(surf, (*color, alpha), rect, border_radius=radius)
    if border is not None:
        pygame.draw.rect(surf, (*border, min(255, alpha + 30)), rect, width=1, border_radius=radius)
    return surf


def draw_panel(
    surface: pygame.Surface,
    rect: pygame.Rect,
    *,
    color: Color = PANEL,
    alpha: int = PANEL_ALPHA,
    radius: int = RADIUS,
    border: Color | None = PANEL_BORDER,
    shadow: bool = True,
) -> pygame.Rect:
    """A rounded, translucent card: the base of every menu, HUD and dialog."""
    rect = pygame.Rect(rect)
    if shadow:
        surface.blit(_panel_surface(rect.size, (0, 0, 0), 90, radius, None), rect.move(0, 6))
    surface.blit(_panel_surface(rect.size, color, alpha, radius, border), rect)
    return rect


@lru_cache(maxsize=8)
def veil(size: tuple[int, int], color: Color, alpha: int) -> pygame.Surface:
    surf = pygame.Surface(size, pygame.SRCALPHA)
    surf.fill((*color, alpha))
    return surf


_CACHES: list = []


def cached_surface(func):
    """``lru_cache`` for functions returning Surfaces, cleared by :func:`clear_cache`."""
    wrapped = lru_cache(maxsize=256)(func)
    _CACHES.append(wrapped)
    return wrapped


def clear_cache() -> None:
    """Forget cached renders (call after pygame is re-initialised)."""
    text_surface.cache_clear()
    tracked_text.cache_clear()
    _panel_surface.cache_clear()
    veil.cache_clear()
    for cache in _CACHES:
        cache.cache_clear()


@lru_cache(maxsize=64)
def tracked_text(text: str, size: int, color: Color, spacing: int = 2) -> pygame.Surface:
    """Letter-spaced text (for small all-caps labels such as ``HOW TO PLAY``), cached."""
    font = assets.font(size)
    glyphs = [font.render(ch, True, color) for ch in text]
    width = sum(g.get_width() for g in glyphs) + spacing * max(0, len(glyphs) - 1)
    surf = pygame.Surface((max(1, width), font.get_height()), pygame.SRCALPHA)
    x = 0
    for g in glyphs:
        surf.blit(g, (x, 0))
        x += g.get_width() + spacing
    return surf


def draw_label(
    surface: pygame.Surface, text: str, color: Color = MUTED, *, size: int = FONT_TINY, **anchor
) -> pygame.Rect:
    """A small letter-spaced caption, e.g. a section title inside a card."""
    surf = tracked_text(text, size, tuple(color))
    rect = surf.get_rect(**anchor)
    surface.blit(surf, rect)
    return rect


def dim(surface: pygame.Surface, alpha: int = 160, color: Color = (8, 9, 18)) -> None:
    """Darken the whole surface (behind dialogs)."""
    surface.blit(veil(surface.get_size(), color, alpha), (0, 0))


def draw_keycap(surface: pygame.Surface, label: str, *, size: int = FONT_TINY, **anchor: object) -> pygame.Rect:
    """A small rounded key label such as ``[ESC]`` for hints and legends."""
    w, h = text_size(label, size)
    rect = pygame.Rect(0, 0, max(w + 12, h + 6), h + 4)
    for name, value in anchor.items():
        setattr(rect, name, value)
    pygame.draw.rect(surface, PANEL_LIGHT, rect, border_radius=5)
    pygame.draw.rect(surface, PANEL_BORDER, rect, width=1, border_radius=5)
    draw_text(surface, label, size, TEXT, center=rect.center)
    return rect


def draw_arrow(surface: pygame.Surface, center: tuple[int, int], direction: int, size: int, color: Color) -> None:
    """A filled triangle pointing left (``-1``) or right (``+1``)."""
    cx, cy = center
    half = size // 2
    tip = cx + direction * half
    back = cx - direction * half
    pygame.draw.polygon(surface, color, [(tip, cy), (back, cy - half), (back, cy + half)])


def star_points(center: tuple[float, float], outer: float, inner: float | None = None) -> list[tuple[float, float]]:
    inner = outer * 0.45 if inner is None else inner
    cx, cy = center
    pts = []
    for i in range(10):
        r = outer if i % 2 == 0 else inner
        a = -math.pi / 2 + i * math.pi / 5
        pts.append((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def draw_star(surface: pygame.Surface, center: tuple[float, float], radius: float, filled: bool) -> None:
    pts = star_points(center, radius)
    if filled:
        pygame.draw.polygon(surface, GOLD, pts)
        pygame.draw.polygon(surface, mix(GOLD, (255, 255, 255), 0.4), pts, width=2)
    else:
        pygame.draw.polygon(surface, PANEL_LIGHT, pts)
        pygame.draw.polygon(surface, PANEL_BORDER, pts, width=2)


def draw_progress(
    surface: pygame.Surface,
    rect: pygame.Rect,
    fraction: float,
    color: Color,
    *,
    track: Color = PANEL_LIGHT,
) -> None:
    """Rounded progress bar filled to ``fraction`` (0..1)."""
    rect = pygame.Rect(rect)
    radius = rect.h // 2
    pygame.draw.rect(surface, track, rect, border_radius=radius)
    fraction = max(0.0, min(1.0, fraction))
    if fraction > 0:
        fill = rect.copy()
        fill.w = max(rect.h, round(rect.w * fraction))
        pygame.draw.rect(surface, color, fill, border_radius=radius)
        gloss = fill.inflate(-6, -rect.h // 2)
        gloss.top = fill.top + 3
        if gloss.w > 0 and gloss.h > 0:
            pygame.draw.rect(surface, mix(color, (255, 255, 255), 0.3), gloss, border_radius=gloss.h // 2)
