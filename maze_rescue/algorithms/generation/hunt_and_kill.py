"""Hunt-and-Kill algorithm.

*Kill* phase: from the current cell, random-walk into unvisited neighbours,
carving as it goes, until it reaches a cell with no unvisited neighbours.
*Hunt* phase: scan the grid row by row for the first unvisited cell that borders
the maze, connect it to a random visited neighbour, and resume the walk there.

Visual character: very similar to the recursive backtracker - long, twisty
corridors and relatively few dead ends - but it needs no stack. The hunt scan
shows up as a sweeping row highlight and tends to leave slightly more
straight-ish passages near the top of the maze.

Complexity: O(cells) for the walks; the hunts are O(rows * cols) in the worst
case each, but rows that are fully visited are skipped, so in practice it runs
in close to linear time. O(cells) memory.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.generation._grid import neighbor_table
from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_generator(
    "hunt_and_kill",
    "Hunt-and-Kill",
    "Random walk until stuck, then hunt row by row for a new start: long corridors.",
)
def hunt_and_kill(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    table = neighbor_table(maze)
    visited = [False] * len(maze)
    unvisited_in_row = [cols] * rows
    first_open_row = 0  # every row above this one is completely visited

    def mark(cell: Cell) -> None:
        visited[cell[0] * cols + cell[1]] = True
        unvisited_in_row[cell[0]] -= 1

    cell = (rng.randrange(rows), rng.randrange(cols))
    mark(cell)
    yield steps.visit(cell)
    yield steps.current(cell)

    while True:
        # Kill: walk into random unvisited neighbours.
        options = [n for n in table[cell[0] * cols + cell[1]] if not visited[n[0] * cols + n[1]]]
        if options:
            nxt = rng.choice(options)
            maze.carve(cell, nxt)
            mark(nxt)
            yield steps.carve(cell, nxt)
            yield steps.visit(nxt)
            yield steps.current(nxt)
            cell = nxt
            continue

        # Hunt: first unvisited cell (row-major) that touches the maze.
        while first_open_row < rows and not unvisited_in_row[first_open_row]:
            first_open_row += 1
        if first_open_row == rows:
            return
        found: Cell | None = None
        anchors: list[Cell] = []
        for r in range(first_open_row, rows):
            if not unvisited_in_row[r]:
                continue
            yield steps.current(*((r, c) for c in range(cols)))  # the scan line
            for c in range(cols):
                if visited[r * cols + c]:
                    continue
                anchors = [n for n in table[r * cols + c] if visited[n[0] * cols + n[1]]]
                if anchors:
                    found = (r, c)
                    break
            if found:
                break
        assert found is not None  # a connected grid always has an unvisited cell bordering the maze
        anchor = rng.choice(anchors)
        maze.carve(anchor, found)
        mark(found)
        cell = found
        yield steps.carve(anchor, found)
        yield steps.visit(found)
        yield steps.current(found)
