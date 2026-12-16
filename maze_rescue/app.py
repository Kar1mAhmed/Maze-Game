"""Application shell: window, main loop and scene switching.

The loop is ``async`` and yields to the event loop every frame so the same
code runs on the desktop and in the browser (pygbag / WebAssembly).
"""

from __future__ import annotations

import asyncio
import contextlib

import pygame

from maze_rescue import assets
from maze_rescue.config import FPS, WINDOW_SIZE, Settings


class Scene:
    """Base class for a screen (menu, gameplay, results, ...)."""

    def __init__(self, app: App) -> None:
        self.app = app

    def on_enter(self) -> None: ...
    def on_exit(self) -> None: ...
    def handle_event(self, event: pygame.event.Event) -> None: ...
    def update(self, dt: float) -> None: ...
    def draw(self, surface: pygame.Surface) -> None: ...


class App:
    def __init__(self, settings: Settings | None = None) -> None:
        pygame.init()
        assets.clear_cache()
        with contextlib.suppress(pygame.error):  # no audio device: sounds become no-ops
            pygame.mixer.init()
        flags = pygame.SCALED | pygame.RESIZABLE
        self.screen = pygame.display.set_mode(WINDOW_SIZE, flags)
        pygame.display.set_caption("Maze Rescue")
        self.clock = pygame.time.Clock()
        self.settings = settings or Settings()
        self.scene: Scene | None = None
        self._next: Scene | None = None
        self.running = True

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
    def play_music(self, name: str = "StrangerThings.wav", volume: float = 0.2) -> None:
        if not (self.settings.music and pygame.mixer.get_init()):
            return
        try:
            pygame.mixer.music.load(assets.path("Sounds", name))
            pygame.mixer.music.set_volume(volume)
            pygame.mixer.music.play(-1)
        except pygame.error:
            pass

    def stop_music(self) -> None:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()

    # -- loop -----------------------------------------------------------------
    async def run(self, first_scene: Scene | None = None) -> None:
        from maze_rescue.scenes.menu import MenuScene

        self.switch(first_scene or MenuScene(self))
        self._apply_switch()
        self.play_music()
        while self.running:
            dt = min(self.clock.tick(FPS) / 1000.0, 0.05)
            for event in pygame.event.get():
                if event.type == pygame.QUIT:
                    self.quit()
                elif self.scene is not None:
                    self.scene.handle_event(event)
            if self.scene is not None:
                self.scene.update(dt)
                self.scene.draw(self.screen)
            pygame.display.flip()
            self._apply_switch()
            await asyncio.sleep(0)
        pygame.quit()
