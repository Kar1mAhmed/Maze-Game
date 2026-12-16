"""Seeded randomized property tests: every solver against an independent reference.

Covers perfect, braided and randomly walled (possibly disconnected) mazes, random cell
costs and 1-5 goals, so edge cases outside the hand-written tests get exercised too.
"""

from __future__ import annotations

import heapq
import random

import pytest

from maze_rescue.algorithms import SOLVERS, generate_maze, solve
from maze_rescue.core.maze import Cell, Maze
from tests.helpers import assert_valid_path

CASES = 400


def reference(maze: Maze, start: Cell, goals: set[Cell], weighted: bool) -> int | None:
    """Dijkstra (or BFS when unweighted): cheapest cost / fewest steps to any goal, None if unreachable."""
    best = {start: 0}
    heap = [(0, start)]
    while heap:
        d, cell = heapq.heappop(heap)
        if d > best[cell]:
            continue
        if cell in goals:
            return d
        for n in maze.passages(cell):
            nd = d + (maze.cost(n) if weighted else 1)
            if nd < best.get(n, nd + 1):
                best[n] = nd
                heapq.heappush(heap, (nd, n))
    return None


def random_case(rng: random.Random) -> tuple[Maze, Cell, set[Cell]]:
    rows, cols = rng.randint(1, 12), rng.randint(1, 12)
    kind = rng.choice(["perfect", "braided", "random"])
    if kind == "random":
        maze = Maze(rows, cols)
        for cell in maze.cells():
            for n in maze.neighbors(cell):
                if rng.random() < 0.55:
                    maze.carve(cell, n)
    else:
        maze = generate_maze(
            rows, cols, "backtracker", seed=rng.randrange(10**9), braid=0.7 if kind == "braided" else 0.0
        )
    if rng.random() < 0.5:
        for cell in maze.cells():
            maze.set_cost(cell, rng.randint(1, 20))
    cells = list(maze.cells())
    start = rng.choice(cells)
    goals = set(rng.sample(cells, min(len(cells), rng.randint(1, 5))))
    return maze, start, goals


@pytest.mark.parametrize("key", sorted(SOLVERS))
def test_solver_matches_reference_on_random_mazes(key):
    info = SOLVERS[key]
    rng = random.Random(f"fuzz-{key}")
    for _ in range(CASES):
        maze, start, goals = random_case(rng)
        result = solve(maze, start, goals, key)
        expected_steps = reference(maze, start, goals, weighted=False)
        if expected_steps is None:
            assert not result.found, "found a path to an unreachable goal"
            continue
        if not result.found:
            # Only the wall follower may legitimately miss a reachable goal (loop islands).
            assert key == "wall_follower", f"{key} missed a reachable goal"
            continue
        assert_valid_path(maze, result.path, start, goals)
        if info.optimal and info.weighted:
            assert result.cost(maze) == reference(maze, start, goals, weighted=True)
        elif info.optimal:
            assert len(result.path) - 1 == expected_steps


@pytest.mark.parametrize("key", sorted(SOLVERS))
def test_no_goals_yields_empty_path(key):
    maze = generate_maze(4, 4, seed=0)
    assert solve(maze, (0, 0), [], key).path == ()
