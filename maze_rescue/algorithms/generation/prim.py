"""Randomised Prim's algorithm.

Grows a single tree outwards from a random cell. Every unvisited cell touching
the tree sits in a *frontier* list; each iteration picks a random frontier cell
and connects it to a random neighbour that is already in the maze.

Visual character: the maze spreads like a blob from the seed cell. Corridors are
short and highly branched, with many dead ends and an obvious "radial" texture
around the start - the opposite of the recursive backtracker.

Complexity: O(cells) time and memory (frontier removal is O(1) via swap-and-pop).
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.generation._grid import neighbor_table
from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import Step


@register_generator(
    "prim",
    "Prim's Algorithm",
    "Grows from a seed by joining random frontier cells: short, bushy corridors.",
)
def prim(maze: Maze, rng: random.Random) -> Iterator[Step]:
    cols = maze.cols
    table = neighbor_table(maze)
    in_maze = [False] * len(maze)
    in_frontier = [False] * len(maze)
    frontier: list[tuple[int, int]] = []

    def expand(cell: tuple[int, int]) -> list[tuple[int, int]]:
        """Add the unseen neighbours of ``cell`` to the frontier and return them."""
        added = []
        for n in table[cell[0] * cols + cell[1]]:
            i = n[0] * cols + n[1]
            if not in_maze[i] and not in_frontier[i]:
                in_frontier[i] = True
                added.append(n)
        frontier.extend(added)
        return added

    start = (rng.randrange(maze.rows), rng.randrange(cols))
    in_maze[start[0] * cols + start[1]] = True
    yield steps.visit(start)
    yield steps.current(start)
    added = expand(start)
    if added:
        yield steps.frontier(*added)

    while frontier:
        # Swap-and-pop removal of a random element keeps each iteration O(1).
        k = rng.randrange(len(frontier))
        cell = frontier[k]
        frontier[k] = frontier[-1]
        frontier.pop()

        anchors = [n for n in table[cell[0] * cols + cell[1]] if in_maze[n[0] * cols + n[1]]]
        anchor = rng.choice(anchors)
        maze.carve(anchor, cell)
        in_maze[cell[0] * cols + cell[1]] = True
        yield steps.current(cell)
        yield steps.carve(anchor, cell)
        yield steps.visit(cell)
        added = expand(cell)
        if added:
            yield steps.frontier(*added)
