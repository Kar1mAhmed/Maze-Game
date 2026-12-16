"""Headless frame-time benchmark for every screen of the game.

Runs each scene without a window or sound (``SDL_VIDEODRIVER=dummy``,
``SDL_AUDIODRIVER=dummy``) and times ``update`` + ``draw`` per frame:

* **menu**, **options**, **pause**, **results**: the menu-style screens;
* **play-N**: an N x N maze while the hero zig-zags around and a solver power
  is re-triggered every ~1.3 s, so its exploration animation is always running.

It prints the average / p95 frame time and how much pixel memory the level keeps
alive. ``--profile`` adds a cProfile breakdown per scene. WebAssembly CPython in
the browser is roughly 3-5x slower than this, so aim for ~3 ms here.

    py scripts/benchmark.py                      # every scene, 600 frames each
    py scripts/benchmark.py --scenes play-20 play-60 --frames 2000
    py scripts/benchmark.py --scenes menu --profile 25
    py scripts/benchmark.py --repeat 5               # best of 5: steadier on a busy machine
"""

from __future__ import annotations

import argparse
import cProfile
import io
import os
import pstats
import statistics
import sys
import time
import warnings
from collections.abc import Callable
from pathlib import Path

# Always headless and silent: no window, no sound card.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
warnings.filterwarnings("ignore", message="no fast renderer available")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame  # noqa: E402

from maze_rescue.app import App, Scene  # noqa: E402
from maze_rescue.config import Settings  # noqa: E402

DT = 1 / 60
POWER_EVERY = 80  # frames between power triggers (the animation lasts ~78 frames)


class _Keys:
    """Fake ``pygame.key.get_pressed()`` result."""

    def __init__(self, pressed: set[int]) -> None:
        self.pressed = pressed

    def __getitem__(self, key: int) -> bool:
        return key in self.pressed


# The hero zig-zags so the camera keeps scrolling over different parts of the maze.
_PATTERN = [{pygame.K_RIGHT}, {pygame.K_DOWN}, {pygame.K_RIGHT, pygame.K_DOWN}, {pygame.K_LEFT}, {pygame.K_UP}]


def surface_bytes(obj: object, seen: set[int] | None = None, depth: int = 0) -> int:
    """Pixel memory of every pygame Surface reachable from ``obj`` (a few levels deep)."""
    seen = set() if seen is None else seen
    if id(obj) in seen or depth > 4:
        return 0
    seen.add(id(obj))
    if isinstance(obj, pygame.Surface):
        return obj.get_width() * obj.get_height() * obj.get_bytesize()
    if isinstance(obj, dict):
        return sum(surface_bytes(v, seen, depth + 1) for v in obj.values())
    if isinstance(obj, list | tuple | set):
        return sum(surface_bytes(v, seen, depth + 1) for v in obj)
    if hasattr(obj, "__dict__") and type(obj).__module__.startswith("maze_rescue"):
        return sum(surface_bytes(v, seen, depth + 1) for v in vars(obj).values())
    return 0


# ------------------------------------------------------------------- scenes
def _menu(app: App) -> tuple[Scene, Callable[[int], None]]:
    from maze_rescue.scenes.menu import MenuScene

    return MenuScene(app), lambda i: None


def _options(app: App) -> tuple[Scene, Callable[[int], None]]:
    from maze_rescue.scenes.options import OptionsScene

    scene = OptionsScene(app)

    def step(i: int) -> None:  # walk the focus up and down the rows like a player browsing
        if i % 30 == 0:
            key = pygame.K_DOWN if (i // 210) % 2 == 0 else pygame.K_UP
            scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))

    return scene, step


def _pause(app: App) -> tuple[Scene, Callable[[int], None]]:
    from maze_rescue.scenes.play import PlayScene

    app.settings = Settings(rows=20, cols=20, kids=4, music=False)
    scene = PlayScene(app, seed=42)
    scene.pause()
    return scene, lambda i: None


def _results(app: App) -> tuple[Scene, Callable[[int], None]]:
    from maze_rescue.scenes.results import ResultsScene

    scene = ResultsScene(app, won=True, seconds=41.5, rescued=10, total=10, size=(20, 20), time_limit=90)
    return scene, lambda i: None


