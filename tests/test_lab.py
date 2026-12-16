"""Algorithm Lab: run state, story/awards logic and a headless end-to-end run of the scene."""

from __future__ import annotations

import random
from dataclasses import dataclass

import pygame
import pytest

from maze_rescue.algorithms import GENERATORS, SOLVERS, generate_maze
from maze_rescue.algorithms.registry import GeneratorInfo
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.lab import story
from maze_rescue.lab.runner import AlgorithmRun, GenerationRun, Race, clear_terrain, make_terrain
from maze_rescue.lab.story import Phase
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


# ------------------------------------------------------------------- story
@dataclass
class Row:
    key: str
    found: bool = True
    visited: int = 100
    path_length: int = 40
    path_cost: int = 40


def test_route_award_ignores_fewer_expansions():
    """DFS explores the least but takes a longer route: it must not win the route award."""
    rows = [Row("bfs", visited=400, path_length=40), Row("dfs", visited=90, path_length=74), Row("astar", visited=120)]
    s = story.summarize(rows, weighted=False)
    assert s.route.title == "Shortest path"
    assert s.route.winners == ("astar", "bfs")  # least-exploring optimal finder first
    assert s.route.detail == "40 steps"
    assert s.explored.winners == ("dfs",)
    assert s.explored.title == "Fewest cells explored"
    assert s.longer_pct == {"bfs": 0, "dfs": 85, "astar": 0}
    assert s.sentence.startswith("A* and BFS both found the shortest route (40 steps), but A* explored 70% fewer")
    assert "DFS finished sooner (only 90 cells explored), but its route was 85% longer." in s.sentence
    assert "DFS found the shortest" not in s.sentence


def test_sole_winner_is_compared_with_the_hardest_worker():
    rows = [Row("astar", visited=31, path_length=71), Row("bfs", visited=100, path_length=72)]
    s = story.summarize(rows, weighted=False)
    assert s.route.winners == ("astar",)
    assert s.sentence.startswith("A* found the shortest route (71 steps) and explored 69% fewer cells than BFS.")
    assert "BFS also reached the goal, but its route was 1% longer." in s.sentence


def test_mud_awards_go_to_the_cheapest_route_not_the_shortest():
    rows = [
        Row("bfs", visited=300, path_length=40, path_cost=145),
        Row("dijkstra", visited=330, path_length=50, path_cost=119),
        Row("astar", visited=320, path_length=50, path_cost=119),
    ]
    s = story.summarize(rows, weighted=True)
    assert s.route.title == "Cheapest path"
    assert s.route.winners == ("astar", "dijkstra")
    assert s.route.detail == "cost 119"
    assert s.explored.winners == ("bfs",)
    assert "cheapest route (cost 119)" in s.sentence
    assert "BFS finished slightly sooner, but its route cost 22% more." in s.sentence
    # Without mud the same racers are judged by length, and BFS wins.
    assert story.summarize(rows, weighted=False).route.winners == ("bfs",)


def test_summary_handles_ties_and_racers_that_get_lost():
    rows = [Row("bfs", visited=50), Row("dijkstra", visited=50), Row("wall_follower", found=False, visited=9)]
    s = story.summarize(rows, weighted=False)
    assert s.route.winners == ("bfs", "dijkstra")
    assert "after exploring the same number of cells" in s.sentence
    assert "Wall Follower never reached the goal." in s.sentence
    assert s.explored.winners == ("bfs", "dijkstra")  # only finishers compete

    nobody = story.summarize([Row("dfs", found=False)], weighted=False)
    assert nobody.route is None and nobody.explored is None
    assert nobody.sentence == "No algorithm reached the goal."


def test_summary_from_a_real_race_never_crowns_a_longer_route():
    maze = generate_maze(15, 15, seed=8, braid=0.6)
    goals = frozenset({(14, 14)})
    race = Race([(k, AlgorithmRun(SOLVERS[k].func(maze, (0, 0), goals), maze)) for k in sorted(SOLVERS)])
    race.run_to_end()
    rows = race.results()
    s = story.summarize(rows, weighted=False)
    best = min(r.path_length for r in rows if r.found)
    assert {r.key for r in rows if r.found and r.path_length == best} == set(s.route.winners)
    for key in ("bfs", "astar", "dijkstra", "bidirectional"):
        assert key in s.route.winners  # the optimal solvers always share the route award


