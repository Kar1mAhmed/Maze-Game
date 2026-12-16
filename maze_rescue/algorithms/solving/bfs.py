"""Breadth-first search."""

from __future__ import annotations

from collections import deque
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.algorithms.solving._common import reconstruct
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_solver(
    "bfs",
    "Breadth-First Search",
    "Expands in rings around the start; shortest path when every move costs the same.",
    optimal=True,
)
def bfs(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    parent: dict[Cell, Cell | None] = {start: None}
    queue = deque([start])
    yield steps.frontier(start)

    while queue:
        cell = queue.popleft()
        yield steps.current(cell)
        yield steps.visit(cell)
        if cell in goals:
            yield steps.path(reconstruct(parent, cell))
            return
        new = []
        for nxt in maze.passages(cell):
            if nxt not in parent:
                parent[nxt] = cell
                queue.append(nxt)
                new.append(nxt)
        if new:
            yield steps.frontier(*new)

    yield steps.path(())
