"""Headless smoke tests for the pygame layer."""

import pygame
import pytest

from maze_rescue.app import App
from maze_rescue.config import Settings
from maze_rescue.core.maze import Direction


@pytest.fixture
def app():
    a = App(Settings(rows=6, cols=7, kids=2, music=False))
    yield a
    pygame.quit()


class NoKeys:
    def __getitem__(self, key):
        return False


class Keys:
    def __init__(self, *pressed):
        self.pressed = set(pressed)

    def __getitem__(self, key):
        return key in self.pressed


def run_frames(app, scene, frames=5):
    app.switch(scene)
    app._apply_switch()
    for _ in range(frames):
        scene.update(1 / 60)
        scene.draw(app.screen)
        app._apply_switch()


def test_every_scene_renders(app):
    from maze_rescue.scenes.lab import LabScene
    from maze_rescue.scenes.menu import MenuScene
    from maze_rescue.scenes.options import OptionsScene
    from maze_rescue.scenes.play import PlayScene
    from maze_rescue.scenes.results import ResultsScene

    for scene in (
        MenuScene(app),
        OptionsScene(app),
        LabScene(app),
        PlayScene(app, seed=1),
        ResultsScene(app, won=True, seconds=12.3, rescued=2, total=2, size=(6, 7)),
    ):
        run_frames(app, scene)


def test_player_cannot_walk_through_walls(app):
    from maze_rescue.game.level import Level

    level = Level(app.settings, seed=4)
    start = level.start
    # Pick a direction from the start that is blocked by a wall.
    blocked = Direction.N if level.maze.has_wall(start, Direction.N) else Direction.W
    key = {Direction.N: pygame.K_UP, Direction.W: pygame.K_LEFT}[blocked]
    for _ in range(120):
        level.update(1 / 60, Keys(key))
    assert level.cell_at(level.player.hitbox.center) == start


def test_player_does_not_tunnel_on_lag_spike(app):
    from maze_rescue.game.level import Level

    level = Level(app.settings, seed=4)
    for _ in range(30):
        level.update(0.05, Keys(pygame.K_UP))  # 20 fps worth of movement into the outer wall
    assert level.player.hitbox.top >= 0


def test_rescuing_kid(app):
    from maze_rescue.game.level import Level

    level = Level(app.settings, seed=2)
    kid = next(iter(level.kids))
    level.player.pos.update(level.cell_center(kid))
    level.player.hitbox.center = level.cell_center(kid)
    assert level.update(1 / 60, NoKeys())
    assert level.rescued == 1
    assert kid not in level.kids


def test_path_power_toggles(app):
    from maze_rescue.game.level import Level

    level = Level(app.settings, seed=3)
    level.toggle_path("bfs")
    assert level.overlay is not None
    level.toggle_path("bfs")
    assert level.overlay is None


def test_round_ends_when_time_runs_out(app):
    from maze_rescue.scenes.play import PlayScene
    from maze_rescue.scenes.results import ResultsScene

    scene = PlayScene(app, seed=1)
    run_frames(app, scene, frames=1)
    scene.elapsed = scene.time_limit
    scene.update(0)
    app._apply_switch()
    assert isinstance(app.scene, ResultsScene)
    assert not app.scene.won


def test_score_guards_against_zero_time():
    from maze_rescue.scenes.results import score

    assert score(rescued=3, total=3, seconds=0.0, size=(12, 16), time_limit=0, won=True) == 1000
    assert score(rescued=0, total=0, seconds=5, size=(12, 16), time_limit=60, won=False) == 0


def test_win_always_outscores_loss_on_same_maze():
    from maze_rescue.scenes.results import score

    for size in [(5, 5), (12, 16), (60, 60)]:
        slow_win = score(rescued=5, total=5, seconds=99, size=size, time_limit=100, won=True)
        near_loss = score(rescued=4, total=5, seconds=100, size=size, time_limit=100, won=False)
        assert slow_win > near_loss
