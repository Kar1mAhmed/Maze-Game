"""End-of-round summary with a star rating and the session's best score."""

from __future__ import annotations

import pygame

from maze_rescue import assets
from maze_rescue.app import App, Scene
from maze_rescue.config import WINDOW_SIZE
from maze_rescue.ui import backdrop, theme
from maze_rescue.ui.widgets import Button, ButtonList, play_icon

STAR_DELAY = 0.25  # seconds between stars popping in
CARD = (600, 470)
CARD_TOP = 56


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
        self.rescued, self.total = rescued, total
        self.tiles = [
            ("TIME", f"{seconds:.1f}s", f"of {time_limit:.0f}s" if time_limit else ""),
            ("KIDS", f"{rescued}/{total}", "rescued"),
            ("MAZE", f"{size[0]} x {size[1]}", "cells"),
        ]
        self.card = pygame.Rect(0, 0, *CARD)
        self.card.midtop = (WINDOW_SIZE[0] // 2, CARD_TOP)
        self._card_surface: pygame.Surface | None = None
        cx = WINDOW_SIZE[0] // 2
        by = self.card.bottom + 56
        self.buttons = [
            Button(
                "Play again",
                (cx - 136, by),
                lambda _: app.switch(PlayScene(app)),
                size=theme.FONT_BODY + 4,
                width=256,
                hover=theme.PRIMARY,
                primary=True,
                icon=play_icon,
            ),
            Button("Menu", (cx + 136, by), lambda _: app.switch(MenuScene(app)), size=theme.FONT_BODY + 4, width=256),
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

    # ------------------------------------------------------------------ drawing
    def _render_card(self) -> pygame.Surface:
        """Everything on the card except the animated stars, rendered once."""
        w, h = CARD
        surf = pygame.Surface((w, h + 8), pygame.SRCALPHA)
        rect = pygame.Rect(0, 0, w, h)
        theme.draw_panel(surf, rect, alpha=235)
        accent = theme.SUCCESS if self.won else theme.DANGER
        band = pygame.Rect(0, 0, w, 6)
        pygame.draw.rect(surf, accent, band, border_top_left_radius=theme.RADIUS, border_top_right_radius=theme.RADIUS)
        cx = w // 2

        title = "You saved them!" if self.won else "Boom! Time's up"
        theme.draw_label(surf, "ROUND COMPLETE" if self.won else "ROUND OVER", accent, center=(cx, 34))
        theme.draw_text(surf, title, theme.FONT_H1 - 8, theme.TEXT, shadow=True, center=(cx, 78))
        if self.won:
            sub = "Every kid is safe" if self.total != 1 else "The kid is safe"
        else:
            sub = f"{self.rescued} of {self.total} kids made it out"
        theme.draw_text(surf, sub, theme.FONT_SMALL, theme.MUTED, center=(cx, 128))
        if self.won:  # the hero and the kids he saved, beside the title
            hero = assets.image("heroE.png", (48, 48))
            surf.blit(hero, hero.get_rect(center=(52, 78)))
            kid = assets.image("kid-1.png", (48, 48))
            surf.blit(kid, kid.get_rect(center=(w - 52, 78)))
        else:
            bomb = assets.image("time-bomb.png", (44, 44))
            surf.blit(bomb, bomb.get_rect(center=(52, 78)))
            surf.blit(bomb, bomb.get_rect(center=(w - 52, 78)))

        # Score block (stars are drawn live above it).
        theme.draw_label(surf, "SCORE", theme.SUBTLE, center=(cx, 236))
        score_rect = theme.draw_text(
            surf, f"{self.score:.0f}", theme.FONT_H1, theme.GOLD, shadow=True, center=(cx, 280)
        )
        if self.new_best:
            theme.draw_text(
                surf,
                "NEW BEST",
                theme.FONT_TINY,
                theme.BG,
                background=theme.GOLD,
                padding=5,
                midleft=(score_rect.right + 16, score_rect.centery),
            )

        # Three stat tiles.
        tile_w, gap = 168, 12
        x = cx - (3 * tile_w + 2 * gap) // 2
        for label, value, note in self.tiles:
            tile = pygame.Rect(x, 330, tile_w, 82)
            pygame.draw.rect(surf, theme.PANEL_LIGHT, tile, border_radius=theme.RADIUS_S + 2)
            theme.draw_label(surf, label, theme.SUBTLE, midtop=(tile.centerx, tile.top + 10))
            theme.draw_text(surf, value, theme.FONT_BODY + 2, theme.TEXT, center=(tile.centerx, tile.top + 44))
            if note:
                theme.draw_text(surf, note, theme.FONT_TINY, theme.MUTED, midtop=(tile.centerx, tile.top + 60))
            x += tile_w + gap
        theme.draw_text(surf, f"Session best  {self.best:.0f}", theme.FONT_SMALL, theme.MUTED, center=(cx, h - 28))
        return surf

    def draw(self, surface: pygame.Surface) -> None:
        backdrop.draw(surface)
        if self._card_surface is None:
            self._card_surface = self._render_card()
        card = self.card
        surface.blit(self._card_surface, card)
        cx = card.centerx
        for i in range(3):
            appear = theme.ease_out((self.t - 0.2 - i * STAR_DELAY) / 0.3)
            filled = i < self.stars and appear > 0
            radius = 26 * (0.6 + 0.4 * appear) if filled else 26
            if i == 1:
                radius *= 1.25
            y = card.top + 186 - (8 if i == 1 else 0)
            theme.draw_star(surface, (cx + (i - 1) * 76, y), radius, filled)
        self.menu.draw(surface)
        draw_hints(surface, (("ENTER", "play again"), ("ESC", "menu")))


def draw_hints(surface: pygame.Surface, hints: tuple[tuple[str, str], ...]) -> None:
    """A centred row of ``[KEY] action`` hints along the bottom edge (same spot as the menu footer)."""
    gap, size = theme.SPACE_XL, theme.FONT_SMALL - 2
    widths = [
        theme.text_size(k, theme.FONT_TINY)[0] + 12 + theme.SPACE_S + theme.text_size(t, size)[0] for k, t in hints
    ]
    x = (surface.get_width() - sum(widths) - gap * (len(hints) - 1)) // 2
    y = surface.get_height() - theme.SPACE_L
    for (k, text), w in zip(hints, widths, strict=True):
        cap = theme.draw_keycap(surface, k, midleft=(x, y))
        theme.draw_text(surface, text, size, theme.MUTED, midleft=(cap.right + theme.SPACE_S, y))
        x += w + gap
