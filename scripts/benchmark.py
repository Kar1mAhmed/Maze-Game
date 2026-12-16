"""Headless frame-time benchmark for the gameplay scene and the menu screens.

Runs ``PlayScene`` without a window (``SDL_VIDEODRIVER=dummy``) for a few maze
sizes while the hero walks around and a solver power is active, then prints the
average / p95 frame time and how much pixel memory the level keeps alive. It
then times the title, options, pause and results screens the same way.

    py scripts/benchmark.py            # 600 frames per size / screen
    py scripts/benchmark.py --frames 2000 --sizes 20 40 60
    py scripts/benchmark.py --no-screens
"""

from __future__ import annotations

import argparse
import os
import statistics
import sys
import time
import warnings
from pathlib import Path

# Always headless and silent: no window, no sound card.
os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"
warnings.filterwarnings("ignore", message="no fast renderer available")
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import pygame  # noqa: E402

from maze_rescue.app import App  # noqa: E402
from maze_rescue.config import Settings  # noqa: E402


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


def bench(size: int, frames: int) -> dict[str, float]:
    from maze_rescue.scenes.play import PlayScene

    app = App(Settings(rows=size, cols=size, kids=10, music=False, bomb_time=10_000))
    t0 = time.perf_counter()
    scene = PlayScene(app, seed=42)
    build = time.perf_counter() - t0
    app.switch(scene)
    app._apply_switch()
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=pygame.K_q, mod=0, unicode="q"))

    real_get_pressed = pygame.key.get_pressed
    times: list[float] = []
    try:
        for i in range(frames):
            keys = _Keys(_PATTERN[(i // 40) % len(_PATTERN)])
            pygame.key.get_pressed = lambda keys=keys: keys
            t = time.perf_counter()
            scene.update(1 / 60)
            scene.draw(app.screen)
            times.append(time.perf_counter() - t)
            app._apply_switch()
            if app.scene is not scene:  # round ended early (all kids rescued): restart the clock
                break
    finally:
        pygame.key.get_pressed = real_get_pressed
    mem = surface_bytes(scene.level)
    pygame.quit()
    times.sort()
    return {
        "size": size,
        "frames": len(times),
        "build_ms": build * 1000,
        "avg_ms": statistics.fmean(times) * 1000,
        "p95_ms": times[int(len(times) * 0.95) - 1] * 1000,
        "level_mb": mem / 2**20,
    }


def bench_screens(frames: int) -> list[tuple[str, float, float]]:
    """Average and p95 frame time (ms) of each non-gameplay screen, input idle."""
    from maze_rescue.scenes.menu import MenuScene
    from maze_rescue.scenes.options import OptionsScene
    from maze_rescue.scenes.play import PlayScene
    from maze_rescue.scenes.results import ResultsScene

    app = App(Settings(rows=20, cols=20, kids=4, music=False))

    def paused() -> PlayScene:
        scene = PlayScene(app, seed=42)
        scene.pause()
        return scene

    factories = {
        "menu": lambda: MenuScene(app),
        "options": lambda: OptionsScene(app),
        "pause": paused,
        "results": lambda: ResultsScene(app, won=True, seconds=30, rescued=4, total=4, size=(20, 20), time_limit=80),
    }
    rows = []
    for name, make in factories.items():
        scene = make()
        app.switch(scene)
        app._apply_switch()
        times = []
        for _ in range(frames):
            t = time.perf_counter()
            scene.update(1 / 60)
            scene.draw(app.screen)
            times.append(time.perf_counter() - t)
        times = sorted(times[10:])  # skip the first frames, which fill the render caches
        rows.append((name, statistics.fmean(times) * 1000, times[int(len(times) * 0.95) - 1] * 1000))
    pygame.quit()
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--frames", type=int, default=600)
    parser.add_argument("--sizes", type=int, nargs="+", default=[20, 60])
    parser.add_argument("--no-screens", action="store_true", help="only benchmark gameplay")
    args = parser.parse_args()

    print(f"{'maze':>7} {'frames':>7} {'build ms':>9} {'avg ms':>8} {'p95 ms':>8} {'max FPS':>8} {'level MB':>9}")
    for size in args.sizes:
        r = bench(size, args.frames)
        print(
            f"{size:>3}x{size:<3} {r['frames']:>7} {r['build_ms']:>9.1f} {r['avg_ms']:>8.2f} "
            f"{r['p95_ms']:>8.2f} {1000 / r['avg_ms']:>8.0f} {r['level_mb']:>9.1f}"
        )
    if not args.no_screens:
        print(f"\n{'screen':>7} {'avg ms':>8} {'p95 ms':>8} {'max FPS':>8}")
        for name, avg, p95 in bench_screens(args.frames):
            print(f"{name:>7} {avg:>8.2f} {p95:>8.2f} {1000 / avg:>8.0f}")


if __name__ == "__main__":
    main()
