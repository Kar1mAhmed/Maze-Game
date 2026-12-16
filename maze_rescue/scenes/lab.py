"""Algorithm Lab: step-by-step visualisation of generators and solvers.

Placeholder; the full Lab lands in its own PR.
"""

from __future__ import annotations

import pygame

from maze_rescue.app import Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.scenes.menu import background
from maze_rescue.ui import theme


class LabScene(Scene):
    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type in (pygame.KEYDOWN, pygame.MOUSEBUTTONDOWN):
            from maze_rescue.scenes.menu import MenuScene

            self.app.switch(MenuScene(self.app))

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        cx, cy = WINDOW_SIZE[0] // 2, WINDOW_SIZE[1] // 2
        theme.draw_text(surface, "Algorithm Lab", 72, center=(cx, cy - 40))
        theme.draw_text(surface, "Coming soon - press any key", 28, theme.MUTED, center=(cx, cy + 40))
