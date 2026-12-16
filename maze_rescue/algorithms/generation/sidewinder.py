"""Sidewinder algorithm.

Processes the grid row by row. The top row is one long corridor. In every other
row the algorithm builds a horizontal *run* of cells, carving east; at random
(and always at the east edge) it closes the run by carving north from one
randomly chosen cell of the run, then starts a new run.

Visual character: an unbroken corridor along the top edge and a strong
vertical bias - every cell can reach the top row by only moving north and
sideways, so solving from bottom to top is easy. Horizontal runs vary in length;
dead ends mostly point south.

Complexity: O(cells) time, O(cols) extra memory (the current run).
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_generator(
    "sidewinder",
    "Sidewinder",
    "Row by row: carve east in runs, then link each run north. Open top corridor.",
)
def sidewinder(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    for r in range(rows):
        run: list[Cell] = []
        for c in range(cols):
            cell = (r, c)
            run.append(cell)
            yield steps.current(cell)
            yield steps.frontier(cell)
            close_run = c + 1 == cols or (r > 0 and rng.random() < 0.5)
            if close_run:
                if r > 0:
                    member = rng.choice(run)
                    up = (r - 1, member[1])
                    maze.carve(member, up)
                    yield steps.carve(member, up)
                yield steps.visit(*run)
                run = []
            else:
                maze.carve(cell, (r, c + 1))
                yield steps.carve(cell, (r, c + 1))
