"""Settings screen: one stepper row per setting (``<  value  >``)."""

from __future__ import annotations

from collections.abc import Callable

import pygame

from maze_rescue.algorithms import GENERATORS
from maze_rescue.app import App, Scene
from maze_rescue.config import BOMB_RANGE, COLS_RANGE, KIDS_RANGE, ROWS_RANGE, WINDOW_SIZE, Settings
from maze_rescue.scenes.menu import background
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button, Stepper, StepperList

ROW_H = 54
CARD_W = 760


def _clamp(value: int, bounds: tuple[int, int]) -> int:
    return max(bounds[0], min(bounds[1], value))


class OptionsScene(Scene):
    def __init__(self, app: App) -> None:
        super().__init__(app)
        cx = WINDOW_SIZE[0] // 2
        self.card = pygame.Rect(0, 0, CARD_W, 96 + 7 * ROW_H + 12)
        self.card.midtop = (cx, 92)

        def row(i: int) -> pygame.Rect:
            return pygame.Rect(self.card.left + 20, self.card.top + 96 + i * ROW_H, CARD_W - 40, ROW_H - 6)

        def within(get: Callable[[], int], bounds: tuple[int, int]) -> Callable[[int], bool]:
            """Can the value still move in direction ``d`` without leaving ``bounds``?"""
            return lambda d: bounds[0] < get() if d < 0 else get() < bounds[1]

        specs = [
            (
                "Maze rows",
                "Height of the maze in cells",
                lambda: str(self.s.rows),
                lambda d: self._set("rows", _clamp(self.s.rows + 5 * d, ROWS_RANGE)),
                within(lambda: self.s.rows, ROWS_RANGE),
            ),
            (
                "Maze columns",
                "Width of the maze in cells",
                lambda: str(self.s.cols),
                lambda d: self._set("cols", _clamp(self.s.cols + 5 * d, COLS_RANGE)),
                within(lambda: self.s.cols, COLS_RANGE),
            ),
            (
                "Kids to rescue",
                "Hidden around the maze",
                lambda: str(self.s.kids),
                lambda d: self._set("kids", _clamp(self.s.kids + d, KIDS_RANGE)),
                within(lambda: self.s.kids, KIDS_RANGE),
            ),
            (
                "Bomb timer",
                "Auto scales with maze size and kids",
                self._bomb_label,
                self._change_bomb,
                lambda d: self.s.bomb_time is not None if d < 0 else (self.s.bomb_time or 0) < BOMB_RANGE[1],
            ),
            ("Maze generator", "Algorithm that carves the maze", self._generator_label, self._cycle_generator, None),
            (
                "Loops",
                "Dead ends opened into loops",
                lambda: f"{round(self.s.braid * 100)}%",
                lambda d: self._set("braid", min(1.0, max(0.0, round(self.s.braid + 0.05 * d, 2)))),
                lambda d: self.s.braid > 0 if d < 0 else self.s.braid < 1,
            ),
            ("Music", "Menu and in-game music", lambda: "On" if self.s.music else "Off", self._toggle_music, None),
        ]
        self.steppers = StepperList(
            [
                Stepper(label, value, change, row(i), can_change=can, hint=hint)
                for i, (label, hint, value, change, can) in enumerate(specs)
            ]
        )
        from maze_rescue.scenes.menu import MenuScene

        self.back = Button(
            "Back", (cx, self.card.bottom + 44), lambda _: app.switch(MenuScene(app)), size=theme.FONT_H3, width=220
        )

    @property
    def s(self) -> Settings:
        return self.app.settings

    def _set(self, name: str, value: object) -> None:
        setattr(self.s, name, value)

    def _bomb_label(self) -> str:
        return f"Auto ({self.s.level_time()}s)" if self.s.bomb_time is None else f"{self.s.bomb_time}s"

    def _change_bomb(self, d: int) -> None:
        if self.s.bomb_time is None:
            self.s.bomb_time = BOMB_RANGE[0] if d > 0 else None
            return
        new = self.s.bomb_time + 10 * d
        self.s.bomb_time = None if new < BOMB_RANGE[0] else _clamp(new, BOMB_RANGE)

    def _generator_label(self) -> str:
        return GENERATORS[self.s.generator].name

    def _cycle_generator(self, d: int) -> None:
        keys = list(GENERATORS)
        self.s.generator = keys[(keys.index(self.s.generator) + d) % len(keys)]

    def _toggle_music(self, _d: int = 1) -> None:
        self.s.music = not self.s.music
        if self.s.music:
            self.app.play_music()
        else:
            self.app.stop_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key in (pygame.K_ESCAPE, pygame.K_BACKSPACE):
            self.back.click(1)
            return
        if not self.steppers.handle_event(event):
            self.back.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        cx = WINDOW_SIZE[0] // 2
        theme.draw_text(surface, "Options", theme.FONT_H1, theme.TEXT, shadow=True, center=(cx, 54))
        theme.draw_panel(surface, self.card)

        # Readable control hint inside the card.
        hy = self.card.top + 44
        x = self.card.left + 40
        for keys, label in ((("UP", "DOWN"), "choose a setting"), (("LEFT", "RIGHT"), "change it")):
            for key in keys:
                x = theme.draw_keycap(surface, key, size=theme.FONT_TINY, midleft=(x, hy)).right + theme.SPACE_XS
            x = theme.draw_text(surface, label, theme.FONT_SMALL, theme.MUTED, midleft=(x + 4, hy)).right + 28
        theme.draw_text(
            surface, "or click the arrows", theme.FONT_SMALL, theme.SUBTLE, midright=(self.card.right - 40, hy)
        )
        pygame.draw.line(
            surface,
            theme.PANEL_BORDER,
            (self.card.left + 24, self.card.top + 78),
            (self.card.right - 24, self.card.top + 78),
        )
        self.steppers.draw(surface)
        self.back.draw(surface)
