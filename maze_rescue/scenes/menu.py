"""Title screen: logo, the main actions, a how-to-play strip and a footer.

Everything static (backdrop, logo, how-to-play card, footer) is rendered once
and cached, so a frame is a handful of blits plus the animated buttons: it has
to stay cheap in the browser build, which runs 3-5x slower than the desktop.
"""

from __future__ import annotations

import math

import pygame

from maze_rescue import __version__, assets
from maze_rescue.app import App, Scene
from maze_rescue.config import IS_WEB, WINDOW_SIZE
from maze_rescue.ui import backdrop, theme
from maze_rescue.ui.widgets import Button, ButtonList, play_icon

ENTER_TIME = 0.5
PITCH = "Rescue every kid before the bomb goes off"
REPO = "github.com/Kar1mAhmed/Maze-Game"

PRIMARY_W = 420
GAP = theme.SPACE_M
HOWTO_SIZE = (940, 96)
FOOTER_Y = WINDOW_SIZE[1] - theme.SPACE_L
CONTENT_TOP = 226
"""Just below the pitch line: the buttons are centred between here and the how-to card."""


def background() -> pygame.Surface:
    """The shared backdrop art (blurred, darkened low-poly) without the moving maze layer."""
    return backdrop.art()


@theme.cached_surface
def _logo(size: int) -> pygame.Surface:
    """``Maze Rescue`` with a coloured drop and a soft shadow, rendered once."""
    font = assets.font(size)
    text = font.render("Maze Rescue", True, theme.TEXT)
    drop = font.render("Maze Rescue", True, theme.mix(theme.ACCENT_2, theme.INK, 0.25))
    shade = font.render("Maze Rescue", True, theme.INK)
    shade.set_alpha(120)
    depth = max(3, size // 16)
    surf = pygame.Surface((text.get_width() + depth + 4, text.get_height() + depth + 6), pygame.SRCALPHA)
    surf.blit(shade, (4, depth + 6))
    surf.blit(drop, (0, depth))
    surf.blit(text, (0, 0))
    return surf


def draw_title(surface: pygame.Surface, center: tuple[int, int], size: int = theme.FONT_DISPLAY, t: float = 0.0):
    """The game logo: title flanked by the hero and a kid (pixel art at integer scale), gently bobbing."""
    logo = _logo(size)
    rect = logo.get_rect(center=center)
    surface.blit(logo, rect)
    sprite = max(24, round(size * 0.75) // 24 * 24)  # integer multiple of the 24 px art
    hero = assets.image("heroE.png", (sprite, sprite))
    kid = assets.image("kid-2.png", (sprite, sprite))
    bob_hero = round(3 * math.sin(t * 2.4))
    bob_kid = round(3 * math.sin(t * 2.4 + 1.6))
    surface.blit(hero, hero.get_rect(midright=(rect.left - theme.SPACE_L, rect.centery + bob_hero)))
    surface.blit(kid, kid.get_rect(midleft=(rect.right + theme.SPACE_L, rect.centery + bob_kid)))
    return rect


# ------------------------------------------------------------- static cards
def _arrow_keys(surface: pygame.Surface, center: tuple[int, int]) -> None:
    """A tiny inverted-T of arrow keycaps."""
    cx, cy = center
    k = 20
    for dx, dy, direction in ((0, -1, None), (-1, 0, -1), (0, 0, None), (1, 0, 1)):
        r = pygame.Rect(0, 0, k, k)
        r.center = (cx + dx * (k + 3), cy + dy * (k + 3) + k // 2)
        pygame.draw.rect(surface, theme.PANEL_LIGHT, r, border_radius=4)
        pygame.draw.rect(surface, theme.PANEL_BORDER, r, width=1, border_radius=4)
        if direction is not None:
            theme.draw_arrow(surface, r.center, direction, 8, theme.TEXT)
        else:  # up / down: a small triangle drawn by hand
            tip = -1 if dy < 0 else 1
            pts = [
                (r.centerx, r.centery + 4 * tip),
                (r.centerx - 4, r.centery - 3 * tip),
                (r.centerx + 4, r.centery - 3 * tip),
            ]
            pygame.draw.polygon(surface, theme.TEXT, pts)


def _kid_and_bomb(surface: pygame.Surface, center: tuple[int, int]) -> None:
    cx, cy = center
    kid = assets.image("kid-0.png", (40, 40))
    bomb = assets.image("time-bomb.png", (30, 30))
    surface.blit(kid, kid.get_rect(center=(cx - 12, cy)))
    surface.blit(bomb, bomb.get_rect(center=(cx + 18, cy + 8)))


def _number_keys(surface: pygame.Surface, center: tuple[int, int]) -> None:
    cx, cy = center
    for i, solver in enumerate(("bfs", "dfs", "astar")):
        r = theme.draw_keycap(surface, str(i + 1), size=theme.FONT_SMALL, center=(cx + (i - 1) * 30, cy - 5))
        pygame.draw.circle(surface, theme.solver_color(solver), (r.centerx, r.bottom + 8), 4)


HOWTO = (
    (_arrow_keys, "Move", "Arrow keys or WASD"),
    (_kid_and_bomb, "Rescue the kids", "Beat the bomb timer"),
    (_number_keys, "Reveal paths", "Keys 1-7 run a solver"),
)


@theme.cached_surface
def howto_card() -> pygame.Surface:
    w, h = HOWTO_SIZE
    surf = pygame.Surface((w, h + 8), pygame.SRCALPHA)
    theme.draw_panel(surf, pygame.Rect(0, 0, w, h), alpha=200)
    theme.draw_label(surf, "HOW TO PLAY", theme.SUBTLE, midtop=(w // 2, 10))
    col_w = (w - 2 * theme.SPACE_L) // len(HOWTO)
    cy = h // 2 + 10
    for i, (icon, title, body) in enumerate(HOWTO):
        x = theme.SPACE_L + i * col_w
        icon(surf, (x + 46, cy))
        theme.draw_text(surf, title, theme.FONT_BODY - 2, theme.TEXT, bottomleft=(x + 96, cy + 2))
        theme.draw_text(surf, body, theme.FONT_SMALL - 2, theme.MUTED, topleft=(x + 96, cy + 4))
        if i:
            pygame.draw.line(surf, theme.PANEL_BORDER, (x - 6, 34), (x - 6, h - 14))
    return surf


@theme.cached_surface
def footer(web: bool) -> pygame.Surface:
    """Version and repository on the left, keyboard hints on the right."""
    w = WINDOW_SIZE[0]
    surf = pygame.Surface((w, 34), pygame.SRCALPHA)
    cy = 17
    x = theme.SPACE_L
    r = theme.draw_text(surf, f"v{__version__}", theme.FONT_TINY, theme.TEXT, midleft=(x + 8, cy))
    pill = r.inflate(16, 8)
    pygame.draw.rect(surf, theme.ACCENT, pill, width=1, border_radius=pill.h // 2)
    gh = theme.draw_text(surf, REPO, theme.FONT_SMALL - 2, theme.MUTED, midleft=(pill.right + theme.SPACE_M, cy))
    pygame.draw.line(surf, theme.SUBTLE, (gh.left, gh.bottom), (gh.right, gh.bottom))
    hints = [(("UP", "DOWN"), "choose"), (("ENTER",), "select")]
    x = w - theme.SPACE_L
    for keys, label in reversed(hints):
        r = theme.draw_text(surf, label, theme.FONT_SMALL - 2, theme.MUTED, midright=(x, cy))
        x = r.left - theme.SPACE_S
        for key in reversed(keys):
            x = theme.draw_keycap(surf, key, midright=(x, cy)).left - theme.SPACE_XS
        x -= theme.SPACE_L
    return surf


class MenuScene(Scene):
    def __init__(self, app: App) -> None:
        super().__init__(app)
        from maze_rescue.scenes.lab import LabScene
        from maze_rescue.scenes.options import OptionsScene
        from maze_rescue.scenes.play import PlayScene

        self.t = 0.0
        self.web = IS_WEB
        w = WINDOW_SIZE[0]
        cx = w // 2
        half = (PRIMARY_W - GAP) // 2

        # Vertical rhythm: logo block on top, how-to card above the footer, and the
        # button group centred in the space between them (so the web build, which
        # has no Quit button, stays balanced).
        self.howto_rect = pygame.Rect(0, 0, *HOWTO_SIZE)
        self.howto_rect.midbottom = (cx, FOOTER_Y - 28)
        group_h = 70 + GAP + 54 + (0 if self.web else GAP + 40)
        top = CONTENT_TOP + (self.howto_rect.top - CONTENT_TOP - group_h) // 2

        play = Button(
            "Play",
            (cx, top + 35),
            lambda _: app.switch(PlayScene(app)),
            size=theme.FONT_H3 + 4,
            width=PRIMARY_W,
            hover=theme.PRIMARY,
            primary=True,
            icon=play_icon,
        )
        row_y = top + 70 + GAP + 27
        lab = Button(
            "Algorithm Lab",
            (cx - half // 2 - GAP // 2, row_y),
            lambda _: app.switch(LabScene(app)),
            size=theme.FONT_BODY,
            width=half,
            hover=theme.ACCENT_2,
        )
        options = Button(
            "Options",
            (cx + half // 2 + GAP // 2, row_y),
            lambda _: app.switch(OptionsScene(app)),
            size=theme.FONT_BODY,
            width=half,
            hover=theme.WARNING,
        )
        self.buttons = [play, lab, options]
        if not self.web:  # a browser tab can't be quit from inside the page
            quit_y = row_y + 27 + GAP + 20
            self.buttons.append(
                Button("Quit", (cx, quit_y), lambda _: app.quit(), size=theme.FONT_SMALL, width=140, hover=theme.DANGER)
            )
        self.menu = ButtonList(self.buttons, focus=0)
        self._centers = [b.center for b in self.buttons]

    def on_enter(self) -> None:
        self.app.play_music()

    def handle_event(self, event: pygame.event.Event) -> None:
        self.menu.handle_event(event)

    def update(self, dt: float) -> None:
        self.t += dt

    def draw(self, surface: pygame.Surface) -> None:
        backdrop.draw(surface, trace=True)
        w, _h = WINDOW_SIZE
        cx = w // 2
        enter = theme.ease_out(self.t / ENTER_TIME)
        slide = round(24 * (1 - enter))

        theme.draw_label(surface, "A PATHFINDING ADVENTURE", theme.ACCENT, size=theme.FONT_SMALL - 2, center=(cx, 62))
        draw_title(surface, (cx, 136 - slide // 2), t=self.t)
        theme.draw_text(
            surface, PITCH, theme.FONT_BODY, theme.mix(theme.MUTED, theme.TEXT, 0.55), center=(cx, 206 - slide // 2)
        )

        for b, (bx, by) in zip(self.buttons, self._centers, strict=True):
            b.center = (bx, by + slide)
        self.menu.draw(surface)

        surface.blit(howto_card(), self.howto_rect.move(0, slide * 2))
        surface.blit(footer(self.web), (0, FOOTER_Y - 17))
