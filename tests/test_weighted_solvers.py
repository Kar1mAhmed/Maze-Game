"""Cost-aware checks for the weighted solvers plus edge cases of the other path finders."""

from __future__ import annotations

import heapq
import random

import pytest

from maze_rescue.algorithms import generate_maze, solve
from maze_rescue.core.maze import Cell, Maze
from tests.helpers import assert_valid_path, shortest_length


def reference_cost(maze: Maze, start: Cell, goals: set[Cell]) -> int | None:
    """Plain Dijkstra over entry costs, independent of the code under test."""
    best = {start: 0}
    heap = [(0, start)]
    while heap:
        d, cell = heapq.heappop(heap)
        if d > best[cell]:
            continue
        if cell in goals:
            return d
        for n in maze.passages(cell):
            nd = d + maze.cost(n)
            if nd < best.get(n, float("inf")):
                best[n] = nd
                heapq.heappush(heap, (nd, n))
    return None


def weighted_maze(seed: int, rows: int = 20, cols: int = 25, braid: float = 0.7) -> Maze:
    maze = generate_maze(rows, cols, seed=seed, braid=braid)
    rng = random.Random(seed)
    for cell in maze.cells():
        maze.set_cost(cell, rng.choice((1, 1, 1, 2, 3, 5, 9)))
    return maze


@pytest.mark.parametrize("key", ["dijkstra", "astar"])
@pytest.mark.parametrize("seed", range(8))
def test_weighted_solvers_find_cheapest_path(key, seed):
    maze = weighted_maze(seed)
    start = (0, 0)
    goals = {(maze.rows - 1, maze.cols - 1), (maze.rows // 2, maze.cols // 2)} if seed % 2 else {(19, 24)}
    result = solve(maze, start, goals, key)
    assert_valid_path(maze, result.path, start, goals)
    assert result.cost(maze) == reference_cost(maze, start, goals)


@pytest.mark.parametrize("key", ["dijkstra", "astar"])
def test_weighted_solvers_prefer_cheap_detour(key):
    # Open 3x3 room; the straight route along the top row is expensive.
    maze = Maze(3, 3)
    maze.open_all()
    maze.set_cost((0, 1), 50)
    result = solve(maze, (0, 0), [(0, 2)], key)
    assert (0, 1) not in result.path
    assert result.cost(maze) == reference_cost(maze, (0, 0), {(0, 2)}) == 4


def test_astar_visits_no_more_cells_than_dijkstra():
    maze = Maze(40, 40)
    maze.open_all()
    start, goal = (0, 0), (39, 39)
    dij = solve(maze, start, [goal], "dijkstra")
    ast = solve(maze, start, [goal], "astar")
    assert ast.cost(maze) == dij.cost(maze)
    assert ast.visited <= dij.visited
    assert ast.visited < dij.visited // 4  # the heuristic actually helps


@pytest.mark.parametrize("key", ["greedy", "wall_follower"])
@pytest.mark.parametrize("seed", range(4))
def test_non_optimal_solvers_return_valid_paths_on_weighted_mazes(key, seed):
    maze = weighted_maze(seed, braid=0.0)  # perfect maze: wall follower is guaranteed to succeed
    goal = (maze.rows - 1, maze.cols - 1)
    result = solve(maze, (0, 0), [goal], key)
    assert_valid_path(maze, result.path, (0, 0), {goal})
    assert result.cost(maze) >= reference_cost(maze, (0, 0), {goal})


def test_greedy_valid_on_braided_weighted_maze():
    maze = weighted_maze(3)
    goal = (maze.rows - 1, maze.cols - 1)
    result = solve(maze, (0, 0), [goal], "greedy")
    assert_valid_path(maze, result.path, (0, 0), {goal})


@pytest.mark.parametrize("seed", range(30))
def test_bidirectional_matches_bfs_with_multiple_goals(seed):
    rng = random.Random(seed)
    rows, cols = rng.randint(2, 25), rng.randint(2, 25)
    maze = generate_maze(rows, cols, seed=seed, braid=rng.choice((0.0, 0.3, 1.0)))
    cells = list(maze.cells())
    start = rng.choice(cells)
    goals = set(rng.sample(cells, rng.randint(1, 4)))
    result = solve(maze, start, goals, "bidirectional")
    assert len(result.path) == shortest_length(maze, start, goals)
    if result.path:
        assert_valid_path(maze, result.path, start, goals)


def test_bidirectional_picks_nearest_of_several_goals():
    maze = Maze(1, 10)
    maze.open_all()
    result = solve(maze, (0, 4), [(0, 0), (0, 9), (0, 6)], "bidirectional")
    assert result.path == ((0, 4), (0, 5), (0, 6))


def test_bidirectional_ignores_unreachable_goal_among_several():
    maze = generate_maze(10, 10, seed=4, braid=0.5)
    for n in maze.passages((9, 9)):
        maze.build_wall((9, 9), n)
    goals = {(9, 9), (0, 9)}
    result = solve(maze, (0, 0), goals, "bidirectional")
    assert_valid_path(maze, result.path, (0, 0), {(0, 9)})
    assert len(result.path) == shortest_length(maze, (0, 0), goals)


def test_wall_follower_terminates_on_unreachable_goal_in_braided_maze():
    maze = generate_maze(15, 15, seed=7, braid=1.0)
    goal = (7, 7)
    for n in maze.passages(goal):
        maze.build_wall(goal, n)
    result = solve(maze, (0, 0), [goal], "wall_follower")
    assert result.path == ()
    assert result.visited >= 1


def test_wall_follower_gives_up_on_island_goal():
    # The walker circles a 3x3 ring forever; the sealed centre goal can never be reached.
    maze = Maze(3, 3)
    ring = [(0, 0), (0, 1), (0, 2), (1, 2), (2, 2), (2, 1), (2, 0), (1, 0)]
    for a, b in zip(ring, ring[1:] + ring[:1], strict=True):
        maze.carve(a, b)
    result = solve(maze, (0, 0), [(1, 1)], "wall_follower")
    assert result.path == ()


def test_wall_follower_path_is_loop_erased():
    maze = generate_maze(30, 30, seed=11)
    result = solve(maze, (0, 0), [(29, 29)], "wall_follower")
    assert_valid_path(maze, result.path, (0, 0), {(29, 29)})
    # In a perfect maze the loop-erased walk is the unique, hence shortest, path.
    assert len(result.path) == shortest_length(maze, (0, 0), {(29, 29)})
