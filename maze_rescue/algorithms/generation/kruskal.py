"""Randomised Kruskal's algorithm.

Treats every cell as its own set and every interior wall as an edge. The edges
are shuffled and processed in order: a wall is knocked down only if the cells on
either side belong to different sets, which are then merged. A union-find
(disjoint-set) structure with path compression and union by rank makes each
"same set?" query effectively constant time.

Visual character: passages appear all over the grid at once and slowly fuse
into one tree. The result has no directional bias, short corridors and lots of
dead ends, similar in texture to Prim's but without a visible origin.

Complexity: O(E * alpha(cells)) ~ O(cells) after an O(E) shuffle, where E is
about 2 * cells interior walls.
"""

from __future__ import annotations

import random
from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_generator
from maze_rescue.core import steps
from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step


class DisjointSet:
    """Union-find over ``0..size-1`` with path compression and union by rank."""

    __slots__ = ("parent", "rank")

    def __init__(self, size: int) -> None:
        self.parent = list(range(size))
        self.rank = [0] * size

    def find(self, x: int) -> int:
        parent = self.parent
        root = x
        while parent[root] != root:
            root = parent[root]
        # Path compression: point every node on the walked path straight at the root.
        while parent[x] != root:
            parent[x], x = root, parent[x]
        return root

    def union(self, a: int, b: int) -> bool:
        """Merge the sets containing ``a`` and ``b``; return False if they were already joined."""
        ra, rb = self.find(a), self.find(b)
        if ra == rb:
            return False
        rank = self.rank
        if rank[ra] < rank[rb]:
            ra, rb = rb, ra
        self.parent[rb] = ra
        if rank[ra] == rank[rb]:
            rank[ra] += 1
        return True


@register_generator(
    "kruskal",
    "Kruskal's Algorithm",
    "Knocks down random walls that join separate regions: many short dead ends.",
)
def kruskal(maze: Maze, rng: random.Random) -> Iterator[Step]:
    rows, cols = maze.rows, maze.cols
    if len(maze) == 1:
        yield steps.visit((0, 0))
        return

    edges: list[tuple[Cell, Cell]] = []
    for r in range(rows):
        for c in range(cols):
            if r + 1 < rows:
                edges.append(((r, c), (r + 1, c)))
            if c + 1 < cols:
                edges.append(((r, c), (r, c + 1)))
    rng.shuffle(edges)

    sets = DisjointSet(len(maze))
    touched = [False] * len(maze)
    remaining = len(maze) - 1  # a spanning tree has exactly cells - 1 passages

    for a, b in edges:
        yield steps.current(a, b)
        ia, ib = a[0] * cols + a[1], b[0] * cols + b[1]
        if not sets.union(ia, ib):
            continue
        maze.carve(a, b)
        yield steps.carve(a, b)
        joined = []
        for cell, i in ((a, ia), (b, ib)):
            if not touched[i]:
                touched[i] = True
                joined.append(cell)
        if joined:
            yield steps.visit(*joined)
        remaining -= 1
        if not remaining:
            break
