"""In-game heads-up display.

Two slim bars frame the maze and never overlap it: the top bar (kids rescued,
bomb timer, active power stats) and the bottom bar (power key chips and the
other controls). :func:`view_rect` is the area left for the maze.
"""

from __future__ import annotations

import math
from collections.abc import Mapping

import pygame

from maze_rescue import assets
from maze_rescue.ui import theme

HUD_HEIGHT = 64
BOTTOM_HEIGHT = 40
CHIP_FONT = theme.FONT_SMALL - 2
ICON = 26
MAX_ICONS = 10
TIMER_WIDTH = 380


def draw_top_bar(
    surface: pygame.Surface,
    *,
    rescued: int,
    total: int,
    time_left: float,
    time_limit: float,
    warning_seconds: float,
    power: tuple[str, str, theme.Color] | None,
    clock: float,
) -> None:
    """``power`` is ``(name, stats, colour)`` for the active solver, or ``None``."""
    width = surface.get_width()
    bar = pygame.Rect(0, 0, width, HUD_HEIGHT)
    surface.fill(theme.PANEL, bar)  # opaque: the maze view starts below it
    pygame.draw.line(surface, theme.PANEL_BORDER, (0, HUD_HEIGHT - 1), (width, HUD_HEIGHT - 1))
    cy = HUD_HEIGHT // 2
    _draw_rescued(surface, rescued, total, (theme.SPACE_L, cy))
    _draw_timer(surface, time_left, time_limit, warning_seconds, clock, (width // 2, cy))
    _draw_power_chip(surface, power, (width - theme.SPACE_L, cy))


@theme.cached_surface
def _kid_icon(variant: int, rescued: bool) -> pygame.Surface:
    img = assets.image(f"kid-{variant}.png", (ICON - 2, ICON - 2))
    if rescued:
        return img
    img = img.copy()  # not yet rescued: dark silhouette
    img.fill((60, 62, 90, 255), special_flags=pygame.BLEND_RGBA_MIN)
    return img


def _draw_rescued(surface: pygame.Surface, rescued: int, total: int, midleft: tuple[int, int]) -> None:
    x, cy = midleft
    theme.draw_text(surface, "RESCUED", theme.FONT_TINY, theme.MUTED, bottomleft=(x, cy - 3))
    y = cy + 1
    shown = min(total, MAX_ICONS)
    for i in range(shown):
        surface.blit(_kid_icon(i % 4, i < rescued), (x + i * ICON, y))
    theme.draw_text(
        surface,
        f"{rescued}/{total}",
        theme.FONT_BODY,
        theme.SUCCESS if rescued == total and total else theme.TEXT,
        midleft=(x + shown * ICON + theme.SPACE_S, cy),
    )


def _draw_timer(
    surface: pygame.Surface,
    time_left: float,
    time_limit: float,
    warning_seconds: float,
    clock: float,
    center: tuple[int, int],
) -> None:
    cx, cy = center
    danger = time_left <= warning_seconds
    color = theme.ACCENT
    if danger:
        pulse = 0.5 + 0.5 * math.sin(clock * 10)
        color = theme.mix(theme.DANGER, (255, 90, 90), pulse)
    elif time_limit and time_left / time_limit < 0.35:
        color = theme.WARNING
    bomb = assets.image("time-bomb.png", (32, 32))
    track = pygame.Rect(0, 0, TIMER_WIDTH, 14)
    track.center = (cx + 10, cy)
    shake = round(2 * math.sin(clock * 40)) if danger else 0
    surface.blit(bomb, bomb.get_rect(midright=(track.left - theme.SPACE_S + shake, cy)))
    theme.draw_progress(surface, track, time_left / time_limit if time_limit else 0, color)
    text_color = theme.DANGER if danger else theme.TEXT
    theme.draw_text(surface, f"{time_left:4.1f}s", theme.FONT_BODY, text_color, midleft=(track.right + 12, cy))


def _draw_power_chip(surface: pygame.Surface, power: tuple[str, str, theme.Color] | None, midright) -> None:
    x, cy = midright
    if power is None:
        r = theme.draw_text(surface, "for a path power", theme.FONT_SMALL, theme.MUTED, midright=(x, cy))
        r = theme.draw_keycap(surface, "7", midright=(r.left - theme.SPACE_S, cy))
        r = theme.draw_text(surface, "-", theme.FONT_SMALL, theme.MUTED, midright=(r.left - 3, cy))
        theme.draw_keycap(surface, "1", midright=(r.left - 3, cy))
        return
    name, stats, color = power
    nw = theme.text_size(name, theme.FONT_SMALL)[0]
    sw = theme.text_size(stats, theme.FONT_TINY)[0]
    w = max(nw, sw) + 44
    chip = pygame.Rect(0, 0, w, HUD_HEIGHT - 16)
    chip.midright = (x, cy)
    pygame.draw.rect(surface, theme.mix(theme.PANEL_LIGHT, color, 0.18), chip, border_radius=theme.RADIUS_S + 2)
    pygame.draw.rect(surface, color, chip, width=2, border_radius=theme.RADIUS_S + 2)
    pygame.draw.circle(surface, color, (chip.left + 18, cy), 6)
    theme.draw_text(surface, name, theme.FONT_SMALL, theme.TEXT, bottomleft=(chip.left + 32, cy + 3))
    theme.draw_text(surface, stats, theme.FONT_TINY, theme.MUTED, topleft=(chip.left + 32, cy + 3))


def view_rect(size: tuple[int, int]) -> pygame.Rect:
    """Screen area the maze is drawn in: everything between the top and bottom bars."""
    w, h = size
    return pygame.Rect(0, HUD_HEIGHT, w, h - HUD_HEIGHT - BOTTOM_HEIGHT)


def bottom_bar_rect(size: tuple[int, int]) -> pygame.Rect:
    w, h = size
    return pygame.Rect(0, h - BOTTOM_HEIGHT, w, BOTTOM_HEIGHT)


def draw_bottom_bar(
    surface: pygame.Surface,
    slots: Mapping[int, str],
    names: Mapping[str, str],
    active: str | None,
    *,
    minimap: bool = True,
) -> pygame.Rect:
    """Slim strip under the maze: one key chip per power (the active one lit) plus the other controls."""
    rect = bottom_bar_rect(surface.get_size())
    items = tuple((number, key, names[key]) for number, key in slots.items())
    surface.blit(_bottom_bar(rect.w, items, active, minimap), rect)
    return rect


@theme.cached_surface
def _bottom_bar(width: int, items: tuple[tuple[int, str, str], ...], active: str | None, minimap: bool):
    """Rendered once per (active power, minimap on/off): the bar costs a single blit per frame."""
    surf = pygame.Surface((width, BOTTOM_HEIGHT))
    surf.fill(theme.PANEL)
    pygame.draw.line(surf, theme.PANEL_BORDER, (0, 0), (width, 0))
    cy = BOTTOM_HEIGHT // 2
    x = theme.SPACE_L
    x = theme.draw_label(surf, "POWERS", theme.SUBTLE, midleft=(x, cy)).right + theme.SPACE_M
    for number, key, name in items:
        color = theme.solver_color(key)
        on = key == active
        name_w = theme.text_size(name, CHIP_FONT)[0]
        chip = pygame.Rect(x, cy - 13, 50 + name_w, 26)
        if on:
            pygame.draw.rect(surf, theme.mix(theme.PANEL_LIGHT, color, 0.3), chip, border_radius=13)
            pygame.draw.rect(surf, color, chip, width=1, border_radius=13)
        cap = theme.draw_keycap(surf, str(number), midleft=(chip.left + 4, cy))
        pygame.draw.circle(surf, color, (cap.right + 9, cy), 4)
        text = theme.TEXT if on else theme.mix(theme.MUTED, theme.TEXT, 0.25)
        theme.draw_text(surf, name, CHIP_FONT, text, midleft=(cap.right + 18, cy))
        x = chip.right + theme.SPACE_XS
    right = width - theme.SPACE_L
    for keys, label in ((("P",), "Pause"), (("M",), "Map" if minimap else "Map off")):
        r = theme.draw_text(surf, label, CHIP_FONT, theme.MUTED, midright=(right, cy))
        right = r.left - theme.SPACE_S
        for k in keys:
            right = theme.draw_keycap(surf, k, midright=(right, cy)).left - theme.SPACE_XS
        right -= theme.SPACE_M
    return surf.convert() if pygame.display.get_surface() is not None else surf