def test_narration_per_phase():
    text = story.narrate(Phase.BUILD, generator="prim", racers=["bfs"])
    assert "Prim's algorithm grows the maze outward" in text and "Gold cells" in text
    for key in GENERATORS:  # every generator has a caption
        assert story.narrate(Phase.BUILD, generator=key, racers=[])

    ready = story.narrate(Phase.READY, generator="prim", racers=["bfs", "dfs", "astar"], countdown=1.2)
    assert "BFS, DFS and A* will race from START to GOAL" in ready
    assert ready.endswith("Starting in 2...")
    assert "Mud" in story.narrate(Phase.READY, generator="prim", racers=["bfs"], mud=True)

    race = story.narrate(Phase.RACE, generator="prim", racers=["bfs", "astar"])
    assert race == story.RACE_INTRO and "darker means earlier" in race
    later = story.narrate(Phase.RACE, generator="prim", racers=["bfs", "astar"], elapsed=5.5)
    assert later == story.explainer("bfs")
    mud = story.narrate(Phase.RACE, generator="prim", racers=["bfs"], mud=True, elapsed=5.5)
    assert mud == story.MUD_NOTE
    partial = story.narrate(Phase.RACE, generator="prim", racers=["bfs", "astar"], finished=["astar"])
    assert partial.startswith("A* has reached the goal; BFS is still searching.")

    s = story.summarize([Row("bfs")], weighted=False)
    assert story.narrate(Phase.RESULTS, generator="prim", racers=["bfs"], summary=s) == s.sentence


def test_every_solver_has_plain_english_copy():
    for key in SOLVERS:
        assert story.short_name(key)
        assert 0 < len(story.one_liner(key)) <= 40, key
        assert story.explainer(key).endswith("."), key


def test_legend_shows_only_what_is_on_screen():
    build = story.legend(Phase.BUILD, mud=False, has_frontier=True, has_head=True, prefilled=False)
    assert build == ["digger", "candidate", "built", "rock"]
    assert "rock" not in story.legend(Phase.BUILD, mud=False, has_frontier=False, has_head=False, prefilled=True)
    race = story.legend(Phase.RACE, mud=False, has_frontier=True, has_head=True, prefilled=False)
    assert race == ["start", "goal", "explored", "next", "now"]
    results = story.legend(Phase.RESULTS, mud=True, has_frontier=True, has_head=True, prefilled=False)
    assert results == ["start", "goal", "explored", "route", "mud"]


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

    kwargs.setdefault("show_tip", False)
    scene = LabScene(app, **kwargs)
    app.switch(scene)
    app._apply_switch()
    return scene


def frame(app, scene, dt=1 / 60):
    scene.update(dt)
    scene.draw(app.screen)


def run_until(app, scene, phase, frames=6000):
    for _ in range(frames):
        if scene.phase is phase:
            return
        frame(app, scene)
    raise AssertionError(f"never reached {phase}")


def key(scene, k, mod=0):
    scene.handle_event(pygame.event.Event(pygame.KEYDOWN, key=k, mod=mod))


def click(scene, pos, button=1):
    scene.handle_event(pygame.event.Event(pygame.MOUSEBUTTONDOWN, button=button, pos=pos))


def chunks(seq, n):
    return [seq[i : i + n] for i in range(0, len(seq), n)]


def test_lab_autoplays_the_whole_story_without_input(app):
    from maze_rescue.lab.scene import COUNTDOWN, DEFAULT_RACE, GEN_SECONDS, RACE_SECONDS

    scene = make_lab(app, seed=4)
    assert scene.phase is Phase.BUILD and scene.playing
    assert scene.selected == list(DEFAULT_RACE)
    seen = []
    t = 0.0
    while scene.phase is not Phase.RESULTS:
        if not seen or seen[-1] is not scene.phase:
            seen.append(scene.phase)
            assert story.STEPS[story.STEP_OF[scene.phase]] in ("Build a maze", "Race the algorithms")
        frame(app, scene)
        t += 1 / 60
        assert t < GEN_SECONDS + COUNTDOWN + 2 * RACE_SECONDS, "autoplay stalled"
    assert seen == [Phase.BUILD, Phase.READY, Phase.RACE]
    assert t > GEN_SECONDS * 0.8  # watchable, not instant
    assert scene.summary is not None and scene.summary.route is not None
    assert scene.narration() == scene.summary.sentence
    assert scene.primary_label() == "Race again"
    assert [p.key for p in scene.panes] == list(DEFAULT_RACE)


