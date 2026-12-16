"""Binary Tree algorithm (north/east bias).

Visits every cell once and carves a passage either north or east, chosen at
random (only one option exists along the top row and east column; the
north-east corner carves nothing). Each cell therefore has exactly one link
"towards" the north-east corner, forming a binary tree rooted there.

Visual character: the most biased of all classic generators. The top row and
the east column are single unbroken corridors, and paths run diagonally towards
the north-east corner, so solving from the south-west is trivial. Many short
dead ends point south and west.

Complexity: O(cells) time, O(1) extra memory - it needs no state at all.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_generator(
    "binary_tree",
    "Binary Tree",
    "Each cell links north or east: fast, with a strong diagonal bias.",
)
def binary_tree(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    for r in range(rows):
        for c in range(cols):
            cell = (r, c)
            yield steps.current(cell)
            options: list[Cell] = []
            if r > 0:
                options.append((r - 1, c))
            if c + 1 < cols:
                options.append((r, c + 1))
            if options:
                nxt = rng.choice(options)
                maze.carve(cell, nxt)
                yield steps.carve(cell, nxt)
            yield steps.visit(cell)
