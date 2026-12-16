"""Helpers shared by solvers."""

from __future__ import annotations

from maze_rescue.core.maze import Cell


def reconstruct(parent: dict[Cell, Cell | None], end: Cell) -> list[Cell]:
    """Follow ``parent`` links back from ``end`` and return the start->end path."""
    out: list[Cell] = []
    node: Cell | None = end
    while node is not None:
        out.append(node)
        node = parent[node]
    out.reverse()
    return out


def manhattan(a: Cell, b: Cell) -> int:
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def nearest_goal_distance(cell: Cell, goals: frozenset[Cell]) -> int:
    """Admissible heuristic for multiple goals: distance to the closest one."""
    return min(manhattan(cell, g) for g in goals)
