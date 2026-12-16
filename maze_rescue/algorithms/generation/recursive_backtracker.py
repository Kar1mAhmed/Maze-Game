"""Recursive backtracker (randomised depth-first search).

Walks randomly, carving into unvisited neighbours, and backtracks when stuck.
Produces long, winding corridors with few dead ends. Implemented with an
explicit stack so it works on mazes of any size (no recursion limit).
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import Step


@register_generator(
    "backtracker",
    "Recursive Backtracker",
    "Randomised DFS: long winding corridors, few dead ends.",
)
def recursive_backtracker(maze: Maze, rng: random.Random) -> Iterator[Step]:
    start = (rng.randrange(maze.rows), rng.randrange(maze.cols))
    stack = [start]
    visited = {start}
    yield steps.visit(start)
    yield steps.current(start)

    while stack:
        cell = stack[-1]
        options = [n for n in maze.neighbors(cell) if n not in visited]
        if not options:
            stack.pop()
            if stack:
                yield steps.current(stack[-1])
            continue
        nxt = rng.choice(options)
        maze.carve(cell, nxt)
        visited.add(nxt)
        stack.append(nxt)
        yield steps.carve(cell, nxt)
        yield steps.visit(nxt)
        yield steps.current(nxt)
