"""Small widgets for the Lab's control panel.

They read their state through callables, so keyboard shortcuts and clicks
always show the same values without syncing anything. ``state()`` returns a
hashable snapshot of what a widget would draw, which lets the scene cache the
whole panel and redraw it only when something changed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

import pygame

from maze_rescue.lab import style


class Widget:
    def __init__(self, rect: pygame.Rect | tuple[int, int, int, int]) -> None:
        self.rect = pygame.Rect(rect)
        self.hovered = False
        self.visible: Callable[[], bool] = lambda: True

    def handle_event(self, event: pygame.event.Event) -> bool:
        """Return True if the event was consumed."""
        if not self.visible():
            self.hovered = False
            return False
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        return False

    def clicked(self, event: pygame.event.Event) -> bool:
        return (
            self.visible()
            and event.type == pygame.MOUSEBUTTONDOWN
            and event.button == 1
            and self.rect.collidepoint(event.pos)
        )

    def state(self) -> tuple[object, ...]:
        return (self.hovered,)

    def draw(self, surface: pygame.Surface) -> None: ...


class PushButton(Widget):
    def __init__(
        self,
        rect: tuple[int, int, int, int],
        label: Callable[[], str] | str,
        on_click: Callable[[], None],
        *,
        primary: bool = False,
        size: int = 16,
        active: Callable[[], bool] | None = None,
    ) -> None:
        super().__init__(rect)
        self.label = label if callable(label) else (lambda: label)
        self.on_click = on_click
        self.primary = primary
        self.size = size
        self.active = active or (lambda: False)

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if self.clicked(event):
            self.on_click()
            return True
        return False

    def state(self) -> tuple[object, ...]:
        return (self.hovered, self.label(), self.active())

    def draw(self, surface: pygame.Surface) -> None:
        if self.primary:
            bg = style.lerp(style.ACCENT, (255, 255, 255), 0.18) if self.hovered else style.ACCENT
            pygame.draw.rect(surface, style.OUTLINE, self.rect.move(0, 3), border_radius=10)
            pygame.draw.rect(surface, bg, self.rect, border_radius=10)
        else:
            on = self.active()
            bg = style.ACCENT if on else (style.CARD_HOVER if self.hovered else style.CARD)
            pygame.draw.rect(surface, bg, self.rect, border_radius=8)
            pygame.draw.rect(surface, style.ACCENT if on else style.BORDER, self.rect, 1, border_radius=8)
        style.blit_text(surface, self.label(), self.size, style.TEXT, center=(self.rect.centerx, self.rect.centery + 1))


class Toggle(Widget):
    """A labelled on/off switch."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        label: str,
        value: Callable[[], bool],
        on_toggle: Callable[[], None],
        *,
        note: str = "",
    ) -> None:
        super().__init__(rect)
        self.label = label
        self.value = value
        self.on_toggle = on_toggle
        self.note = note

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if self.clicked(event):
            self.on_toggle()
            return True
        return False

    def state(self) -> tuple[object, ...]:
        return (self.hovered, self.value())

    def draw(self, surface: pygame.Surface) -> None:
        on = self.value()
        pygame.draw.rect(surface, style.CARD_HOVER if self.hovered else style.CARD, self.rect, border_radius=8)
        pygame.draw.rect(surface, style.BORDER, self.rect, 1, border_radius=8)
        track = pygame.Rect(self.rect.x + 9, self.rect.centery - 7, 26, 14)
        pygame.draw.rect(surface, style.ACCENT if on else style.BORDER, track, border_radius=7)
        knob_x = track.right - 7 if on else track.x + 7
        pygame.draw.circle(surface, style.TEXT, (knob_x, track.centery), 5)
        r = style.blit_text(
            surface, self.label, 15, style.TEXT if on else style.MUTED, midleft=(track.right + 8, track.centery + 1)
        )
        if self.note:
            style.blit_text(surface, self.note, 12, style.DIM, midleft=(r.right + 6, track.centery + 1))


