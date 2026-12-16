"""The per-frame fast paths draw and behave exactly like the straightforward versions."""

from __future__ import annotations

import pygame
import pytest

from maze_rescue.app import App
from maze_rescue.config import Settings
from maze_rescue.game import power as power_mod
from maze_rescue.game.level import KID_SIZE, Level


class _NoKeys:
    def __getitem__(self, key: int) -> bool:
        return False


NO_KEYS = _NoKeys()


@pytest.fixture
def app():
    a = App(Settings(rows=30, cols=30, kids=6, music=False))
    yield a
    pygame.quit()


def _reference_exploration(p: power_mod.Power, surface: pygame.Surface, level: Level, offset, view) -> None:
    """The original, unoptimised exploration drawing."""
    fade = p.explore_alpha
    t = p.t
    blits = []
    (r0, c0), (r1, c1) = level.visible_cells(offset, view)
    for row in range(r0, r1 + 1):
        for col in range(c0, c1 + 1):
            cell = (row, col)
            at = p.visit_at.get(cell)
            if at is not None and at <= t:
                flash = max(0.0, 1 - (t - at) / power_mod.REVEAL_FLASH)
                tile = power_mod._tile(p.color, power_mod._quantise((95 + 110 * flash) * fade), filled=True)
            else:
                at = p.frontier_at.get(cell)
                if at is None or at > t:
                    continue
                tile = power_mod._tile(p.color, power_mod._quantise(150 * fade), filled=False)
            if tile is not None:
                blits.append((tile, level.cell_rect(cell).move(offset).topleft))
    surface.fblits(blits)


@pytest.mark.parametrize("t", [0.0, 0.1, 0.3, 0.56, 0.9, 1.2])
def test_exploration_matches_reference_pixels(app, t):
    level = Level(app.settings, seed=7)
    level.player.hitbox.center = level.cell_center((15, 15))
    p = level.toggle_path("bfs")
    p.t = t
    view = pygame.Rect(0, 64, 1280, 656)
    cam = level.camera_offset(view)
    offset = (int(cam.x), int(cam.y))
    fast, ref = pygame.Surface((1280, 720)), pygame.Surface((1280, 720))
    p._draw_exploration(fast, level, offset, view)
    _reference_exploration(p, ref, level, offset, view)
    assert pygame.image.tobytes(fast, "RGB") == pygame.image.tobytes(ref, "RGB")


def test_kid_rescued_when_boxes_just_overlap(app):
    level = Level(app.settings, seed=3)
    kid = next(iter(level.kids))
    kx, ky = level.cell_center(kid)
    level.player.hitbox.center = (kx - (KID_SIZE + level.player.hitbox.w) // 2 + 2, ky)
    level.update(0.0, NO_KEYS)
    assert level.rescued == 1 and kid not in level.kids


def test_kid_not_rescued_when_apart(app):
    level = Level(app.settings, seed=3)
    kid = next(iter(level.kids))
    kx, ky = level.cell_center(kid)
    level.player.hitbox.center = (kx - (KID_SIZE + level.player.hitbox.w) // 2 - 2, ky)
    level.update(0.0, NO_KEYS)
    assert level.rescued == 0


def test_minimap_path_points_are_cached(app):
    from maze_rescue.game.minimap import Minimap

    level = Level(app.settings, seed=5)
    p = level.toggle_path("astar")
    mm = Minimap(level)
    first = mm._path_points(p.path)
    assert mm._path_points(p.path) is first
    assert first == [mm.to_map(level.cell_center(c)) for c in p.path]
