"""Eller's algorithm.

Builds the maze one row at a time while remembering only the current row. Each
cell carries a set label meaning "these cells are already connected (through
rows above)". For each row:

1. cells without a label get a fresh set of their own;
2. adjacent cells in different sets are randomly joined (and their sets merged);
3. every set extends downwards through at least one randomly chosen cell, so no
   region is cut off; cells below that are not reached start new sets.

On the last row every pair of adjacent cells in different sets is joined, which
ties all regions together into one perfect maze.

Visual character: no strong directional bias, medium-length horizontal runs and
a fairly even spread of dead ends. Because it only needs one row of state it can
generate arbitrarily tall (even infinite) mazes.

Complexity: O(cells) row operations plus set relabelling within a row, which is
O(cols) per merge (O(rows * cols^2) worst case; tiny in practice). O(cols)
memory beyond the maze itself.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import Step


@register_generator(
    "eller",
    "Eller's Algorithm",
    "Builds the maze one row at a time, tracking which cells are already linked.",
)
def eller(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    labels: list[int | None] = [None] * cols
    next_label = 0

    for r in range(rows):
        last_row = r == rows - 1
        for c in range(cols):
            if labels[c] is None:
                labels[c] = next_label
                next_label += 1
        row_cells = [(r, c) for c in range(cols)]
        yield steps.frontier(*row_cells)

        # 1. Randomly join horizontally adjacent cells from different sets.
        for c in range(cols):
            yield steps.current((r, c))
            if c + 1 == cols or labels[c] == labels[c + 1]:
                continue
            if last_row or rng.random() < 0.5:
                maze.carve((r, c), (r, c + 1))
                yield steps.carve((r, c), (r, c + 1))
                old, new = labels[c + 1], labels[c]
                labels = [new if label == old else label for label in labels]

        if last_row:
            yield steps.visit(*row_cells)
            break

        # 2. Every set drops at least one passage to the next row. Group cells by
        #    label in column order (a dict keeps insertion order => deterministic).
        members: dict[int, list[int]] = {}
        for c, label in enumerate(labels):
            members.setdefault(label, []).append(c)  # type: ignore[arg-type]
        below: list[int | None] = [None] * cols
        for label, group in members.items():
            down = [c for c in group if rng.random() < 0.5] or [rng.choice(group)]
            for c in down:
                maze.carve((r, c), (r + 1, c))
                yield steps.carve((r, c), (r + 1, c))
                below[c] = label
        yield steps.visit(*row_cells)
        labels = below
