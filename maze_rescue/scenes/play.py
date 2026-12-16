"""Gameplay scene: rescue every kid before the bomb timer runs out."""

from __future__ import annotations

import random

import pygame

from maze_rescue import assets
from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.game.level import Level
from maze_rescue.game.minimap import Minimap
from maze_rescue.game.power import power_slots, short_name
from maze_rescue.ui import hud, theme
from maze_rescue.ui.widgets import Button, ButtonList

HUD_HEIGHT = hud.HUD_HEIGHT
WARNING_SECONDS = 7

# Letter aliases kept from the original game.
ALIAS_KEYS = {pygame.K_q: "bfs", pygame.K_e: "dfs"}


def power_keymap() -> dict[int, str]:
    """pygame key code -> solver key: number row, keypad, and the Q/E aliases."""
    keymap = dict(ALIAS_KEYS)
    for number, key in power_slots().items():
        keymap[pygame.K_0 + number] = key
        keymap[pygame.K_KP1 + number - 1] = key
    return keymap


class PlayScene(Scene):
    def __init__(self, app: App, seed: int | None = None) -> None:
        super().__init__(app)
        self.seed = seed if seed is not None else random.randrange(2**32)
        self.level = Level(app.settings, self.seed)
        self.time_limit = app.settings.level_time()
        self.elapsed = 0.0
        self.clock = 0.0
        self.warning = assets.sound("Last_beb.ogg", 0.15)
        self.warned = False
        self.view = pygame.Rect(0, HUD_HEIGHT, WINDOW_SIZE[0], WINDOW_SIZE[1] - HUD_HEIGHT)
        self.slots = power_slots()
        self.keymap = power_keymap()
        self.minimap = Minimap(self.level)
        self.show_minimap = True
        self.paused = False

        cx, cy = WINDOW_SIZE[0] // 2, WINDOW_SIZE[1] // 2
        from maze_rescue.scenes.menu import MenuScene

        self.pause_menu = ButtonList(
            [
                Button("Resume", (cx, cy - 10), lambda _: self.resume(), size=30, width=300, hover=theme.SUCCESS),
                Button("Restart", (cx, cy + 66), lambda _: self.restart(), size=30, width=300, hover=theme.ACCENT),
                Button(
                    "Main menu",
                    (cx, cy + 142),
                    lambda _: app.switch(MenuScene(app)),
                    size=30,
                    width=300,
                    hover=theme.DANGER,
                ),
            ],
            focus=0,
        )

    @property
    def time_left(self) -> float:
        return max(0.0, self.time_limit - self.elapsed)

    def on_enter(self) -> None:
        self.app.play_music("background.ogg", 0.05)

    def on_exit(self) -> None:
        self.warning.stop()
        if pygame.mixer.get_init():
            pygame.mixer.unpause()  # don't leave channels paused (and held) after leaving from the pause menu
            pygame.mixer.music.unpause()

    # ------------------------------------------------------------------ control
    def pause(self) -> None:
        self.paused = True
        self.pause_menu.set_focus(0)
        if pygame.mixer.get_init():
            pygame.mixer.pause()
            pygame.mixer.music.pause()

    def resume(self) -> None:
        self.paused = False
        if pygame.mixer.get_init():
            pygame.mixer.unpause()
            pygame.mixer.music.unpause()

    def restart(self) -> None:
        self.resume()
        self.app.switch(PlayScene(self.app, self.seed))

    def use_power(self, solver_key: str) -> None:
        self.level.toggle_path(solver_key)

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.WINDOWFOCUSLOST and not self.paused:
            self.pause()
            return
        if self.paused:
            if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_p):
                self.resume()
            else:
                self.pause_menu.handle_event(event)
            return
        if event.type != pygame.KEYDOWN:
            return
        if event.key in (pygame.K_ESCAPE, pygame.K_p):
            self.pause()
        elif event.key == pygame.K_m:
            self.show_minimap = not self.show_minimap
        elif event.key in self.keymap:
            self.use_power(self.keymap[event.key])

    def update(self, dt: float) -> None:
        if self.paused:
            return
        self.clock += dt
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
                    time_limit=self.time_limit,
                )
            )

    # ------------------------------------------------------------------ drawing
    def draw(self, surface: pygame.Surface) -> None:
        surface.fill(theme.BG)
        self.level.draw(surface, self.view)
        power = self.level.overlay
        hud.draw_top_bar(
            surface,
            rescued=self.level.rescued,
            total=self.level.total_kids,
            time_left=self.time_left,
            time_limit=self.time_limit,
            warning_seconds=WARNING_SECONDS,
            power=(power.name, power.stats(with_name=False), power.color) if power is not None else None,
            clock=self.clock,
        )
        margin = theme.SPACE_M
        if self.show_minimap:
            self.minimap.draw(surface, (WINDOW_SIZE[0] - margin, HUD_HEIGHT + margin), self.view)
        names = {key: short_name(key) for key in self.slots.values()}
        hud.draw_legend(
            surface, self.slots, names, self.level.overlay_key, (WINDOW_SIZE[0] - margin, WINDOW_SIZE[1] - margin)
        )
        if self.paused:
            self._draw_pause(surface)

    def _draw_pause(self, surface: pygame.Surface) -> None:
        theme.dim(surface, 170)
        cx, cy = WINDOW_SIZE[0] // 2, WINDOW_SIZE[1] // 2
        card = pygame.Rect(0, 0, 400, 380)
        card.center = (cx, cy + 10)
        theme.draw_panel(surface, card, alpha=240)
        theme.draw_text(surface, "Paused", theme.FONT_H1, theme.TEXT, shadow=True, center=(cx, card.top + 58))
        theme.draw_text(
            surface,
            f"{self.time_left:.1f}s left  ·  {self.level.rescued}/{self.level.total_kids} rescued",
            theme.FONT_SMALL,
            theme.MUTED,
            center=(cx, card.top + 104),
        )
        self.pause_menu.draw(surface)
        hint_y = card.bottom + theme.SPACE_L
        r = theme.draw_keycap(surface, "P", midright=(cx - 64, hint_y))
        r = theme.draw_keycap(surface, "ESC", midleft=(r.right + 6, hint_y))
        theme.draw_text(surface, "to resume", theme.FONT_SMALL, theme.MUTED, midleft=(r.right + 8, hint_y))
