"""Main menu."""

from __future__ import annotations

from functools import cache

import pygame

from maze_rescue import __version__, assets
from maze_rescue.app import App, Scene
from maze_rescue.config import IS_WEB, WINDOW_SIZE
from maze_rescue.ui import theme
from maze_rescue.ui.widgets import Button, ButtonList

ENTER_TIME = 0.45


@cache
def background() -> pygame.Surface:
    """The low-poly art, toned down with a vertical gradient so text on top stays readable."""
    art = pygame.transform.smoothscale(assets.image("Background3.png"), WINDOW_SIZE).convert()
    w, h = WINDOW_SIZE
    shade = pygame.Surface((1, 256), pygame.SRCALPHA)
    for y in range(256):
        t = y / 255
        shade.set_at((0, y), (*theme.BG, round(70 + 110 * t * t)))
    art.blit(pygame.transform.smoothscale(shade, (w, h)), (0, 0))
    return art


def draw_title(surface: pygame.Surface, center: tuple[int, int], size: int = theme.FONT_DISPLAY) -> pygame.Rect:
    """The game logo: title flanked by the hero and a kid (pixel art at integer scale)."""
    rect = theme.draw_text(surface, "Maze Rescue", size, theme.TEXT, shadow=True, center=center)
    sprite = max(24, round(size * 0.75) // 24 * 24)  # integer multiple of the 24 px art
    hero = assets.image("heroE.png", (sprite, sprite))
    kid = assets.image("kid-2.png", (sprite, sprite))
    surface.blit(hero, hero.get_rect(midright=(rect.left - theme.SPACE_L, rect.centery + 4)))
    surface.blit(kid, kid.get_rect(midleft=(rect.right + theme.SPACE_L, rect.centery + 4)))
    return rect


class MenuScene(Scene):
    def __init__(self, app: App) -> None:
        super().__init__(app)
        from maze_rescue.scenes.lab import LabScene
        from maze_rescue.scenes.options import OptionsScene
        from maze_rescue.scenes.play import PlayScene

        cx = WINDOW_SIZE[0] // 2
        self.t = 0.0
        kw = {"size": theme.FONT_H3, "width": 340}
        self.buttons = [
            Button("Play", (cx, 330), lambda _: app.switch(PlayScene(app)), hover=theme.SUCCESS, **kw),
            Button("Algorithm Lab", (cx, 412), lambda _: app.switch(LabScene(app)), hover=theme.ACCENT, **kw),
            Button("Options", (cx, 494), lambda _: app.switch(OptionsScene(app)), hover=theme.ACCENT_2, **kw),
        ]
        if not IS_WEB:  # a browser tab can't be quit from inside the page
            self.buttons.append(Button("Quit", (cx, 576), lambda _: app.quit(), hover=theme.DANGER, **kw))
        self.menu = ButtonList(self.buttons, focus=0)
        self._centers = [b.center for b in self.buttons]

    def on_enter(self) -> None:
        self.app.play_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        surface.blit(background(), (0, 0))
        w, h = WINDOW_SIZE
        cx = w // 2
        enter = theme.ease_out(self.t / ENTER_TIME)
        slide = round(30 * (1 - enter))

        draw_title(surface, (cx, 128 - slide // 2))
        theme.draw_text(
            surface,
            "Rescue every kid before the bomb goes off",
            theme.FONT_BODY,
            theme.mix(theme.MUTED, theme.TEXT, 0.4),
            shadow=True,
            center=(cx, 200 - slide // 2),
        )

        card = pygame.Rect(0, 0, 420, 352 - (4 - len(self.buttons)) * 82)
        card.midtop = (cx, 277 + slide)
        theme.draw_panel(surface, card)
        for b, (bx, by) in zip(self.buttons, self._centers, strict=True):
            b.center = (bx, by + slide)
        self.menu.draw(surface)

        # Footer: version on the left, controls on the right.
        fy = h - theme.SPACE_L
        theme.draw_text(surface, f"v{__version__}", theme.FONT_SMALL, theme.MUTED, midleft=(theme.SPACE_L, fy))
        theme.draw_text(
            surface,
            "github.com/Kar1mAhmed/Maze-Game",
            theme.FONT_SMALL,
            theme.SUBTLE,
            midleft=(theme.SPACE_L + 70, fy),
        )
        x = w - theme.SPACE_L
        for label, keys in (("select", ("ENTER",)), ("move", ("UP", "DOWN"))):
            r = theme.draw_text(surface, label, theme.FONT_SMALL, theme.MUTED, midright=(x, fy))
            x = r.left - theme.SPACE_S
            for key in reversed(keys):
                x = theme.draw_keycap(surface, key, midright=(x, fy)).left - theme.SPACE_XS
            x -= theme.SPACE_M
