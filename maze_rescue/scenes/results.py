"""End-of-round summary."""

from __future__ import annotations

import pygame

from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.scenes.menu import background
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button


def score(rescued: int, seconds: float, size: tuple[int, int]) -> float:
    rows, cols = size
    return rescued * rows * cols / max(seconds, 1.0) + rows + cols


class ResultsScene(Scene):
    def __init__(self, app: App, *, won: bool, seconds: float, rescued: int, total: int, size: tuple[int, int]) -> None:
        super().__init__(app)
        from maze_rescue.scenes.menu import MenuScene
        from maze_rescue.scenes.play import PlayScene

        self.won = won
        self.lines = [
            f"Time: {seconds:.1f}s",
            f"Kids rescued: {rescued} / {total}",
            f"Maze: {size[0]} x {size[1]}",
            f"Score: {score(rescued, seconds, size):.0f}",
        ]
        cx = WINDOW_SIZE[0] // 2
        self.buttons = [
            Button("PLAY AGAIN", (cx - 200, 600), lambda _: app.switch(PlayScene(app)), size=44, hover=theme.SUCCESS),
            Button("MENU", (cx + 200, 600), lambda _: app.switch(MenuScene(app)), size=44, hover=theme.DANGER),
        ]

    def on_enter(self) -> None:
        self.app.play_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_RETURN):
            self.buttons[1 if event.key == pygame.K_ESCAPE else 0].on_click(1)
            return
        for b in self.buttons:
            b.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        cx = WINDOW_SIZE[0] // 2
        title, color = ("You saved them!", theme.SUCCESS) if self.won else ("Boom! Time's up", theme.DANGER)
        theme.draw_text(surface, title, 84, color, center=(cx, 150))
        for i, line in enumerate(self.lines):
            theme.draw_text(surface, line, 40, center=(cx, 280 + i * 60))
        for b in self.buttons:
            b.draw(surface)
