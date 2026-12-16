"""Wilson's algorithm (loop-erased random walks).

Starts with one random cell in the maze. Then, from each cell not yet in the
maze, performs a random walk until it hits the maze; whenever the walk crosses
its own path, the loop is erased. The resulting loop-free path is carved into
the maze in one go. Repeat until every cell is part of the maze.

Visual character: like Aldous-Broder it samples a *uniform spanning tree*
(every perfect maze equally likely, no bias), but it finishes much faster: the
first walk is slow while the maze is tiny, then later walks snap in quickly.
The animation shows the wandering walk (frontier) collapsing into a path.

Complexity: expected O(mean hitting time) of a random walk, roughly
O(cells * log(cells)) on a grid; O(cells) memory.
"""

from __future__ import annotations

import itertools
import random
from collections.abc import Iterator

from maze_rescue.algorithms.generation._grid import neighbor_table
from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step, StepKind


@register_generator(
    "wilson",
    "Wilson's Algorithm",
    "Loop-erased random walks: unbiased mazes, faster than Aldous-Broder.",
)
def wilson(maze: Maze, rng: random.Random) -> Iterator[Step]:
    cols = maze.cols
    table = neighbor_table(maze)
    in_maze = [False] * len(maze)
    position = [-1] * len(maze)  # index of each cell in the current walk, -1 if absent

    order = list(maze.cells())
    rng.shuffle(order)
    root = order[0]
    in_maze[root[0] * cols + root[1]] = True
    yield steps.visit(root)

    rand = rng.random
    current_kind, frontier_kind = StepKind.CURRENT, StepKind.FRONTIER
    for start in order:
        si = start[0] * cols + start[1]
        if in_maze[si]:
            continue

        walk: list[Cell] = [start]
        position[si] = 0
        yield Step(frontier_kind, (start,))
        yield Step(current_kind, (start,))
        cell = start
        while True:
            options = table[cell[0] * cols + cell[1]]
            cell = options[int(rand() * len(options))]
            i = cell[0] * cols + cell[1]
            yield Step(current_kind, (cell,))
            if in_maze[i]:
                break
            k = position[i]
            if k >= 0:
                # The walk crossed itself: erase the loop back to the first visit.
                for erased in walk[k + 1 :]:
                    position[erased[0] * cols + erased[1]] = -1
                del walk[k + 1 :]
            else:
                position[i] = len(walk)
                walk.append(cell)
                yield Step(frontier_kind, (cell,))

        walk.append(cell)  # the cell where the walk joined the maze
        for a, b in itertools.pairwise(walk):
            maze.carve(a, b)
            yield steps.carve(a, b)
        new = walk[:-1]
        for c in new:
            i = c[0] * cols + c[1]
            in_maze[i] = True
            position[i] = -1
        yield steps.visit(*new)