def _play(size: int) -> Callable[[App], tuple[Scene, Callable[[int], None]]]:
    def make(app: App) -> tuple[Scene, Callable[[int], None]]:
        from maze_rescue.scenes.play import PlayScene

        app.settings = Settings(rows=size, cols=size, kids=10, music=False, bomb_time=10_000)
        scene = PlayScene(app, seed=42)
        keys = [k for k, solver in scene.keymap.items() if pygame.K_1 <= k <= pygame.K_9 and solver]

        def step(i: int) -> None:
            pressed = _Keys(_PATTERN[(i // 40) % len(_PATTERN)])
            pygame.key.get_pressed = lambda: pressed
            if i % POWER_EVERY == 0:  # a different power each time, so it always animates
                key = keys[(i // POWER_EVERY) % len(keys)]
                scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=key, mod=0, unicode=""))

        return scene, step

    return make


SCENES: dict[str, Callable[[App], tuple[Scene, Callable[[int], None]]]] = {
    "menu": _menu,
    "options": _options,
    "play-20": _play(20),
    "play-60": _play(60),
    "pause": _pause,
    "results": _results,
}


def bench(name: str, frames: int, profile: int = 0) -> dict[str, object]:
    app = App(Settings(music=False))
    t0 = time.perf_counter()
    scene, step = SCENES[name](app)
    build = time.perf_counter() - t0
    app.switch(scene)
    app._apply_switch()

    real_get_pressed = pygame.key.get_pressed
    profiler = cProfile.Profile() if profile else None
    times: list[float] = []
    try:
        for i in range(frames):
            step(i)
            if profiler:
                profiler.enable()
            t = time.perf_counter()
            scene.update(DT)
            scene.draw(app.screen)
            times.append(time.perf_counter() - t)
            if profiler:
                profiler.disable()
            app._apply_switch()
            if app.scene is not scene:  # round ended early (all kids rescued)
                break
    finally:
        pygame.key.get_pressed = real_get_pressed
    level = getattr(scene, "level", None)
    mem = surface_bytes(level) if level is not None else 0
    pygame.quit()
    times.sort()
    report = ""
    if profiler:
        out = io.StringIO()
        pstats.Stats(profiler, stream=out).sort_stats("tottime").print_stats(profile)
        report = out.getvalue()
    return {
        "scene": name,
        "frames": len(times),
        "build_ms": build * 1000,
        "avg_ms": statistics.fmean(times) * 1000,
        "median_ms": statistics.median(times) * 1000,
        "p95_ms": times[int(len(times) * 0.95) - 1] * 1000,
        "level_mb": mem / 2**20,
        "profile": report,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument("--scenes", nargs="+", default=list(SCENES), choices=list(SCENES))
    parser.add_argument("--profile", type=int, default=0, metavar="N", help="print the top N cProfile rows per scene")
    parser.add_argument("--repeat", type=int, default=1, help="run each scene N times and keep the fastest run")
    args = parser.parse_args()

    rows = []
    for _ in range(args.repeat):  # interleave scenes so background load hits them all alike
        for i, name in enumerate(args.scenes):
            r = bench(name, args.frames, args.profile)
            if len(rows) <= i:
                rows.append(r)
            elif r["avg_ms"] < rows[i]["avg_ms"]:
                rows[i] = r
    header = f"{'scene':>8} {'frames':>7} {'build ms':>9} {'avg ms':>8} {'median':>8} {'p95 ms':>8} {'max FPS':>8}"
    print(header + f" {'level MB':>9}")
    for r in rows:
        print(
            f"{r['scene']:>8} {r['frames']:>7} {r['build_ms']:>9.1f} {r['avg_ms']:>8.2f} {r['median_ms']:>8.2f} "
            f"{r['p95_ms']:>8.2f} {1000 / r['avg_ms']:>8.0f} {r['level_mb']:>9.1f}"
        )
    for r in rows:
        if r["profile"]:
            print(f"\n===== {r['scene']} =====\n{r['profile']}")


if __name__ == "__main__":
    main()