class Selector(Widget):
    """``< value >`` cycler."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        value: Callable[[], str],
        on_prev: Callable[[], None],
        on_next: Callable[[], None],
    ) -> None:
        super().__init__(rect)
        self.value = value
        self.on_prev = on_prev
        self.on_next = on_next

    @property
    def prev_rect(self) -> pygame.Rect:
        return pygame.Rect(self.rect.x, self.rect.y, 28, self.rect.h)

    @property
    def next_rect(self) -> pygame.Rect:
        return pygame.Rect(self.rect.right - 28, self.rect.y, 28, self.rect.h)

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if self.clicked(event):
            if self.prev_rect.collidepoint(event.pos):
                self.on_prev()
            else:
                self.on_next()
            return True
        return False

    def state(self) -> tuple[object, ...]:
        return (self.hovered, self.value())

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, style.CARD_HOVER if self.hovered else style.CARD, self.rect, border_radius=8)
        pygame.draw.rect(surface, style.BORDER, self.rect, 1, border_radius=8)
        for r, glyph in ((self.prev_rect, "<"), (self.next_rect, ">")):
            style.blit_text(surface, glyph, 18, style.ACCENT, center=(r.centerx, r.centery + 1))
        style.blit_text(surface, self.value(), 15, style.TEXT, center=(self.rect.centerx, self.rect.centery + 1))


class Segmented(Widget):
    """A row of mutually exclusive options (e.g. Slow / Normal / Fast / Max)."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        labels: Sequence[str],
        value: Callable[[], int],
        on_pick: Callable[[int], None],
    ) -> None:
        super().__init__(rect)
        self.labels = list(labels)
        self.value = value
        self.on_pick = on_pick
        self.hover_index = -1

    def segment(self, i: int) -> pygame.Rect:
        n = len(self.labels)
        x0 = self.rect.x + self.rect.w * i // n
        x1 = self.rect.x + self.rect.w * (i + 1) // n
        return pygame.Rect(x0, self.rect.y, x1 - x0, self.rect.h)

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if event.type == pygame.MOUSEMOTION:
            self.hover_index = next((i for i in range(len(self.labels)) if self.segment(i).collidepoint(event.pos)), -1)
        if self.clicked(event):
            for i in range(len(self.labels)):
                if self.segment(i).collidepoint(event.pos):
                    self.on_pick(i)
                    return True
        return False

    def state(self) -> tuple[object, ...]:
        return (self.hover_index if self.hovered else -1, self.value())

    def draw(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, style.CARD, self.rect, border_radius=8)
        current = self.value()
        for i, label in enumerate(self.labels):
            seg = self.segment(i).inflate(-4, -4)
            if i == current:
                pygame.draw.rect(surface, style.ACCENT, seg, border_radius=6)
            elif self.hovered and i == self.hover_index:
                pygame.draw.rect(surface, style.CARD_HOVER, seg, border_radius=6)
            color = style.TEXT if i == current else style.MUTED
            style.blit_text(surface, label, 14, color, center=(seg.centerx, seg.centery + 1))
        pygame.draw.rect(surface, style.BORDER, self.rect, 1, border_radius=8)


class SolverCard(Widget):
    """A pickable racer: colour, name and a one-line description."""

    def __init__(
        self,
        rect: tuple[int, int, int, int],
        name: str,
        blurb: str,
        color: style.Color,
        selected: Callable[[], bool],
        on_toggle: Callable[[], None],
    ) -> None:
        super().__init__(rect)
        self.name = name
        self.blurb = blurb
        self.color = color
        self.selected = selected
        self.on_toggle = on_toggle

    def handle_event(self, event: pygame.event.Event) -> bool:
        super().handle_event(event)
        if self.clicked(event):
            self.on_toggle()
            return True
        return False

    def state(self) -> tuple[object, ...]:
        return (self.hovered, self.selected())

    def draw(self, surface: pygame.Surface) -> None:
        on = self.selected()
        rect = self.rect
        bg = style.CARD_HOVER if self.hovered else (style.CARD if on else style.PANEL)
        pygame.draw.rect(surface, bg, rect, border_radius=8)
        pygame.draw.rect(surface, self.color if on else style.BORDER, rect, 1, border_radius=8)
        box = pygame.Rect(rect.x + 9, rect.centery - 8, 16, 16)
        if on:
            pygame.draw.rect(surface, self.color, box, border_radius=4)
            # Check mark.
            pts = [(box.x + 3, box.centery), (box.x + 7, box.bottom - 4), (box.right - 3, box.y + 4)]
            pygame.draw.lines(surface, style.OUTLINE, False, pts, 2)
        else:
            pygame.draw.rect(surface, style.DIM, box, 2, border_radius=4)
        x = box.right + 9
        style.blit_text(surface, self.name, 15, style.TEXT if on else style.MUTED, topleft=(x, rect.y + 3))
        blurb = style.fit(self.blurb, 12, rect.right - x - 6)
        style.blit_text(surface, blurb, 12, style.MUTED if on else style.DIM, topleft=(x, rect.y + 21))
