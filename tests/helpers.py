"""Shared assertions for maze/solver tests."""

from __future__ import annotations

import itertools
from collections import deque

from maze_rescue.core.maze import Cell, Maze


def reachable(maze: Maze, start: Cell = (0, 0)) -> set[Cell]:
    seen = {start}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        for n in maze.passages(cell):
            if n not in seen:
                seen.add(n)
                queue.append(n)
    return seen


def assert_perfect(maze: Maze) -> None:
    """Connected and acyclic: every cell reachable, exactly cells-1 passages."""
    assert len(reachable(maze)) == len(maze), "maze is not fully connected"
    assert maze.edge_count() == len(maze) - 1, "maze contains loops"


def assert_valid_path(maze: Maze, path: tuple[Cell, ...], start: Cell, goals: set[Cell]) -> None:
    assert path, "expected a path"
    assert path[0] == start
    assert path[-1] in goals
    assert len(set(path)) == len(path), "path revisits a cell"
    for a, b in itertools.pairwise(path):
        assert maze.is_open(a, b), f"path crosses a wall between {a} and {b}"


def shortest_length(maze: Maze, start: Cell, goals: set[Cell]) -> int:
    """Reference BFS, independent of the code under test."""
    dist = {start: 0}
    queue = deque([start])
    while queue:
        cell = queue.popleft()
        if cell in goals:
            return dist[cell] + 1
        for n in maze.passages(cell):
            if n not in dist:
                dist[n] = dist[cell] + 1
                queue.append(n)
    return 0
