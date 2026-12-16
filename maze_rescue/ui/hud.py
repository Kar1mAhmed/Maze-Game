"""In-game heads-up display: top bar (rescued, bomb timer, active power) and power legend."""

from __future__ import annotations

import math
from collections.abc import Mapping

import pygame

from maze_rescue import assets
from maze_rescue.ui import theme

HUD_HEIGHT = 64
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
    surface.blit(theme.veil(bar.size, theme.PANEL, 235), bar)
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
        label = "No power active"
        theme.draw_text(surface, label, theme.FONT_SMALL, theme.MUTED, midright=(x, cy))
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


def draw_legend(
    surface: pygame.Surface,
    slots: Mapping[int, str],
    names: Mapping[str, str],
    active: str | None,
    bottomright: tuple[int, int],
) -> pygame.Rect:
    """Bottom-right card listing the power keys plus the other controls."""
    row_h = 24
    extra = [("M", "Minimap"), ("P", "Pause")]
    rows = len(slots) + len(extra)
    rect = pygame.Rect(0, 0, 208, 40 + rows * row_h + 10)
    rect.bottomright = bottomright
    theme.draw_panel(surface, rect, radius=theme.RADIUS_S + 4, alpha=200)
    theme.draw_text(surface, "POWERS", theme.FONT_TINY, theme.MUTED, topleft=(rect.left + 14, rect.top + 10))
    theme.draw_text(surface, "show path", theme.FONT_TINY, theme.SUBTLE, topright=(rect.right - 14, rect.top + 10))
    y = rect.top + 40
    for number, key in slots.items():
        color = theme.solver_color(key)
        row = pygame.Rect(rect.left + 6, y - 2, rect.w - 12, row_h)
        if key == active:
            pygame.draw.rect(surface, theme.mix(theme.PANEL_LIGHT, color, 0.25), row, border_radius=6)
        theme.draw_keycap(surface, str(number), midleft=(rect.left + 14, y + row_h // 2 - 2))
        pygame.draw.circle(surface, color, (rect.left + 50, y + row_h // 2 - 2), 5)
        text_color = theme.TEXT if key == active else theme.mix(theme.MUTED, theme.TEXT, 0.4)
        theme.draw_text(surface, names[key], theme.FONT_SMALL - 2, text_color, midleft=(rect.left + 62, y + 10))
        y += row_h
    pygame.draw.line(surface, theme.PANEL_BORDER, (rect.left + 14, y + 2), (rect.right - 14, y + 2))
    y += 6
    for key, label in extra:
        theme.draw_keycap(surface, key, midleft=(rect.left + 14, y + row_h // 2 - 2))
        theme.draw_text(surface, label, theme.FONT_SMALL - 2, theme.MUTED, midleft=(rect.left + 62, y + 10))
        y += row_h
    return rect
