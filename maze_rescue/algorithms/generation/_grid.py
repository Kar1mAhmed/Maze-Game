"""Small helpers shared by the generators (not an algorithm, so nothing is registered here)."""

from __future__ import annotations

from maze_rescue.core.maze import Cell, Maze


def neighbor_table(maze: Maze) -> list[list[Cell]]:
    """In-bounds orthogonal neighbours of every cell, indexed by ``row * cols + col`` (N, E, S, W order).

    Random-walk generators look neighbours up millions of times on large mazes;
    a precomputed table is several times faster than calling ``Maze.neighbors``.
    """
    return [maze.neighbors(cell) for cell in maze.cells()]