def test_primary_button_walks_through_the_phases(app):
    scene = make_lab(app, seed=6)
    click(scene, scene.help_button.rect.center)
    assert scene.help_open
    click(scene, (10, 10))  # any click closes help
    assert not scene.help_open

    scene.playing = False
    assert scene.primary_label() == "Resume building" or scene.primary_label() == "Build maze"
    click(scene, scene.primary.rect.center)
    assert scene.playing and scene.primary_label() == "Finish maze now"
    click(scene, scene.primary.rect.center)  # finish building at once
    run_until(app, scene, Phase.READY)
    assert scene.gen.done
    assert_perfect(scene.base)

    assert scene.primary_label() == "Start race"
    click(scene, scene.primary.rect.center)
    assert scene.phase is Phase.RACE
    assert scene.primary_label() == "Skip to results"
    click(scene, scene.primary.rect.center)
    run_until(app, scene, Phase.RESULTS)
    assert not scene.primary.visible() and scene.again_button.visible()

    click(scene, scene.again_button.rect.center)
    assert scene.phase is Phase.RACE and scene.race.ticks == 0
    run_until(app, scene, Phase.RESULTS)
    click(scene, scene.new_button.rect.center)
    assert scene.phase is Phase.BUILD and scene.race is None


def test_ready_counts_down_then_races(app):
    from maze_rescue.lab.scene import COUNTDOWN

    scene = make_lab(app, seed=7)
    scene.skip()
    run_until(app, scene, Phase.READY)
    assert "Starting in 3..." in scene.narration()
    key(scene, pygame.K_SPACE)  # pausing holds the racers on the start line
    frame(app, scene, COUNTDOWN + 1)
    assert scene.phase is Phase.READY and "Starting in" not in scene.narration()
    key(scene, pygame.K_SPACE)
    for _ in range(int(COUNTDOWN * 60) + 5):
        frame(app, scene)
    assert scene.phase is Phase.RACE


@pytest.mark.parametrize("weighted", [False, True])
def test_lab_races_every_registered_solver_to_a_valid_path(app, weighted):
    scene = make_lab(app, seed=5)
    scene.size_index = 0
    scene.new_maze()
    if weighted:
        key(scene, pygame.K_m)
    scene.skip()
    run_until(app, scene, Phase.READY)
    assert scene.panes[0].view.walls is not None  # solver panes use the static wall layer

    for group in chunks(sorted(SOLVERS), 4):
        scene.set_solvers(group)
        assert [p.key for p in scene.panes] == group
        assert scene.phase is Phase.READY
        scene.skip()
        run_until(app, scene, Phase.RESULTS)
        for pane in scene.panes:
            assert pane.run.done, pane.key
            assert_valid_path(scene.maze, pane.run.path, scene.start, {scene.goal})
        s = scene.summary
        metric = "path_cost" if weighted else "path_length"
        best = min(getattr(p.run, metric) for p in scene.panes)
        assert {p.key for p in scene.panes if getattr(p.run, metric) == best} == set(s.route.winners)
        for _ in range(3):
            frame(app, scene)
    costs = {scene.maze.cost(c) for c in scene.maze.cells()}
    assert (costs != {1}) is weighted


def test_lab_generation_animates_incrementally(app):
    from maze_rescue.lab.scene import GEN_SECONDS

    scene = make_lab(app, seed=1)
    scene.set_speed(0)  # slow
    for _ in range(30):
        frame(app, scene)
    assert scene.phase is Phase.BUILD
    gen = scene.gen
    assert 0 < gen.ticks < scene.gen_total
    assert scene.speed == pytest.approx(scene.gen_total / GEN_SECONDS * 0.4)
    view = scene.panes[0].view
    assert 0 < view.repaints < len(scene.base)  # only changed cells were repainted

    key(scene, pygame.K_SPACE)
    assert not scene.playing
    before = gen.ticks
    frame(app, scene, 1.0)
    assert gen.ticks == before  # paused
    key(scene, pygame.K_RIGHT)
    assert gen.ticks == before + 1
    key(scene, pygame.K_RETURN)  # primary action: resume
    assert scene.playing
    key(scene, pygame.K_RETURN)  # primary action: finish now
    run_until(app, scene, Phase.READY)
    assert_perfect(scene.base)


