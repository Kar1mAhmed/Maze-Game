"""Algorithm Lab: pure run-state logic plus a headless end-to-end run of the scene."""

from __future__ import annotations

import math
import random

import pygame
import pytest

from maze_rescue.algorithms import GENERATORS, SOLVERS, generate_maze
from maze_rescue.algorithms.registry import GeneratorInfo
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.lab.controls import speed_from_slider
from maze_rescue.lab.runner import AlgorithmRun, GenerationRun, Race, clear_terrain, make_terrain
from tests.helpers import assert_perfect, assert_valid_path


# --------------------------------------------------------------- AlgorithmRun
def scripted():
    yield steps.frontier((0, 0))
    yield steps.current((0, 0))
    yield steps.visit((0, 0))
    yield steps.frontier((0, 1), (1, 0))
    yield steps.current((0, 1))
    yield steps.visit((0, 1))
    yield steps.frontier((0, 2))
    yield steps.current((0, 2))
    yield steps.visit((0, 2))
    yield steps.path([(0, 0), (0, 1), (0, 2)])


def test_run_tracks_frontier_visits_and_path():
    maze = Maze(2, 3)
    maze.set_cost((0, 2), 5)
    run = AlgorithmRun(scripted(), maze)

    assert run.tick() == 3  # frontier, current, visit
    assert run.visit_order == {(0, 0): 0}
    assert run.frontier == set()
    assert run.current == ((0, 0),)
    assert run.dirty == {(0, 0)}

    run.tick()
    assert run.visited == 2
    assert run.frontier == {(1, 0)}  # (0, 1) left the open set when visited
    assert run.frontier_size == 1
    assert run.pop_dirty() == {(0, 0), (0, 1), (1, 0)}
    assert run.dirty == set()

    run.run_to_end()
    assert run.done and run.found
    assert run.current == ()
    assert run.visit_order[(0, 2)] == 2
    assert run.path_length == 2
    assert run.path_cost == 1 + 5
    assert run.steps == 10
    assert run.max_frontier == 2


def test_run_stops_at_path_and_ignores_further_steps():
    def solver():
        yield steps.visit((0, 0))
        yield steps.path([(0, 0)])
        raise AssertionError("consumed past PATH")

    run = AlgorithmRun(solver())
    run.run_to_end()
    assert run.done and run.path == ((0, 0),)
    assert run.step() is None
    assert run.tick() == 0


def test_run_without_path_is_not_found():
    run = AlgorithmRun(iter([steps.visit((0, 0)), steps.path([])]))
    run.run_to_end()
    assert run.done and not run.found and run.path_length == 0


def test_revisits_keep_first_order():
    run = AlgorithmRun(iter([steps.visit((0, 0)), steps.visit((0, 1)), steps.visit((0, 0))]))
    run.run_to_end()
    assert run.visit_order == {(0, 0): 0, (0, 1): 1}
    assert run.visited == 2


def test_tick_respects_max_steps():
    run = AlgorithmRun((steps.frontier((0, i)) for i in range(50)), max_steps_per_tick=10)
    assert run.tick() == 10
    assert run.frontier_size == 10


# -------------------------------------------------------------- GenerationRun
def test_generation_run_builds_backtracker_maze_tick_by_tick():
    maze = Maze(6, 8)
    run = GenerationRun(GENERATORS["backtracker"].func(maze, random.Random(1)), maze)
    ticks = 0
    while not run.done:
        assert run.tick() <= 3  # carve + visit + current per tick at most
        ticks += 1
    assert_perfect(maze)
    assert run.carved == len(maze) - 1
    assert run.full_redraw
    assert not run.prefilled
    assert ticks > len(maze)  # backtracking moves of the head are ticks too


@pytest.mark.parametrize("key", sorted(GENERATORS))
def test_every_generator_runs_through_generation_run(key):
    maze = Maze(8, 10)
    run = GenerationRun(GENERATORS[key].func(maze, random.Random(3)), maze)
    for _ in range(100_000):
        if run.done:
            break
        run.tick()
    assert run.done
    assert_perfect(maze)
    assert all(run.joined(c) for c in maze.cells())


def comb(maze: Maze, rng: random.Random):
    """A tiny wall-adding generator: open grid, then walls leave a comb (column 0 is the spine)."""
    maze.open_all()
    for r in range(maze.rows - 1):
        for c in range(1, maze.cols):
            maze.build_wall((r, c), (r + 1, c))
            yield steps.wall((r, c), (r + 1, c))


def test_generation_run_detects_wall_adding_generators():
    maze = Maze(4, 5)
    run = GenerationRun(comb(maze, random.Random()), maze)
    run.tick()
    assert run.prefilled and run.full_redraw
    assert run.joined((3, 4))
    run.run_to_end()
    assert run.walls_added == 3 * 4
    assert_perfect(maze)


