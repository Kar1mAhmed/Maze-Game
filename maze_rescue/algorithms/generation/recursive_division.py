"""Recursive Division.

The only *wall-adding* generator: start from an open field (every interior wall
removed) and repeatedly split a rectangular region in two with a straight wall
that has a single gap. The two halves are then divided the same way until every
region is one cell wide or tall. Implemented with an explicit stack of regions
instead of recursion, so it handles mazes of any size.

Visual character: long straight walls and a clearly rectangular, "office
floor-plan" look with visible hierarchy of rooms. Corridors are straight; dead
ends cluster in the small final regions. Regions are split across their longer
side, which keeps rooms roughly square.

Complexity: O(cells * log(cells)) wall steps for roughly square mazes (each
level of division touches every cell once); O(log(cells)) stack depth on
average, O(cells) worst case.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import Step


@register_generator(
    "recursive_division",
    "Recursive Division",
    "Splits open space with walls that each have one gap: straight, boxy rooms.",
)
def recursive_division(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    maze.open_all()
    # Announce the open field so a step-by-step visualiser starting from a closed
    # grid ends up in the same state as the maze itself.
    for r in range(rows):
        for c in range(cols):
            if r + 1 < rows:
                yield steps.carve((r, c), (r + 1, c))
            if c + 1 < cols:
                yield steps.carve((r, c), (r, c + 1))

    stack = [(0, 0, rows, cols)]  # (top, left, height, width)
    while stack:
        top, left, height, width = stack.pop()
        if height < 2 or width < 2:
            # A 1-wide strip is already a simple corridor: nothing left to divide.
            yield steps.visit(*((r, c) for r in range(top, top + height) for c in range(left, left + width)))
            continue

        horizontal = height > width if height != width else rng.random() < 0.5
        if horizontal:
            split = rng.randrange(1, height)  # wall between rows top+split-1 and top+split
            gap = left + rng.randrange(width)
            above, below = top + split - 1, top + split
            yield steps.current((above, gap), (below, gap))
            for c in range(left, left + width):
                if c != gap:
                    maze.build_wall((above, c), (below, c))
                    yield steps.wall((above, c), (below, c))
            stack.append((top + split, left, height - split, width))
            stack.append((top, left, split, width))
        else:
            split = rng.randrange(1, width)  # wall between cols left+split-1 and left+split
            gap = top + rng.randrange(height)
            west, east = left + split - 1, left + split
            yield steps.current((gap, west), (gap, east))
            for r in range(top, top + height):
                if r != gap:
                    maze.build_wall((r, west), (r, east))
                    yield steps.wall((r, west), (r, east))
            stack.append((top, left + split, height, width - split))
            stack.append((top, left, height, split))
