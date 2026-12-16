"""Lab-only colours, palettes and cached text rendering."""

from __future__ import annotations

from functools import lru_cache

import pygame

from maze_rescue import assets
from maze_rescue.ui import theme

Color = tuple[int, int, int]

# Surfaces
PANEL = theme.PANEL
CARD = (30, 32, 52)
CARD_HOVER = (44, 47, 74)
BORDER = (58, 61, 92)
TEXT = theme.TEXT
MUTED = theme.MUTED
DIM = (104, 108, 138)
ACCENT = theme.ACCENT

# Maze cells
FLOOR = (40, 42, 64)
ROCK = (17, 18, 31)
WALL = (214, 220, 236)
WALL_DIM = (44, 46, 70)
GEN_FRONTIER = (122, 92, 24)
GEN_EARLY = (70, 56, 128)
FRONTIER = theme.FRONTIER
CURRENT = theme.CURRENT
START = (46, 213, 115)
GOAL = (255, 71, 87)
MUD = (122, 88, 46)
OUTLINE = (12, 12, 20)

RANK_COLORS = {1: (255, 196, 0), 2: (200, 206, 220), 3: (214, 137, 66)}

# Visit-order heatmap: early (deep indigo) -> late (pale mint). Cool tones keep
# the warm solver path colours readable on top.
_HEAT_STOPS: list[Color] = [
    (36, 30, 96),
    (40, 72, 160),
    (30, 132, 190),
    (40, 186, 182),
    (122, 222, 160),
    (214, 244, 170),
]

# Distinct colours for solvers the shared theme has no colour for.
FALLBACK_SOLVER_COLORS: list[Color] = [
    (255, 89, 94),
    (255, 202, 58),
    (138, 201, 38),
    (25, 196, 255),
    (199, 125, 255),
    (255, 146, 76),
    (255, 112, 196),
    (120, 255, 214),
]


def lerp(a: Color, b: Color, t: float) -> Color:
    return (
        round(a[0] + (b[0] - a[0]) * t),
        round(a[1] + (b[1] - a[1]) * t),
        round(a[2] + (b[2] - a[2]) * t),
    )


def _gradient(stops: list[Color], n: int) -> list[Color]:
    out = []
    for i in range(n):
        t = i / (n - 1) * (len(stops) - 1)
        k = min(int(t), len(stops) - 2)
        out.append(lerp(stops[k], stops[k + 1], t - k))
    return out


HEAT: list[Color] = _gradient(_HEAT_STOPS, 256)


def heat(t: float) -> Color:
    return HEAT[max(0, min(255, int(t * 255)))]


def shade(color: Color, factor: float) -> Color:
    return (int(color[0] * factor), int(color[1] * factor), int(color[2] * factor))


def terrain_floor(cost: int) -> Color:
    return lerp(FLOOR, MUD, (cost - 1) / 8)


def terrain_factor(cost: int) -> float:
    """Darkening applied to coloured cells on expensive terrain."""
    return 1.0 - 0.065 * (cost - 1)


def solver_colors(keys: list[str]) -> dict[str, Color]:
    """Theme colour per solver; solvers without one (or with a clashing one) get a distinct fallback."""
    out: dict[str, Color] = {}
    used: set[Color] = set()
    for key in keys:
        color = theme.SOLVER_COLORS.get(key)
        if color is not None and color not in used:
            out[key] = color
            used.add(color)
    spare = [c for c in FALLBACK_SOLVER_COLORS if c not in used]
    for key in keys:
        if key not in out:
            out[key] = spare.pop(0) if spare else theme.solver_color(key)
    return out


@lru_cache(maxsize=2048)
def text(content: str, size: int, color: Color = TEXT) -> pygame.Surface:
    """Rendered text, cached (the panel redraws the same labels every frame)."""
    return assets.font(size).render(content, True, color)


def blit_text(surface: pygame.Surface, content: str, size: int, color: Color = TEXT, **anchor: object) -> pygame.Rect:
    surf = text(content, size, color)
    rect = surf.get_rect(**anchor)
    surface.blit(surf, rect)
    return rect


def wrap(content: str, size: int, width: int) -> list[str]:
    font = assets.font(size)
    lines: list[str] = []
    line = ""
    for word in content.split():
        candidate = f"{line} {word}".strip()
        if line and font.size(candidate)[0] > width:
            lines.append(line)
            line = word
        else:
            line = candidate
    if line:
        lines.append(line)
    return lines


def clear_caches() -> None:
    text.cache_clear()
