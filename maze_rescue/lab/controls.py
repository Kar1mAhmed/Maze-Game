"""Small widgets for the Lab's control panel.

They read their state through callables, so keyboard shortcuts and clicks
always show the same values without syncing anything.
"""

from __future__ import annotations

import math
from collections.abc import Callable

import pygame

from maze_rescue.lab import style


class Widget:
    def __init__(self, rect: pygame.Rect | tuple[int, int, int, int]) -> None:
        self.rect = pygame.Rect(rect)
        self.hovered = False

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True if the event was consumed."""
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        return False

    def draw(self, surface: pygame.Surface) -> None: ...


class PushButton(Widget):
    def __init__(
        self,
        rect: tuple[int, int, int, int],
        label: Callable[[], str] | str,
        on_click: Callable[[], None],
        *,
        hint: str = "",
        active: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(rect)
        self.label = label if callable(label) else (lambda: label)
        self.on_click = on_click
        self.hint = hint
        self.active = active or (lambda: False)

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.on_click()
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        on = self.active()
        bg = style.ACCENT if on else (style.CARD_HOVER if self.hovered else style.CARD)
        pygame.draw.rect(surface, bg, self.rect, border_radius=8)
        pygame.draw.rect(surface, style.BORDER if not on else style.ACCENT, self.rect, 1, border_radius=8)
        if self.hint:
            style.blit_text(surface, self.label(), 16, style.TEXT, center=(self.rect.centerx, self.rect.centery - 5))
            hint_color = style.TEXT if on else style.DIM
            style.blit_text(surface, self.hint, 11, hint_color, center=(self.rect.centerx, self.rect.bottom - 9))
        else:
            style.blit_text(surface, self.label(), 16, style.TEXT, center=(self.rect.centerx, self.rect.centery + 2))


class Toggle(Widget):
    """A labelled on/off switch."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        label: str,
        value: Callable[[], bool],
        on_toggle: Callable[[], None],
        *,
        hint: str = "",
    ) -> None:
        super().__init__(rect)
        self.label = label
        self.value = value
        self.on_toggle = on_toggle
        self.hint = hint

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.on_toggle()
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        on = self.value()
        pygame.draw.rect(surface, style.CARD_HOVER if self.hovered else style.CARD, self.rect, border_radius=8)
        pygame.draw.rect(surface, style.BORDER, self.rect, 1, border_radius=8)
        track = pygame.Rect(self.rect.x + 8, self.rect.centery - 7, 26, 14)
        pygame.draw.rect(surface, style.ACCENT if on else style.BORDER, track, border_radius=7)
        knob_x = track.right - 7 if on else track.x + 7
        pygame.draw.circle(surface, style.TEXT, (knob_x, track.centery), 5)
        style.blit_text(
            surface, self.label, 15, style.TEXT if on else style.MUTED, midleft=(track.right + 7, track.centery + 1)
        )
        if self.hint:
            style.blit_text(surface, self.hint, 12, style.DIM, midright=(self.rect.right - 10, self.rect.centery + 1))


class Selector(Widget):
    """``< value >`` cycler."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        value: Callable[[], str],
        on_prev: Callable[[], None],
        on_next: Callable[[], None],
        *,
        hint: str = "",
    ) -> None:
        super().__init__(rect)
        self.value = value
        self.on_prev = on_prev
        self.on_next = on_next
        self.hint = hint

    @property
    def prev_rect(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x, self.rect.y, 30, self.rect.h)

    @property
    def next_rect(self) -> pygame.Rect:
        return pygame.Rect(self.rect.right - 30, self.rect.y, 30, self.rect.h)

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            if self.prev_rect.collidepoint(event.pos):
                self.on_prev()
            else:
                self.on_next()
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, style.CARD_HOVER if self.hovered else style.CARD, self.rect, border_radius=8)
        pygame.draw.rect(surface, style.BORDER, self.rect, 1, border_radius=8)
        for r, glyph in ((self.prev_rect, "<"), (self.next_rect, ">")):
            style.blit_text(surface, glyph, 18, style.ACCENT, center=(r.centerx, r.centery + 1))
        style.blit_text(surface, self.value(), 16, style.TEXT, center=(self.rect.centerx, self.rect.centery + 1))


class LogSlider(Widget):
    """Horizontal slider over ``0..1``; the owner maps it to a log scale."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        value: Callable[[], float],
        on_change: Callable[[float], None],
        label: Callable[[], str],
    ) -> None:
        super().__init__(rect)
        self.value = value
        self.on_change = on_change
        self.label = label
        self.dragging = False

    @property
    def track(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x + 8, self.rect.bottom - 12, self.rect.w - 16, 6)

    def _set_from(self, x: int) -> None:
        t = (x - self.track.x) / self.track.w
        self.on_change(min(1.0, max(0.0, t)))

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1 and self.rect.collidepoint(event.pos):
            self.dragging = True
            self._set_from(event.pos[0])
            return True
        if event.type == pygame.MOUSEMOTION and self.dragging:
            self._set_from(event.pos[0])
            return True
        if event.type == pygame.MOUSEBUTTONUP and self.dragging:
            self.dragging = False
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        track = self.track
        style.blit_text(surface, "SPEED", 13, style.MUTED, topleft=(self.rect.x, self.rect.y))
        style.blit_text(surface, self.label(), 15, style.TEXT, topright=(self.rect.right, self.rect.y - 1))
        style.blit_text(surface, "-  /  +", 12, style.DIM, midtop=(self.rect.centerx, self.rect.y + 1))
        pygame.draw.rect(surface, style.CARD, track, border_radius=3)
        v = self.value()
        filled = track.copy()
        filled.w = max(6, int(track.w * v))
        pygame.draw.rect(surface, style.ACCENT, filled, border_radius=3)
        # Tick marks at 1, 10, 100, 1000 steps/s.
        for i in range(4):
            x = track.x + int(track.w * i / 3)
            pygame.draw.line(surface, style.BORDER, (x, track.bottom + 2), (x, track.bottom + 5))
        knob = (track.x + int(track.w * v), track.centery)
        pygame.draw.circle(surface, style.TEXT, knob, 8 if (self.hovered or self.dragging) else 7)


def speed_from_slider(v: float) -> float:
    """Map slider position to steps per second: 1 .. 1000 on a log scale; ``inf`` at the top."""
    if v >= 0.995:
        return math.inf
    return 10 ** (3 * max(0.0, v))
