"""A* search with a Manhattan-distance heuristic.

A* is Dijkstra steered towards the goal: open cells are ordered by
``f = g + h`` where ``g`` is the cheapest known cost from the start and ``h``
is the Manhattan distance to the *nearest* goal. Every move enters an
orthogonal neighbour whose cost is at least 1, so ``h`` never overestimates
the remaining cost (admissible) and changes by at most 1 per move while the
move costs at least 1 (consistent). Consistency means a closed cell is never
reopened, so the first goal popped is optimal.

Ties on ``f`` are broken in favour of the larger ``g`` (the cell closer to a
goal), then by insertion order via a counter. Among equally promising cells
this dives towards the goal instead of fanning out, which typically expands
far fewer cells than Dijkstra in open areas.

Guarantees: optimal by total cell cost; complete.
Complexity: ``O(E log V)`` time and ``O(V)`` memory in the worst case (no
better than Dijkstra), usually much less work with a well-informed heuristic.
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
    "astar",
    "A* Search",
    "Dijkstra guided by distance-to-goal; optimal and usually explores far fewer cells.",
    optimal=True,
    weighted=True,
)
def astar(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    if not goals:  # nothing to aim for: the heuristic is undefined, and there is no path
        yield steps.path(())
        return
    counter = itertools.count()
    dist: dict[Cell, int] = {start: 0}
    parent: dict[Cell, Cell | None] = {start: None}
    closed: set[Cell] = set()
    # (f, -g, tie counter, cell): lowest f first, then deepest g, then FIFO.
    heap: list[tuple[int, int, int, Cell]] = [(nearest_goal_distance(start, goals), 0, next(counter), start)]
    yield steps.frontier(start)

    while heap:
        _, neg_g, _, cell = heapq.heappop(heap)
        g = -neg_g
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
                f = cand + nearest_goal_distance(nxt, goals)
                heapq.heappush(heap, (f, -cand, next(counter), nxt))
                if old is None:
                    new.append(nxt)
        if new:
            yield steps.frontier(*new)

    yield steps.path(())
