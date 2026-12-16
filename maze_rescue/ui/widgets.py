"""Simple immediate-feedback widgets."""

from __future__ import annotations

from collections.abc import Callable

import pygame

from maze_rescue import assets
from maze_rescue.ui import theme


class Button:
    """A text button with hover colour and a click callback.

    ``on_click`` receives the mouse button number (1 = left, 3 = right).
    """

    def __init__(
        self,
        text: str,
        center: tuple[int, int],
        on_click: Callable[[int], None],
        *,
        size: int = 48,
        color: tuple[int, int, int] = theme.TEXT,
        hover: tuple[int, int, int] = theme.ACCENT,
        image: pygame.Surface | None = None,
    ) -> None:
        self.text = text
        self.center = center
        self.on_click = on_click
        self.size = size
        self.color = color
        self.hover = hover
        self.image = image
        self.hovered = False

    @property
    def rect(self) -> pygame.Rect:
        if self.image is not None:
            return self.image.get_rect(center=self.center)
        return assets.font(self.size).render(self.text, True, self.color).get_rect(center=self.center)

    def handle_event(self, event: pygame.event.Event) -> bool:
        if event.type == pygame.MOUSEMOTION:
            self.hovered = self.rect.collidepoint(event.pos)
        elif event.type == pygame.MOUSEBUTTONDOWN and event.button in (1, 3) and self.rect.collidepoint(event.pos):
            self.on_click(event.button)
            return True
        return False

    def draw(self, surface: pygame.Surface) -> None:
        if self.image is not None:
            surface.blit(self.image, self.image.get_rect(center=self.center))
        theme.draw_text(surface, self.text, self.size, self.hover if self.hovered else self.color, center=self.center)
