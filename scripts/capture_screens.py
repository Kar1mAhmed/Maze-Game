"""Render the game's README screenshots headlessly (menu, gameplay, pause, results).

Usage::

    py scripts/capture_screens.py                  # writes into docs/screenshots/
    py scripts/capture_screens.py --out some/dir   # e.g. to compare before/after

Runs with SDL's dummy video and audio drivers (no window, no sound) and a fake
clock, so every capture is deterministic.
"""

from __future__ import annotations

import argparse
import os
import sys
import warnings
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
warnings.filterwarnings("ignore", message="no fast renderer available")

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from maze_rescue.app import App  # noqa: E402
from maze_rescue.config import Settings  # noqa: E402

FRAME = 1 / 60


class FakeClock:
    """Stands in for ``pygame.time.get_ticks`` so animations advance exactly one frame per step."""

    def __init__(self) -> None:
        self.ms = 20_000

    def __call__(self) -> int:
        return self.ms


class Keys:
    def __init__(self, *pressed: int) -> None:
        self.pressed = set(pressed)

    def __getitem__(self, key: int) -> bool:
        return key in self.pressed


def key(k: int) -> pygame.event.Event:
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")


class Capture:
    def __init__(self, out: Path) -> None:
        self.out = out
        self.clock = FakeClock()
        pygame.time.get_ticks = self.clock
        self.keys = Keys()
        pygame.key.get_pressed = lambda: self.keys

    def app(self, **settings: object) -> App:
        return App(Settings(music=False, **settings))

    def run(self, app: App, scene, seconds: float) -> None:
        for _ in range(round(seconds / FRAME)):
            self.clock.ms += round(FRAME * 1000)
            scene.update(FRAME)
            scene.draw(app.screen)

    def enter(self, app: App, scene):
        app.switch(scene)
        app._apply_switch()
        return scene

    def save(self, app: App, name: str) -> None:
        path = self.out / name
        pygame.image.save(app.screen, str(path))
        print(f"wrote {path.relative_to(ROOT) if path.is_relative_to(ROOT) else path}")

    # ------------------------------------------------------------------ screens
    def menu(self) -> None:
        from maze_rescue.scenes.menu import MenuScene

        app = self.app()
        scene = self.enter(app, MenuScene(app))
        self.clock.ms = 23_500  # mid-way through a backdrop trace loop
        self.run(app, scene, 1.0)
        self.save(app, "menu.png")

    def play(self) -> None:
        from maze_rescue.scenes.play import PlayScene

        app = self.app(rows=20, cols=20, kids=4, generator="backtracker")
        scene = self.enter(app, PlayScene(app, seed=11))
        self.keys = Keys(pygame.K_RIGHT)
        self.run(app, scene, 0.6)
        self.keys = Keys()
        self.run(app, scene, 0.4)
        self.save(app, "gameplay.png")

        scene.handle_event(key(pygame.K_1))  # BFS
        self.run(app, scene, 0.9)
        self.save(app, "gameplay-power.png")

        scene.handle_event(key(pygame.K_3))  # A*
        self.run(app, scene, 0.9)
        self.save(app, "gameplay-power-astar.png")

        scene.handle_event(key(pygame.K_p))
        self.run(app, scene, 0.5)
        self.save(app, "pause.png")

    def results(self) -> None:
        from maze_rescue.scenes.results import ResultsScene

        app = self.app()
        scene = self.enter(
            app, ResultsScene(app, won=True, seconds=38.4, rescued=3, total=3, size=(12, 16), time_limit=67)
        )
        self.run(app, scene, 1.6)
        self.save(app, "results.png")
        scene = self.enter(
            app, ResultsScene(app, won=False, seconds=67, rescued=1, total=3, size=(12, 16), time_limit=67)
        )
        self.run(app, scene, 1.6)
        self.save(app, "results-loss.png")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--only", nargs="*", choices=["menu", "play", "results"])
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    cap = Capture(args.out.resolve())
    for name in args.only or ["menu", "play", "results"]:
        getattr(cap, name)()
    pygame.quit()


if __name__ == "__main__":
    main()
