"""Convenience API for running algorithms to completion."""

from __future__ import annotations

import random
import time
from collections.abc import Iterable
from dataclasses import dataclass

from maze_rescue.algorithms.registry import GENERATORS, SOLVERS
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import StepKind


def generate_maze(
    rows: int,
    cols: int,
    algorithm: str = "backtracker",
    *,
    seed: int | None = None,
    braid: float = 0.0,
) -> Maze:
    """Build a maze with the named generator, optionally adding loops (``braid`` 0..1)."""
    rng = random.Random(seed)
    maze = Maze(rows, cols)
    for _ in GENERATORS[algorithm].func(maze, rng):
        pass
    if braid:
        maze.braid(braid, rng)
    return maze


@dataclass(frozen=True)
class SolveResult:
    path: tuple[Cell, ...]
    visited: int
    """Number of cells expanded (VISIT events)."""
    steps: int
    """Total step events emitted."""
    seconds: float

    @property
    def found(self) -> bool:
        return bool(self.path)

    def cost(self, maze: Maze) -> int:
        """Total cost of the path, excluding the start cell."""
        return sum(maze.cost(c) for c in self.path[1:])


def solve(maze: Maze, start: Cell, goals: Iterable[Cell], algorithm: str = "bfs") -> SolveResult:
    """Run a solver to completion and collect stats."""
    goal_set = frozenset(goals)
    visited = count = 0
    path: tuple[Cell, ...] = ()
    t0 = time.perf_counter()
    for step in SOLVERS[algorithm].func(maze, start, goal_set):
        count += 1
        if step.kind is StepKind.VISIT:
            visited += len(step.cells)
        elif step.kind is StepKind.PATH:
            path = step.cells
    return SolveResult(path, visited, count, time.perf_counter() - t0)
