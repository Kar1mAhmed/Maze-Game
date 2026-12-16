"""Aldous-Broder algorithm.

A single random walker wanders the grid, moving to a uniformly random neighbour
each step. Whenever it enters a cell it has never visited, the wall it just
crossed is removed. The walk ends once every cell has been visited.

Visual character: produces a *uniform spanning tree* - every possible perfect
maze is equally likely - so there is no directional bias and no visible origin.
The walker spends a long time re-treading finished territory, which makes the
animation slow to finish but fun to watch.

Complexity: expected O(cover time) of a random walk on the grid, roughly
O(cells * log(cells)^2) steps; O(cells) memory.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.generation._grid import neighbor_table
from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import Step, StepKind


@register_generator(
    "aldous_broder",
    "Aldous-Broder",
    "A random walker carves only into unseen cells: unbiased but slow to finish.",
)
def aldous_broder(maze: Maze, rng: random.Random) -> Iterator[Step]:
    cols = maze.cols
    table = neighbor_table(maze)
    visited = [False] * len(maze)
    remaining = len(maze) - 1

    cell = (rng.randrange(maze.rows), rng.randrange(cols))
    visited[cell[0] * cols + cell[1]] = True
    yield steps.visit(cell)
    yield steps.current(cell)

    # Hot loop: may run ~10^6 times on a 100x100 maze, so bind everything locally.
    rand = rng.random
    current_kind = StepKind.CURRENT
    carve = maze.carve
    while remaining:
        options = table[cell[0] * cols + cell[1]]
        nxt = options[int(rand() * len(options))]
        i = nxt[0] * cols + nxt[1]
        if not visited[i]:
            visited[i] = True
            remaining -= 1
            carve(cell, nxt)
            yield steps.carve(cell, nxt)
            yield steps.visit(nxt)
        cell = nxt
        yield Step(current_kind, (cell,))
