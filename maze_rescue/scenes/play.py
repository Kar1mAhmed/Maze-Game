"""Gameplay scene: rescue every kid before the bomb timer runs out."""

from __future__ import annotations

import pygame

from maze_rescue import assets
from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.game.level import Level
from maze_rescue.ui import theme

HUD_HEIGHT = 56
WARNING_SECONDS = 7

# Keys that trigger a solver "super power".
POWER_KEYS = {pygame.K_q: "bfs", pygame.K_e: "dfs"}


class PlayScene(Scene):
    def __init__(self, app: App, seed: int | None = None) -> None:
        super().__init__(app)
        self.level = Level(app.settings, seed)
        self.time_limit = app.settings.level_time()
        self.elapsed = 0.0
        self.warning = assets.sound("Last_beb.wav", 0.15)
        self.warned = False
        self.view = pygame.Rect(0, HUD_HEIGHT, WINDOW_SIZE[0], WINDOW_SIZE[1] - HUD_HEIGHT)

    @property
    def time_left(self) -> float:
        return max(0.0, self.time_limit - self.elapsed)

    def on_enter(self) -> None:
        self.app.play_music("background.wav", 0.05)

    def on_exit(self) -> None:
        self.warning.stop()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type != pygame.KEYDOWN:
            return
        if event.key == pygame.K_ESCAPE:
            from maze_rescue.scenes.menu import MenuScene

            self.app.switch(MenuScene(self.app))
        elif event.key in POWER_KEYS:
            self.level.toggle_path(POWER_KEYS[event.key])

    def update(self, dt: float) -> None:
        self.elapsed += dt
        self.level.update(dt, pygame.key.get_pressed())
        if self.time_left <= WARNING_SECONDS and not self.warned:
            self.warning.play()
            self.warned = True
        if self.level.done or self.time_left <= 0:
            from maze_rescue.scenes.results import ResultsScene

            self.app.switch(
                ResultsScene(
                    self.app,
                    won=self.level.done,
                    seconds=self.elapsed,
                    rescued=self.level.rescued,
                    total=self.level.total_kids,
                    size=(self.level.maze.rows, self.level.maze.cols),
                )
            )

    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(theme.BG)
        self.level.draw(surface, self.view)
        self._draw_hud(surface)

    def _draw_hud(self, surface: pygame.Surface) -> None:
        pygame.draw.rect(surface, theme.PANEL, (0, 0, WINDOW_SIZE[0], HUD_HEIGHT))
        left = self.time_left
        color = theme.DANGER if left <= WARNING_SECONDS else theme.TEXT
        theme.draw_text(surface, f"{left:5.1f}s", 32, color, center=(WINDOW_SIZE[0] // 2, HUD_HEIGHT // 2))
        theme.draw_text(
            surface, f"Rescued {self.level.rescued}/{self.level.total_kids}", 24, midleft=(20, HUD_HEIGHT // 2)
        )
        hint = "Q: BFS path   E: DFS path   ESC: menu"
        theme.draw_text(surface, hint, 18, theme.MUTED, midright=(WINDOW_SIZE[0] - 20, HUD_HEIGHT // 2))
