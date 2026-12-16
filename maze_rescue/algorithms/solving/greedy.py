"""Greedy Best-First Search.

Greedy best-first always expands the open cell that *looks* closest to a goal,
ordering the frontier purely by the heuristic ``h`` (Manhattan distance to the
nearest goal) and ignoring the cost already paid. Each cell is pushed at most
once, the first time it is discovered, and never reopened.

That makes it very fast when the straight line towards the goal is open, but
it is easily lured into dead ends that point at the goal, and the path it
returns can be much longer (or costlier) than the best one.

Guarantees: complete on a finite maze (reports unreachable goals); **not**
optimal; ignores cell costs.
Complexity: ``O(V log V)`` time and ``O(V)`` memory in the worst case.
"""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.algorithms.solving._common import nearest_goal_distance, reconstruct
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_solver(
    "greedy",
    "Greedy Best-First",
    "Rushes towards whichever open cell looks closest to the goal; quick but not shortest.",
)
def greedy(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    if not goals:  # nothing to aim for: the heuristic is undefined, and there is no path
        yield steps.path(())
        return
    counter = itertools.count()
    parent: dict[Cell, Cell | None] = {start: None}
    heap: list[tuple[int, int, Cell]] = [(nearest_goal_distance(start, goals), next(counter), start)]
    yield steps.frontier(start)

    while heap:
        _, _, cell = heapq.heappop(heap)
        yield steps.current(cell)
        yield steps.visit(cell)
        if cell in goals:
            yield steps.path(reconstruct(parent, cell))
            return
        new = []
        for nxt in maze.passages(cell):
            if nxt not in parent:
                parent[nxt] = cell
                heapq.heappush(heap, (nearest_goal_distance(nxt, goals), next(counter), nxt))
                new.append(nxt)
        if new:
            yield steps.frontier(*new)

    yield steps.path(())
