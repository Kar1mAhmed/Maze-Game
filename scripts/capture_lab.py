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
from maze_rescue.lab.scene import DEFAULT_SIZE, LabScene, Phase  # noqa: E402

FPS = 60


class Capture:
    def __init__(self, seed: int, generator: str, size: int) -> None:
        self.app = App(Settings(music=False))
        self.seed, self.generator, self.size = seed, generator, size

    def scene(self, *, weighted: bool = False, generator: str | None = None, tip: bool = False) -> LabScene:
        scene = LabScene(self.app, seed=self.seed, generator=generator or self.generator, show_tip=tip)
        scene.size_index = self.size
        scene.weighted = weighted
        scene.new_maze()
        self.app.switch(scene)
        self.app._apply_switch()
        scene.playing = False
        return scene

    def raced(self, *, weighted: bool = False) -> LabScene:
        """A scene whose maze is built, with the racers on the start line."""
        scene = self.scene(weighted=weighted)
        while scene.phase is Phase.BUILD:
            scene.step()
        scene.playing = False
        return scene

    def render(self, scene: LabScene, settle: float = 1.0) -> pygame.Surface:
        scene.update(settle)  # paused: only lets path reveals settle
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
        scene = self.scene(generator=generator_shot, tip=True)
        gen = scene.gen
        assert gen is not None
        while scene.phase is Phase.BUILD and gen.ticks < 0.45 * scene.gen_total:
            scene.step()
        scene.tip_left = 0.0
        scene.playing = True  # show the button as it reads during autoplay (no time passes)
        self.save(scene, out / "lab-generation.png", settle=0.0)

        total = self.race_ticks()
        scene = self.raced()
        scene.begin_race()
        while scene.race is not None and scene.race.ticks < total * 0.4:
            scene.step()
        scene.playing = True
        for pane in scene.panes:
            pane.reveal = 1.0 if pane.run.found else 0.0
        self.save(scene, out / "lab-race.png", settle=0.0)
        while scene.phase is not Phase.RESULTS:
            scene.step()
        self.save(scene, out / "lab-results.png")

        scene = self.raced(weighted=True)
        scene.set_solvers(["bfs", "dijkstra", "astar"])
        scene.begin_race()
        while scene.phase is not Phase.RESULTS:
            scene.step()
        self.save(scene, out / "lab-weighted.png")

    # ---------------------------------------------------------------- gif
    def gif(self, path: Path, *, width: int = 640, speed: int = 2, every: int = 4, hold: float = 3.0) -> None:
        """Record the autoplaying story from the moment the Lab opens (no input at all)."""
        from PIL import Image

        scene = self.scene()
        scene.playing = True
        scene.set_speed(speed)
        frames: list[Image.Image] = []
        held = 0
        for i in range(FPS * 40):
            scene.update(1 / FPS)
            if i % every == 0:
                scene.draw(self.app.screen)
                small = pygame.transform.smoothscale(self.app.screen, (width, width * 9 // 16))
                img = Image.frombytes("RGB", small.get_size(), pygame.image.tobytes(small, "RGB"))
                frames.append(img.quantize(colors=128, method=Image.Quantize.FASTOCTREE, dither=Image.Dither.NONE))
            if scene.phase is Phase.RESULTS:
                held += 1
                if held > FPS * hold:
                    break
        frames[0].save(
            path, save_all=True, append_images=frames[1:], duration=1000 * every // FPS, loop=0, optimize=True
        )
        size_mb = path.stat().st_size / 1e6
        print(f"wrote {path} ({len(frames)} frames, {size_mb:.1f} MB)")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--out", type=Path, default=ROOT / "docs" / "screenshots")
    parser.add_argument("--seed", type=int, default=19)
    parser.add_argument("--generator", default="prim", help="generator used for the race shots")
    parser.add_argument("--generation-shot", default="prim", help="generator shown mid-way in lab-generation.png")
    parser.add_argument("--size", type=int, default=DEFAULT_SIZE, help="0 small, 1 medium, 2 large")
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
