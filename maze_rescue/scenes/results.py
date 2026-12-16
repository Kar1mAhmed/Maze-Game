"""End-of-round summary with a star rating and the session's best score."""

from __future__ import annotations

import pygame

from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.scenes.menu import background
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button, ButtonList

STAR_DELAY = 0.25  # seconds between stars popping in


BASE_AREA = 12 * 16  # the default maze size scores 1000 for a full rescue with no time bonus


def score(
    *, rescued: int, total: int, seconds: float, size: tuple[int, int], time_limit: float | None, won: bool
) -> float:
    """Share of kids rescued, scaled by maze size; a win adds a bonus for unused bomb time (up to 2x)."""
    if total <= 0:
        return 0.0
    rows, cols = size
    value = 1000 * (rescued / total) * ((rows * cols) / BASE_AREA) ** 0.5
    if won and time_limit:
        value *= 1 + max(0.0, 1 - seconds / time_limit)
    return value


def stars(won: bool, seconds: float, time_limit: float | None) -> int:
    """0 on a loss; on a win 3 stars if under half the bomb time was used, 2 if under 80%, else 1."""
    if not won:
        return 0
    if not time_limit:
        return 1
    used = seconds / time_limit
    return 3 if used <= 0.5 else 2 if used <= 0.8 else 1


class ResultsScene(Scene):
    def __init__(
        self,
        app: App,
        *,
        won: bool,
        seconds: float,
        rescued: int,
        total: int,
        size: tuple[int, int],
        time_limit: float | None = None,
    ) -> None:
        super().__init__(app)
        from maze_rescue.scenes.menu import MenuScene
        from maze_rescue.scenes.play import PlayScene

        self.won = won
        self.t = 0.0
        self.score = score(rescued=rescued, total=total, seconds=seconds, size=size, time_limit=time_limit, won=won)
        self.stars = stars(won, seconds, time_limit)
        previous = app.best_score
        # Only a win can set the session best, so a "Time's up" screen never shows a new record.
        self.new_best = won and self.score > previous
        self.best = max(previous, self.score) if won else previous
        app.best_score = self.best
        self.stats = [
            ("Time", f"{seconds:.1f}s" + (f" / {time_limit:.0f}s" if time_limit else "")),
            ("Kids rescued", f"{rescued} / {total}"),
            ("Maze", f"{size[0]} x {size[1]}"),
            ("Score", f"{self.score:.0f}"),
            ("Session best", f"{self.best:.0f}"),
        ]
        self.lines = [f"{k}: {v}" for k, v in self.stats]
        cx = WINDOW_SIZE[0] // 2
        self.buttons = [
            Button(
                "Play again",
                (cx - 130, 590),
                lambda _: app.switch(PlayScene(app)),
                size=theme.FONT_H3 - 4,
                width=240,
                hover=theme.SUCCESS,
            ),
            Button("Menu", (cx + 130, 590), lambda _: app.switch(MenuScene(app)), size=theme.FONT_H3 - 4, width=240),
        ]
        self.menu = ButtonList(self.buttons, focus=0)

    def on_enter(self) -> None:
        self.app.play_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        if event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE:
            self.buttons[1].click(1)
            return
        self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        cx = WINDOW_SIZE[0] // 2
        card = pygame.Rect(0, 0, 560, 450)
        card.midtop = (cx, 70)
        theme.draw_panel(surface, card)

        title, color = ("You saved them!", theme.SUCCESS) if self.won else ("Boom! Time's up", theme.DANGER)
        theme.draw_text(surface, title, theme.FONT_H1 - 8, color, shadow=True, center=(cx, card.top + 60))

        for i in range(3):
            appear = theme.ease_out((self.t - 0.2 - i * STAR_DELAY) / 0.3)
            filled = i < self.stars and appear > 0
            radius = 30 * (0.6 + 0.4 * appear) if filled else 30
            if i == 1:
                radius *= 1.2
            y = card.top + 148 - (10 if i == 1 else 0)
            theme.draw_star(surface, (cx + (i - 1) * 84, y), radius, filled)

        y = card.top + 222
        for label, value in self.stats:
            highlight = label == "Score"
            theme.draw_text(surface, label, theme.FONT_BODY, theme.MUTED, midleft=(card.left + 70, y))
            theme.draw_text(
                surface,
                value,
                theme.FONT_BODY + (4 if highlight else 0),
                theme.GOLD if highlight else theme.TEXT,
                midright=(card.right - 70, y),
            )
            y += 46
            if label == "Score":
                pygame.draw.line(surface, theme.PANEL_BORDER, (card.left + 60, y - 23), (card.right - 60, y - 23))
        if self.new_best:
            theme.draw_text(
                surface,
                "NEW BEST",
                theme.FONT_TINY,
                theme.BG,
                background=theme.GOLD,
                padding=5,
                midleft=(card.left + 70 + theme.text_size("Session best", theme.FONT_BODY)[0] + 18, y - 46),
            )
        self.menu.draw(surface)