def test_generation_fast_forwards_reannounced_carves():
    """Recursive Division style: CARVE every open passage first, then add walls."""

    def division(maze: Maze, rng: random.Random):
        maze.open_all()
        for a in maze.cells():
            for b in maze.passages(a):
                if a < b:
                    yield steps.carve(a, b)
        yield from comb_walls(maze)

    def comb_walls(maze: Maze):
        for r in range(maze.rows - 1):
            for c in range(1, maze.cols):
                maze.build_wall((r, c), (r + 1, c))
                yield steps.current((r, c))
                yield steps.wall((r, c), (r + 1, c))

    maze = Maze(5, 5)
    run = GenerationRun(division(maze, random.Random()), maze)
    run.tick()
    assert run.walls_added == 0 and run.current  # all re-announced carves passed in one tick
    assert run.carved == 0
    run.run_to_end()
    assert_perfect(maze)


# ------------------------------------------------------------------------ Race
def fake_solver(n_visits: int, path_len: int):
    def gen():
        for i in range(n_visits):
            yield steps.frontier((0, i + 1))
            yield steps.visit((0, i))
        yield steps.path([(0, i) for i in range(path_len)])

    return gen()


def test_race_runs_in_lockstep_and_ranks_with_ties():
    race = Race([("slow", AlgorithmRun(fake_solver(5, 3))), ("a", AlgorithmRun(fake_solver(2, 2)))])
    race.entries.append(type(race.entries[0])("b", AlgorithmRun(fake_solver(2, 2))))
    race.tick()
    assert [e.run.visited for e in race.entries] == [1, 1, 1]
    race.run_to_end()
    assert race.done
    finish = {e.key: e.finish_tick for e in race.entries}
    assert finish == {"slow": 6, "a": 3, "b": 3}  # the tick that consumes PATH finishes the run
    assert race.ranks() == {"a": 1, "b": 1, "slow": 3}
    rows = race.results()
    assert [r.key for r in rows] == ["a", "b", "slow"]
    assert rows[2].visited == 5 and rows[2].path_length == 2


def test_unsolved_runs_are_unranked_and_last():
    race = Race(
        [("lost", AlgorithmRun(iter([steps.visit((0, 0)), steps.path([])]))), ("ok", AlgorithmRun(fake_solver(3, 2)))]
    )
    race.run_to_end()
    assert race.ranks() == {"ok": 1}
    assert [r.key for r in race.results()] == ["ok", "lost"]
    assert race.results()[1].rank is None


@pytest.mark.parametrize("key", sorted(SOLVERS))
def test_every_solver_runs_through_algorithm_run(key):
    maze = generate_maze(9, 11, seed=4, braid=0.5)
    make_terrain(maze, random.Random(2))
    run = AlgorithmRun(SOLVERS[key].func(maze, (0, 0), frozenset({(8, 10)})), maze)
    while not run.done:
        run.tick()
    assert_valid_path(maze, run.path, (0, 0), {(8, 10)})
    assert run.path_cost == sum(maze.cost(c) for c in run.path[1:])
    assert run.visited >= 1


# --------------------------------------------------------------------- terrain
def test_terrain_is_deterministic_and_bounded():
    a, b = Maze(20, 30), Maze(20, 30)
    make_terrain(a, random.Random(9))
    make_terrain(b, random.Random(9))
    costs = [a.cost(c) for c in a.cells()]
    assert costs == [b.cost(c) for c in b.cells()]
    assert min(costs) == 1 and max(costs) <= 9 and len(set(costs)) >= 4
    clear_terrain(a)
    assert {a.cost(c) for c in a.cells()} == {1}


def test_speed_slider_is_log_scale_with_instant_top():
    assert speed_from_slider(0.0) == pytest.approx(1.0)
    assert speed_from_slider(1 / 3) == pytest.approx(10.0)
    assert speed_from_slider(2 / 3) == pytest.approx(100.0)
    assert math.isinf(speed_from_slider(1.0))


# ------------------------------------------------------------- headless scene
@pytest.fixture
def app():
    from maze_rescue.app import App
    from maze_rescue.config import Settings

    a = App(Settings(music=False))
    yield a
    pygame.quit()


def make_lab(app, **kwargs):
    from maze_rescue.lab.scene import LabScene

    scene = LabScene(app, **kwargs)
    app.switch(scene)
    app._apply_switch()
    return scene


def run_until(app, scene, phase, frames=3000):
    for _ in range(frames):
        if scene.phase is phase:
            return
        scene.update(1 / 60)
        scene.draw(app.screen)
    raise AssertionError(f"never reached {phase}")


def key(scene, k, mod=0):
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))


def chunks(seq, n):
    return [seq[i : i + n] for i in range(0, len(seq), n)]


