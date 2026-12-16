"""Main menu."""

from __future__ import annotations

from functools import cache

import pygame

from maze_rescue import assets
from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button


@cache
def background() -> pygame.Surface:
    return pygame.transform.smoothscale(assets.image("Background3.png"), WINDOW_SIZE)


class MenuScene(Scene):
    def __init__(self, app: App) -> None:
        super().__init__(app)
        from maze_rescue.scenes.lab import LabScene
        from maze_rescue.scenes.options import OptionsScene
        from maze_rescue.scenes.play import PlayScene

        cx = WINDOW_SIZE[0] // 2
        self.buttons = [
            Button("PLAY", (cx, 280), lambda _: app.switch(PlayScene(app)), hover=theme.ACCENT),
            Button("ALGORITHM LAB", (cx, 380), lambda _: app.switch(LabScene(app)), hover=theme.SUCCESS),
            Button("OPTIONS", (cx, 480), lambda _: app.switch(OptionsScene(app)), hover=theme.ACCENT_2),
            Button("QUIT", (cx, 580), lambda _: app.quit(), hover=theme.DANGER),
        ]

    def on_enter(self) -> None:
        self.app.play_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_RETURN:
            self.buttons[0].on_click(1)
        for b in self.buttons:
            b.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        theme.draw_text(surface, "Maze Rescue", 96, center=(WINDOW_SIZE[0] // 2, 130))
        for b in self.buttons:
            b.draw(surface)