def test_lab_controls(app):
    from maze_rescue.lab.scene import MAX_PANES, SIZES
    from maze_rescue.scenes.menu import MenuScene

    scene = make_lab(app, seed=2)
    scene.skip()
    run_until(app, scene, Phase.READY)

    # Clicking cells moves start (left) and goal (right) and resets the race.
    view = scene.panes[0].view
    click(scene, view.cell_center((2, 3)))
    click(scene, view.cell_center((4, 1)), button=3)
    assert (scene.start, scene.goal) == ((2, 3), (4, 1))
    assert scene.phase is Phase.READY and scene.race.ticks == 0

    loops = scene.loops
    click(scene, scene.loops_toggle.rect.center)
    assert scene.loops is not loops
    assert "dfs" in scene.selected
    click(scene, scene.mud_toggle.rect.center)
    assert scene.weighted
    assert "dfs" not in scene.selected and "dijkstra" in scene.selected  # Dijkstra understands mud
    assert scene.legend_items()[-1] == "mud"

    # Solver cards toggle racers, between 1 and MAX_PANES of them.
    n = len(scene.selected)
    card = next(c for c, k in zip(scene.cards, scene.solver_keys, strict=True) if k not in scene.selected)
    click(scene, card.rect.center)
    assert len(scene.selected) == n + 1 == len(scene.panes)
    for c in scene.cards:
        if not c.selected():
            click(scene, c.rect.center)
    assert len(scene.selected) == MAX_PANES
    for c in scene.cards:
        if c.selected():
            click(scene, c.rect.center)
    assert len(scene.selected) == 1

    speed = scene.speed_index
    key(scene, pygame.K_MINUS)
    assert scene.speed_index == speed - 1
    click(scene, scene.speed_picker.segment(3).center)
    assert scene.speed_index == 3

    size = scene.size_index
    key(scene, pygame.K_s)
    assert scene.size_index == (size + 1) % len(SIZES)
    assert scene.phase is Phase.BUILD
    assert (scene.base.rows, scene.base.cols) == SIZES[scene.size_index][1:]
    gen = scene.generator_key
    click(scene, scene.gen_selector.next_rect.center)
    assert scene.generator_key != gen

    playing = scene.playing
    click(scene, scene.play_button.rect.center)
    assert scene.playing is not playing

    for _ in range(3):
        frame(app, scene)
    key(scene, pygame.K_ESCAPE)
    app._apply_switch()
    assert isinstance(app.scene, MenuScene)


def test_first_visit_tip_shows_once_per_session(app, monkeypatch):
    from maze_rescue.lab import scene as lab_scene

    monkeypatch.setitem(lab_scene._session, "tip_seen", False)
    first = make_lab(app, seed=1, show_tip=None)
    assert first.tip_visible
    frame(app, first)
    key(first, pygame.K_RETURN)  # dismisses the tip without acting
    assert not first.tip_visible and first.phase is Phase.BUILD and first.playing
    again = make_lab(app, seed=1, show_tip=None)
    assert not again.tip_visible

    monkeypatch.setitem(lab_scene._session, "tip_seen", False)
    timed = make_lab(app, seed=1, show_tip=None)
    frame(app, timed, lab_scene.TIP_SECONDS + 0.1)
    assert not timed.tip_visible


def test_panel_is_cached_between_frames(app, monkeypatch):
    scene = make_lab(app, seed=3)
    calls = []
    original = scene._render_panel
    monkeypatch.setattr(scene, "_render_panel", lambda surf: calls.append(1) or original(surf))
    for _ in range(10):
        frame(app, scene)
    assert len(calls) <= 1
    scene.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=scene.cards[0].rect.center, rel=(0, 0), buttons=()))
    frame(app, scene)
    assert len(calls) <= 2


def test_lab_supports_wall_adding_generators(app, monkeypatch):
    monkeypatch.setitem(GENERATORS, "comb", GeneratorInfo("comb", "Comb", comb, "test"))
    scene = make_lab(app, seed=3)
    scene.gen_keys.append("comb")
    scene.gen_index = scene.gen_keys.index("comb")
    scene.new_maze()
    scene.set_speed(1)
    for _ in range(20):
        frame(app, scene)
    assert scene.gen.prefilled
    assert "rock" not in scene.legend_items()
    scene.skip()
    run_until(app, scene, Phase.READY)
    scene.skip()
    run_until(app, scene, Phase.RESULTS)
    assert_perfect(scene.base)
    for pane in scene.panes:
        assert_valid_path(scene.maze, pane.run.path, scene.start, {scene.goal})