@pytest.mark.parametrize("weighted", [False, True])
def test_lab_races_every_registered_solver_to_a_valid_path(app, weighted):
    from maze_rescue.lab.scene import Phase

    scene = make_lab(app, seed=5)
    scene.size_index = 0
    scene.new_maze()
    scene.set_speed(1.0)
    assert math.isinf(scene.speed)
    if weighted:
        key(scene, pygame.K_w)
    run_until(app, scene, Phase.RACING)
    assert scene.panes[0].view.walls is not None  # solver panes use the static wall layer

    for group in chunks(sorted(SOLVERS), 4):
        scene.set_solvers(group)
        assert [p.key for p in scene.panes] == group
        run_until(app, scene, Phase.FINISHED)
        for pane in scene.panes:
            assert pane.run.done, pane.key
            assert_valid_path(scene.maze, pane.run.path, scene.start, {scene.goal})
        ranks = scene.race.ranks()
        assert sorted(ranks) == sorted(group)
        assert min(ranks.values()) == 1
        for _ in range(3):
            scene.update(1 / 60)
            scene.draw(app.screen)
    costs = {scene.maze.cost(c) for c in scene.maze.cells()}
    assert (costs != {1}) is weighted


def test_lab_generation_animates_incrementally(app):
    from maze_rescue.lab.scene import Phase

    scene = make_lab(app, seed=1)
    scene.set_speed(0.5)  # ~32 steps/s
    for _ in range(30):
        scene.update(1 / 60)
        scene.draw(app.screen)
    assert scene.phase is Phase.GENERATING
    gen = scene.gen
    assert 0 < gen.ticks < 30
    view = scene.panes[0].view
    assert 0 < view.repaints < len(scene.base)  # only changed cells were repainted

    key(scene, pygame.K_SPACE)
    assert not scene.playing
    before = gen.ticks
    scene.update(1.0)
    assert gen.ticks == before  # paused
    key(scene, pygame.K_RIGHT)
    assert gen.ticks == before + 1
    key(scene, pygame.K_RETURN)  # skip to the end of the phase
    run_until(app, scene, Phase.RACING)
    assert_perfect(scene.base)


def test_lab_controls(app):
    from maze_rescue.lab.scene import SIZES, Phase
    from maze_rescue.scenes.menu import MenuScene

    scene = make_lab(app, seed=2)
    scene.set_speed(1.0)
    run_until(app, scene, Phase.RACING)

    # Clicking cells moves start (left) and goal (right) and restarts the race.
    view = scene.panes[0].view
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=view.cell_center((2, 3))))
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=3, pos=view.cell_center((4, 1))))
    assert (scene.start, scene.goal) == ((2, 3), (4, 1))
    assert scene.phase is Phase.RACING and scene.race.ticks == 0

    loops = scene.loops
    key(scene, pygame.K_l)
    assert scene.loops is not loops
    key(scene, pygame.K_w)
    assert scene.weighted

    n = len(scene.selected)
    key(scene, pygame.K_1)
    assert len(scene.selected) in (n - 1, n + 1)
    assert len(scene.panes) == len(scene.selected)

    speed = scene.slider
    key(scene, pygame.K_MINUS)
    assert scene.slider < speed

    size = scene.size_index
    key(scene, pygame.K_s)
    assert scene.size_index == (size + 1) % len(SIZES)
    assert scene.phase is Phase.GENERATING
    assert (scene.base.rows, scene.base.cols) == SIZES[scene.size_index][1:]

    key(scene, pygame.K_g)
    key(scene, pygame.K_n)
    key(scene, pygame.K_r)
    assert scene.phase is Phase.GENERATING

    # Clickable panel: the play button toggles playback.
    play = scene.buttons[0]
    playing = scene.playing
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=1, pos=play.rect.center))
    assert scene.playing is not playing

    for _ in range(3):
        scene.update(1 / 60)
        scene.draw(app.screen)
    key(scene, pygame.K_ESCAPE)
    app._apply_switch()
    assert isinstance(app.scene, MenuScene)


def test_lab_supports_wall_adding_generators(app, monkeypatch):
    from maze_rescue.lab.scene import Phase

    monkeypatch.setitem(GENERATORS, "comb", GeneratorInfo("comb", "Comb", comb, "test"))
    scene = make_lab(app, seed=3)
    scene.gen_keys.append("comb")
    scene.gen_index = scene.gen_keys.index("comb")
    scene.new_maze()
    scene.set_speed(0.6)
    for _ in range(20):
        scene.update(1 / 60)
        scene.draw(app.screen)
    assert scene.gen.prefilled
    scene.skip()
    run_until(app, scene, Phase.FINISHED)
    assert_perfect(scene.base)
    for pane in scene.panes:
        assert_valid_path(scene.maze, pane.run.path, scene.start, {scene.goal})
