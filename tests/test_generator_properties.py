"""Algorithm-specific properties of the maze generators.

The generic guarantees (perfect maze, determinism, valid steps, large mazes) are
covered for every registered generator in ``test_generators.py``; these tests
check the characteristics that make each algorithm distinctive.
"""

import random
from collections import Counter

import pytest

from maze_rescue.algorithms import GENERATORS, generate_maze
from maze_rescue.algorithms.generation.kruskal import DisjointSet
from maze_rescue.core.maze import Direction, Maze
from maze_rescue.core.steps import StepKind

NEW_GENERATORS = [
    "aldous_broder",
    "binary_tree",
    "eller",
    "hunt_and_kill",
    "kruskal",
    "prim",
    "recursive_division",
    "sidewinder",
    "wilson",
]


def run_steps(key: str, rows: int, cols: int, seed: int = 0) -> tuple[Maze, list]:
    maze = Maze(rows, cols)
    return maze, list(GENERATORS[key].func(maze, random.Random(seed)))


@pytest.mark.parametrize("key", NEW_GENERATORS)
def test_new_generators_are_registered(key):
    info = GENERATORS[key]
    assert info.name
    assert info.description.endswith(".")
    assert len(info.description) <= 90, "description is shown in the UI; keep it to one short sentence"


@pytest.mark.parametrize("key", NEW_GENERATORS)
def test_replaying_steps_reproduces_the_maze(key):
    """A visualiser that applies CARVE/WALL steps to a closed grid ends up with the real maze."""
    maze, events = run_steps(key, 9, 13, seed=3)
    replay = Maze(9, 13)
    for step in events:
        if step.kind is StepKind.CARVE:
            replay.carve(*step.cells)
        elif step.kind is StepKind.WALL:
            replay.build_wall(*step.cells)
    assert replay.to_ascii() == maze.to_ascii()


@pytest.mark.parametrize("key", [k for k in NEW_GENERATORS if k != "recursive_division"])
def test_every_cell_is_visited_exactly_once(key):
    maze, events = run_steps(key, 11, 8, seed=5)
    visits = Counter(c for step in events if step.kind is StepKind.VISIT for c in step.cells)
    assert set(visits) == set(maze.cells())
    assert max(visits.values()) == 1


@pytest.mark.parametrize("key", NEW_GENERATORS)
def test_step_count_stays_reasonable(key):
    """Guard against re-emitting whole frontiers every iteration (steps should be ~linear)."""
    _, events = run_steps(key, 30, 30, seed=1)
    cells_mentioned = sum(len(step.cells) for step in events if step.kind is not StepKind.CURRENT)
    # The random-walk algorithms legitimately revisit cells many times; the rest stay linear.
    limit = 200 if key in ("aldous_broder", "wilson") else 12
    assert cells_mentioned <= limit * 30 * 30


@pytest.mark.parametrize("key", ["kruskal", "prim", "wilson", "aldous_broder", "eller", "hunt_and_kill"])
def test_different_seeds_give_different_mazes(key):
    mazes = {generate_maze(15, 15, key, seed=s).to_ascii() for s in range(4)}
    assert len(mazes) == 4


@pytest.mark.parametrize("seed", range(5))
def test_binary_tree_links_every_cell_north_or_east(seed):
    maze = generate_maze(12, 15, "binary_tree", seed=seed)
    corner = (0, maze.cols - 1)
    for cell in maze.cells():
        opens = maze.open_directions(cell)
        if cell == corner:
            continue
        assert opens & (Direction.N | Direction.E), f"{cell} has no passage north or east"
    # The top row and the east column are unbroken corridors.
    assert all(maze.is_open((0, c), (0, c + 1)) for c in range(maze.cols - 1))
    assert all(maze.is_open((r, maze.cols - 1), (r + 1, maze.cols - 1)) for r in range(maze.rows - 1))


@pytest.mark.parametrize("seed", range(5))
def test_sidewinder_top_row_is_one_corridor_and_every_cell_reaches_it_going_north(seed):
    maze = generate_maze(12, 15, "sidewinder", seed=seed)
    assert all(maze.is_open((0, c), (0, c + 1)) for c in range(maze.cols - 1))
    for r in range(1, maze.rows):
        # Each horizontal run (maximal east-west corridor segment) has exactly one opening north.
        run_has_north = False
        for c in range(maze.cols):
            run_has_north |= maze.is_open((r, c), (r - 1, c))
            if c + 1 == maze.cols or not maze.is_open((r, c), (r, c + 1)):
                assert run_has_north, f"run ending at {(r, c)} has no passage north"
                run_has_north = False


def test_recursive_division_adds_walls_to_an_open_grid():
    _, events = run_steps("recursive_division", 20, 20, seed=2)
    kinds = Counter(step.kind for step in events)
    assert kinds[StepKind.WALL] > 0
    # Every carve happens up front (announcing the open field), before any wall goes up.
    first_wall = next(i for i, s in enumerate(events) if s.kind is StepKind.WALL)
    assert all(s.kind is not StepKind.CARVE for s in events[first_wall:])
    interior_walls = 2 * 20 * 20 - 20 - 20
    assert kinds[StepKind.CARVE] == interior_walls
    # Perfect maze: cells - 1 passages remain, so exactly that many walls were added back.
    assert kinds[StepKind.WALL] == interior_walls - (20 * 20 - 1)


def test_prim_and_wilson_emit_frontier_steps():
    for key in ("prim", "wilson", "eller"):
        _, events = run_steps(key, 10, 10, seed=4)
        assert any(step.kind is StepKind.FRONTIER for step in events), key


def test_disjoint_set_union_find():
    ds = DisjointSet(6)
    assert ds.union(0, 1)
    assert ds.union(2, 3)
    assert not ds.union(1, 0)
    assert ds.find(0) == ds.find(1) != ds.find(2)
    assert ds.union(1, 3)
    assert len({ds.find(i) for i in range(4)}) == 1
    assert ds.find(4) != ds.find(5)


def test_disjoint_set_handles_long_chains_without_recursion():
    n = 50_000
    ds = DisjointSet(n)
    for i in range(n - 1):
        ds.union(i, i + 1)
    assert len({ds.find(i) for i in range(0, n, 997)}) == 1
