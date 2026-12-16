"""Settings screen. Left click increases a value, right click decreases it."""

from __future__ import annotations

import pygame

from maze_rescue.algorithms import GENERATORS
from maze_rescue.app import App, Scene
from maze_rescue.config import BOMB_RANGE, COLS_RANGE, KIDS_RANGE, ROWS_RANGE, WINDOW_SIZE
from maze_rescue.scenes.menu import background
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button


def _clamp(value: int, bounds: tuple[int, int]) -> int:
    return max(bounds[0], min(bounds[1], value))


class OptionsScene(Scene):
    def __init__(self, app: App) -> None:
        super().__init__(app)
        self.rows: list[tuple[str, callable, callable]] = [
            (
                "Maze rows",
                lambda: str(self.s.rows),
                lambda d: self._set("rows", _clamp(self.s.rows + 5 * d, ROWS_RANGE)),
            ),
            (
                "Maze columns",
                lambda: str(self.s.cols),
                lambda d: self._set("cols", _clamp(self.s.cols + 5 * d, COLS_RANGE)),
            ),
            (
                "Kids to rescue",
                lambda: str(self.s.kids),
                lambda d: self._set("kids", _clamp(self.s.kids + d, KIDS_RANGE)),
            ),
            ("Bomb timer", self._bomb_label, self._change_bomb),
            ("Maze generator", lambda: GENERATORS[self.s.generator].name, self._cycle_generator),
            (
                "Loops",
                lambda: f"{round(self.s.braid * 100)}%",
                lambda d: self._set("braid", min(1.0, max(0.0, round(self.s.braid + 0.05 * d, 2)))),
            ),
            ("Music", lambda: "On" if self.s.music else "Off", lambda d: self._toggle_music()),
        ]
        self.buttons = []
        for i, (_, _, change) in enumerate(self.rows):
            y = 150 + i * 62
            self.buttons.append(
                Button("", (WINDOW_SIZE[0] // 2, y), lambda btn, change=change: change(1 if btn == 1 else -1), size=34)
            )
        from maze_rescue.scenes.menu import MenuScene

        self.back = Button(
            "BACK", (WINDOW_SIZE[0] // 2, 640), lambda _: app.switch(MenuScene(app)), size=56, hover=theme.DANGER
        )

    @property
    def s(self):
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

    def _cycle_generator(self, d: int) -> None:
        keys = list(GENERATORS)
        self.s.generator = keys[(keys.index(self.s.generator) + d) % len(keys)]

    def _toggle_music(self) -> None:
        self.s.music = not self.s.music
        if self.s.music:
            self.app.play_music()
        else:
            self.app.stop_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.back.on_click(1)
            return
        for b in [*self.buttons, self.back]:
            b.handle_event(event)

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        cx = WINDOW_SIZE[0] // 2
        theme.draw_text(surface, "Options", 64, center=(cx, 60))
        theme.draw_text(
            surface, "Left click to increase  -  right click to decrease", 20, theme.MUTED, center=(cx, 108)
        )
        for (label, value, _), button in zip(self.rows, self.buttons, strict=True):
            button.text = f"{label}:  {value()}"
            button.draw(surface)
        self.back.draw(surface)
