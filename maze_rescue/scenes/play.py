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
PAUSE_CARD = (760, 420)
PAUSE_BUTTON_W = 280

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
        self.view = hud.view_rect(WINDOW_SIZE)
        self.slots = power_slots()
        self.names = {key: short_name(key) for key in self.slots.values()}
        self.keymap = power_keymap()
        self.minimap = Minimap(self.level)
        self.show_minimap = True
        self.paused = False
        self._frozen: pygame.Surface | None = None
        """The dimmed game frame + pause card, rendered once per pause."""

        from maze_rescue.scenes.menu import MenuScene

        self.pause_card = pygame.Rect(0, 0, *PAUSE_CARD)
        self.pause_card.center = (WINDOW_SIZE[0] // 2, WINDOW_SIZE[1] // 2)
        bx = self.pause_card.left + 40 + PAUSE_BUTTON_W // 2
        by = self.pause_card.top + 214
        kw = {"size": theme.FONT_BODY + 2, "width": PAUSE_BUTTON_W}
        self.pause_menu = ButtonList(
            [
                Button("Resume", (bx, by), lambda _: self.resume(), hover=theme.PRIMARY, primary=True, **kw),
                Button("Restart", (bx, by + 70), lambda _: self.restart(), hover=theme.ACCENT_2, **kw),
                Button("Main menu", (bx, by + 140), lambda _: app.switch(MenuScene(app)), hover=theme.DANGER, **kw),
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
        if self.paused:
            if self._frozen is None:  # the game is frozen: render it (and the card) once
                self._draw_game(surface)
                self._draw_pause_card(surface)
                self._frozen = surface.copy()
            surface.blit(self._frozen, (0, 0))
            self.pause_menu.draw(surface)
            return
        self._frozen = None
        self._draw_game(surface)

    def _draw_game(self, surface: pygame.Surface) -> None:
        if self.level.width < self.view.w or self.level.height < self.view.h:
            surface.fill(theme.BG, self.view)  # small maze: it is centred, clear around it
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
        hud.draw_bottom_bar(surface, self.slots, self.names, self.level.overlay_key, minimap=self.show_minimap)
        if self.show_minimap:
            margin = theme.SPACE_M
            self.minimap.draw(surface, (self.view.right - margin, self.view.top + margin), self.view)

    def _draw_pause_card(self, surface: pygame.Surface) -> None:
        theme.dim(surface, 185)
        card = self.pause_card
        theme.draw_panel(surface, card, alpha=245)
        left = card.left + 40
        theme.draw_label(surface, "GAME PAUSED", theme.ACCENT, topleft=(left, card.top + 34))
        theme.draw_text(surface, "Paused", theme.FONT_H1, theme.TEXT, shadow=True, topleft=(left - 3, card.top + 50))
        stats = f"{self.time_left:.1f}s left  ·  {self.level.rescued}/{self.level.total_kids} rescued"
        theme.draw_text(surface, stats, theme.FONT_SMALL, theme.MUTED, topleft=(left, card.top + 136))

        # Right column: the full controls reference (the in-game bar only shows the short version).
        split = left + PAUSE_BUTTON_W + 40
        pygame.draw.line(surface, theme.PANEL_BORDER, (split, card.top + 32), (split, card.bottom - 32))
        x = split + 40
        y = card.top + 32
        theme.draw_label(surface, "CONTROLS", theme.SUBTLE, topleft=(x, y))
        y += 34
        rows: list[tuple[str, str, theme.Color | None]] = [("Arrows / WASD", "Move", None)]
        rows += [(str(n), f"{self.names[k]} path", theme.solver_color(k)) for n, k in self.slots.items()]
        rows += [("M", "Toggle minimap", None), ("P / ESC", "Pause / resume", None)]
        key_col = x + 128  # keycaps right-aligned here, labels in one column after them
        for keys, label, color in rows:
            theme.draw_keycap(surface, keys, midright=(key_col, y + 11))
            text = theme.mix(color, theme.TEXT, 0.25) if color else theme.mix(theme.MUTED, theme.TEXT, 0.5)
            theme.draw_text(surface, label, theme.FONT_SMALL, text, midleft=(key_col + 14, y + 11))
            y += 28
