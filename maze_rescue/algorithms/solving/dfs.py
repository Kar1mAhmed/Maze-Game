"""Depth-first search (iterative)."""

from __future__ import annotations

from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.algorithms.solving._common import reconstruct
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


@register_solver(
    "dfs",
    "Depth-First Search",
    "Follows one corridor as deep as it can before backtracking; fast but not shortest.",
)
def dfs(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    parent: dict[Cell, Cell | None] = {}
    stack: list[tuple[Cell, Cell | None]] = [(start, None)]
    yield steps.frontier(start)

    while stack:
        cell, came_from = stack.pop()
        if cell in parent:
            continue
        parent[cell] = came_from
        yield steps.current(cell)
        yield steps.visit(cell)
        if cell in goals:
            yield steps.path(reconstruct(parent, cell))
            return
        # Reverse so the first passage (N, E, S, W order) is explored first.
        new = [n for n in reversed(maze.passages(cell)) if n not in parent]
        stack.extend((n, cell) for n in new)
        if new:
            yield steps.frontier(*new)

    yield steps.path(())
