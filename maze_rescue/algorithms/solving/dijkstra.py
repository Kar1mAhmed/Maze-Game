"""Dijkstra's algorithm with a binary heap.

Dijkstra grows a region of cells whose cheapest cost from the start is known
for certain. It repeatedly pops the open cell with the smallest tentative cost
``g``, closes it, and relaxes its passages: entering neighbour ``n`` costs
``maze.cost(n)``. Because every cost is positive, a cell's ``g`` can never
improve after it is popped, so the first goal popped is reached by a
minimum-cost path. With all costs equal to 1 it expands cells in the same
rings as BFS.

Stale heap entries (pushed before a cheaper route was found) are skipped
lazily instead of using a decrease-key operation. A running counter breaks
cost ties so the expansion order is deterministic (first pushed, first popped).

Guarantees: optimal by total cell cost; complete (reports unreachable goals).
Complexity: ``O(E log V)`` time and ``O(V)`` memory for ``V`` cells and ``E``
passages (``E <= 2V`` on a grid, so ``O(V log V)``).
"""

from __future__ import annotations

import heapq
import itertools
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.algorithms.solving._common import reconstruct
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_solver(
    "dijkstra",
    "Dijkstra",
    "Always expands the cheapest known cell next; finds the lowest-cost path when cells have different costs.",
    optimal=True,
    weighted=True,
)
def dijkstra(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    counter = itertools.count()
    dist: dict[Cell, int] = {start: 0}
    parent: dict[Cell, Cell | None] = {start: None}
    closed: set[Cell] = set()
    heap: list[tuple[int, int, Cell]] = [(0, next(counter), start)]
    yield steps.frontier(start)

    while heap:
        g, _, cell = heapq.heappop(heap)
        if cell in closed or g > dist[cell]:
            continue  # stale entry superseded by a cheaper push
        closed.add(cell)
        yield steps.current(cell)
        yield steps.visit(cell)
        if cell in goals:
            yield steps.path(reconstruct(parent, cell))
            return
        new = []
        for nxt in maze.passages(cell):
            if nxt in closed:
                continue
            cand = g + maze.cost(nxt)
            old = dist.get(nxt)
            if old is None or cand < old:
                dist[nxt] = cand
                parent[nxt] = cell
                heapq.heappush(heap, (cand, next(counter), nxt))
                if old is None:
                    new.append(nxt)
        if new:
            yield steps.frontier(*new)

    yield steps.path(())
