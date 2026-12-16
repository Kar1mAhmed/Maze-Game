"""Application shell: window, main loop and scene switching.

The loop is ``async`` and yields to the event loop every frame so the same
code runs on the desktop and in the browser (pygbag / WebAssembly).
"""

from __future__ import annotations

import asyncio
import contextlib

import pygame

from maze_rescue import assets, audio
from maze_rescue.config import FPS, IS_WEB, WINDOW_SIZE, Settings
from maze_rescue.ui import theme


class Scene:
    """Base class for a screen (menu, gameplay, results, ...)."""

    def __init__(self, app: App) -> None:
        self.app = app

    def on_enter(self) -> None: ...
    def on_exit(self) -> None: ...
    def handle_event(self, event: pygame.event.Event) -> None: ...
    def update(self, dt: float) -> None: ...
    def draw(self, surface: pygame.Surface) -> None: ...


def _refit_web_canvas() -> None:
    """Ask pygbag's page to re-fit the canvas now that the game window has its real size.

    pygbag sizes the canvas before ``set_mode`` runs and only re-fits on a browser
    resize, so without this the 16:9 game is stretched into a square until the
    visitor resizes the window.
    """
    try:
        import platform  # pygbag replaces this module with a bridge to the browser

        platform.window.eval("setTimeout(() => window.dispatchEvent(new Event('resize')), 100)")
    except Exception:  # never let a cosmetic fix stop the game from starting
        pass


class App:
    def __init__(self, settings: Settings | None = None) -> None:
        if IS_WEB:
            # Not pygame.init(): that would also open SDL's mixer, which decodes and mixes on the
            # main thread every frame. The browser plays our audio instead (see audio.py).
            pygame.display.init()
            pygame.font.init()
        else:
            pygame.init()
        assets.clear_cache()
        theme.clear_cache()
        audio.init()
        with contextlib.suppress(pygame.error, FileNotFoundError):
            pygame.display.set_icon(pygame.image.load(assets.path("Images", "hero.png")))
        # In the browser pygbag scales the canvas (and mouse coordinates) itself; SCALED breaks mouse input there.
        flags = 0 if IS_WEB else pygame.SCALED | pygame.RESIZABLE
        self.screen = pygame.display.set_mode(WINDOW_SIZE, flags)
        pygame.display.set_caption("Maze Rescue")
        if IS_WEB:
            _refit_web_canvas()
        self.clock = pygame.time.Clock()
        self.settings = settings or Settings()
        self.scene: Scene | None = None
        self._next: Scene | None = None
        self.running = True
        self.show_fps = False
        self.best_score = 0.0
        """Best score of this session (shown on the results screen)."""

    # -- scenes ---------------------------------------------------------------
    def switch(self, scene: Scene) -> None:
        """Change scene at the end of the current frame."""
        self._next = scene

    def _apply_switch(self) -> None:
        if self._next is None:
            return
        if self.scene is not None:
            self.scene.on_exit()
        self.scene, self._next = self._next, None
        self.scene.on_enter()

    def quit(self) -> None:
        self.running = False

    # -- music ----------------------------------------------------------------
    def play_music(self, name: str = audio.MENU_THEME, volume: float | None = None) -> None:
        """Loop a music track, unless music is off in the options. ``volume=None``: the track's usual level."""
        if self.settings.music:
            audio.play_music(name, volume)

    def stop_music(self) -> None:
        audio.stop_music()

    def draw_fps(self, surface: pygame.Surface) -> None:
        theme.draw_text(
            surface,
            f"{self.clock.get_fps():.0f} FPS",
            theme.FONT_TINY,
            theme.SUCCESS,
            background=theme.PANEL,
            padding=4,
            bottomleft=(12, surface.get_height() - 10),
        )

    # -- loop -----------------------------------------------------------------
    async def run(self, first_scene: Scene | None = None) -> None:
        from maze_rescue.scenes.menu import MenuScene

        self.switch(first_scene or MenuScene(self))
        self._apply_switch()
        self.play_music()
        # In the browser, ``await asyncio.sleep(0)`` hands control back once per animation frame, so
        # the page already paces the loop; asking SDL to cap the rate as well would only make it wait
        # (or busy-wait) on the main thread that also runs the page. The clock still measures dt.
        cap = 0 if IS_WEB else FPS
        while self.running:
            dt = min(self.clock.tick(cap) / 1000.0, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit()
                elif event.type == pygame.KEYDOWN and event.key == pygame.K_F3:
                    self.show_fps = not self.show_fps
                elif self.scene is not None:
                    self.scene.handle_event(event)
            if self.scene is not None:
                self.scene.update(dt)
                self.scene.draw(self.screen)
            if self.show_fps:
                self.draw_fps(self.screen)
            pygame.display.flip()
            self._apply_switch()
            await asyncio.sleep(0)
        pygame.quit()
