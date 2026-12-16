"""Bidirectional breadth-first search.

Two BFS waves run in lockstep: one forward from the start and one backward
from *all* goals at once (a multi-source BFS, so it finds whichever goal is
nearest). Each round expands one full layer of both waves, interleaving them
cell by cell so the visualiser shows both heads moving together. The search
stops when the waves touch.

Meeting condition: the first edge found between the two waves is not
necessarily on a shortest path, so every meeting edge found while expanding
the current layers is recorded and the cheapest ``d_fwd(u) + 1 + d_bwd(v)``
wins once both layers are finished. After round ``r`` every path of length
``<= 2r + 1`` has been detected, and every candidate is at most ``2r + 2``
long, so the minimum is a shortest path.

Guarantees: shortest path by step count on unweighted mazes (ignores cell
costs); complete.
Complexity: ``O(V + E)`` time and ``O(V)`` memory in the worst case. With
branching factor ``b`` and solution depth ``d`` each wave only reaches depth
``d/2``, roughly ``O(b^(d/2))`` cells instead of ``O(b^d)``, which pays off in
open, loopy mazes. In a perfect maze (a tree) the saving is smaller.
"""

from __future__ import annotations

from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.algorithms.solving._common import reconstruct
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_solver(
    "bidirectional",
    "Bidirectional BFS",
    "Searches from the start and the goals at the same time and meets in the middle; shortest path.",
    optimal=True,
)
def bidirectional(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    if start in goals:
        yield steps.frontier(start)
        yield steps.current(start)
        yield steps.visit(start)
        yield steps.path((start,))
        return

    sources = sorted(goals)  # deterministic order for the backward wave
    dist_f: dict[Cell, int] = {start: 0}
    parent_f: dict[Cell, Cell | None] = {start: None}
    dist_b: dict[Cell, int] = dict.fromkeys(sources, 0)
    parent_b: dict[Cell, Cell | None] = dict.fromkeys(sources)
    layer_f, layer_b = [start], sources
    yield steps.frontier(start, *sources)

    while layer_f and layer_b:
        # best = (length, forward-side cell, backward-side cell) of a meeting edge
        best: tuple[int, Cell, Cell] | None = None
        next_f: list[Cell] = []
        next_b: list[Cell] = []
        for i in range(max(len(layer_f), len(layer_b))):
            fcell = layer_f[i] if i < len(layer_f) else None
            bcell = layer_b[i] if i < len(layer_b) else None
            heads = tuple(c for c in (fcell, bcell) if c is not None)
            yield steps.current(*heads)
            yield steps.visit(*heads)
            new: list[Cell] = []

            if fcell is not None:
                for nxt in maze.passages(fcell):
                    if nxt in dist_b:
                        length = dist_f[fcell] + 1 + dist_b[nxt]
                        if best is None or length < best[0]:
                            best = (length, fcell, nxt)
                    if nxt not in dist_f:
                        dist_f[nxt] = dist_f[fcell] + 1
                        parent_f[nxt] = fcell
                        next_f.append(nxt)
                        new.append(nxt)

            if bcell is not None:
                for nxt in maze.passages(bcell):
                    if nxt in dist_f:
                        length = dist_f[nxt] + 1 + dist_b[bcell]
                        if best is None or length < best[0]:
                            best = (length, nxt, bcell)
                    if nxt not in dist_b:
                        dist_b[nxt] = dist_b[bcell] + 1
                        parent_b[nxt] = bcell
                        next_b.append(nxt)
                        if nxt not in new:
                            new.append(nxt)

            if new:
                yield steps.frontier(*new)

        if best is not None:
            _, meet_f, meet_b = best
            found = reconstruct(parent_f, meet_f)
            node: Cell | None = meet_b
            while node is not None:  # walk the backward tree down to its goal
                found.append(node)
                node = parent_b[node]
            yield steps.path(found)
            return
        layer_f, layer_b = next_f, next_b

    yield steps.path(())
