"""Render Algorithm Lab screenshots and an animated GIF headlessly.

Usage::

    py scripts/capture_lab.py                 # PNGs + GIF into docs/screenshots/
    py scripts/capture_lab.py --no-gif --seed 3

Runs with SDL's dummy video and audio drivers (no window, no sound) and drives
the Lab scene frame by frame. Re-run it whenever algorithms are added so the
screenshots show every registered solver. The GIF needs Pillow
(``py -m pip install pillow``), which is not a runtime dependency.
"""

from __future__ import annotations

import argparse
import math
import os
import sys
from pathlib import Path

os.environ["SDL_VIDEODRIVER"] = "dummy"
os.environ["SDL_AUDIODRIVER"] = "dummy"

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pygame  # noqa: E402

from maze_rescue.algorithms import GENERATORS  # noqa: E402
from maze_rescue.app import App  # noqa: E402
from maze_rescue.config import Settings  # noqa: E402
from maze_rescue.lab.scene import LabScene, Phase  # noqa: E402

FPS = 60


def slider_for(rate: float) -> float:
    """Inverse of ``speed_from_slider`` (1..1000 steps/s on a log scale)."""
    return min(0.96, max(0.0, math.log10(max(1.0, rate)) / 3))  # stay below the "instant" snap


class Capture:
    def __init__(self, seed: int, generator: str, size: int) -> None:
        self.app = App(Settings(music=False, generator=generator))
        self.seed, self.size = seed, size
        self.race_fraction = 0.6

    def scene(self, *, weighted: bool = False) -> LabScene:
        scene = LabScene(self.app, seed=self.seed)
        scene.size_index = self.size
        scene.weighted = weighted
        scene.new_maze()
        self.app.switch(scene)
        self.app._apply_switch()
        scene.playing = False
        return scene

    def raced(self, *, weighted: bool = False) -> LabScene:
        """A scene whose maze is generated, with the race reset at the chosen endpoints."""
        scene = self.scene(weighted=weighted)
        while scene.phase is Phase.GENERATING:
            scene.step()
        rows, cols = scene.maze.rows, scene.maze.cols
        scene.set_endpoint((rows // 2, cols // 2), goal=False)
        scene.set_endpoint((0, cols - 1), goal=True)
        scene.playing = False
        return scene

    def render(self, scene: LabScene, settle: float = 1.0) -> pygame.Surface:
        scene.update(settle)  # paused: only lets path reveals / toasts settle
        scene.toast = ("", 0.0)
        scene.draw(self.app.screen)
        return self.app.screen

    def save(self, scene: LabScene, path: Path, settle: float = 1.0) -> None:
        pygame.image.save(self.render(scene, settle), str(path))
        print(f"wrote {path}")

    def race_ticks(self) -> int:
        scene = self.raced()
        assert scene.race is not None
        scene.race.run_to_end()
        return scene.race.ticks

    # ------------------------------------------------------------- stills
    def stills(self, out: Path, generator_shot: str) -> None:
        scene = self.scene()
        if generator_shot in scene.gen_keys:
            scene.gen_index = scene.gen_keys.index(generator_shot)
            scene.new_maze()
            scene.playing = False
        gen = scene.gen
        assert gen is not None
        while scene.phase is Phase.GENERATING and len(gen.visit_order) + gen.walls_added < 0.45 * len(scene.base):
            scene.step()
        self.save(scene, out / "lab-generation.png", settle=0.0)

        total = self.race_ticks()
        scene = self.raced()
        while scene.race is not None and scene.race.ticks < total * self.race_fraction:
            scene.step()
        self.save(scene, out / "lab-race.png")
        while scene.phase is not Phase.FINISHED:
            scene.step()
        self.save(scene, out / "lab-results.png")

        scene = self.raced(weighted=True)
        while scene.phase is not Phase.FINISHED:
            scene.step()
        scene.show_results = False
        self.save(scene, out / "lab-weighted.png")

    # ---------------------------------------------------------------- gif
    def gif(self, path: Path, *, width: int = 640, gen_seconds: float = 2.0, race_seconds: float = 5.5) -> None:
        from PIL import Image

        # Dry run to learn how many ticks each phase takes, so the GIF has a fixed length.
        dry = self.scene()
        gen_ticks = 0
        while dry.phase is Phase.GENERATING:
            dry.step()
            gen_ticks += 1
        race_ticks = self.race_ticks()

        scene = self.scene()
        scene.playing = True
        scene.set_speed(slider_for(gen_ticks / gen_seconds))
        frames: list[Image.Image] = []
        every = 3  # 60 fps simulation -> 20 fps GIF
        hold = 0
        race_speed_set = False
        for i in range(FPS * 20):
            if scene.phase is not Phase.GENERATING and not race_speed_set:
                rows, cols = scene.maze.rows, scene.maze.cols
                scene.set_endpoint((rows // 2, cols // 2), goal=False)
                scene.set_endpoint((0, cols - 1), goal=True)
                scene.set_speed(slider_for(race_ticks / race_seconds))
                race_speed_set = True
            scene.update(1 / FPS)
            scene.toast = ("", 0.0)
            if i % every == 0:
                scene.draw(self.app.screen)
                small = pygame.transform.smoothscale(self.app.screen, (width, width * 9 // 16))
                img = Image.frombytes("RGB", small.get_size(), pygame.image.tobytes(small, "RGB"))
                frames.append(img.quantize(colors=192, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE))
            if scene.phase is Phase.FINISHED:
                hold += 1
                if hold > FPS * 2:
                    break
        frames[0].save(
            path, save_all=True, append_images=frames[1:], duration=1000 // (FPS // every), loop=0, optimize=True
        )
        size_mb = path.stat().st_size / 1e6
        print(f"wrote {path} ({len(frames)} frames, {size_mb:.1f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--generator", default="backtracker", help="generator used for the race shots")
    parser.add_argument("--generation-shot", default="prim", help="generator shown mid-way in lab-generation.png")
    parser.add_argument("--size", type=int, default=1, help="0 small, 1 medium, 2 large")
    parser.add_argument("--no-gif", action="store_true")
    args = parser.parse_args()

    if args.generator not in GENERATORS:
        args.generator = next(iter(GENERATORS))
    args.out.mkdir(parents=True, exist_ok=True)
    cap = Capture(args.seed, args.generator, args.size)
    cap.stills(args.out, args.generation_shot)
    if not args.no_gif:
        cap.gif(args.out / "lab-race.gif")
    pygame.quit()


if __name__ == "__main__":
    main()
