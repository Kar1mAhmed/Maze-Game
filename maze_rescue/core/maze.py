"""Grid maze model.

The maze is a ``rows x cols`` grid of cells addressed as ``(row, col)``,
0-indexed from the top-left. Each cell stores a bitmask of the directions in
which it has an open passage. Walls are always kept symmetric: carving
``a -> b`` also opens ``b -> a``.

This module has no pygame dependency so it can be unit-tested and reused by
both the game and the Algorithm Lab.
"""

from __future__ import annotations

import random
from collections.abc import Iterator
from enum import IntFlag

Cell = tuple[int, int]


class Direction(IntFlag):
    N = 1
    S = 2
    E = 4
    W = 8


DELTAS: dict[Direction, Cell] = {
    Direction.N: (-1, 0),
    Direction.S: (1, 0),
    Direction.E: (0, 1),
    Direction.W: (0, -1),
}

OPPOSITE: dict[Direction, Direction] = {
    Direction.N: Direction.S,
    Direction.S: Direction.N,
    Direction.E: Direction.W,
    Direction.W: Direction.E,
}

ALL_DIRECTIONS: tuple[Direction, ...] = (Direction.N, Direction.E, Direction.S, Direction.W)


class Maze:
    """A rectangular maze with symmetric walls and optional per-cell costs."""

    __slots__ = ("_cost", "_open", "cols", "rows")

    def __init__(self, rows: int, cols: int) -> None:
        if rows < 1 or cols < 1:
            raise ValueError(f"maze must be at least 1x1, got {rows}x{cols}")
        self.rows = rows
        self.cols = cols
        self._open = [0] * (rows * cols)
        self._cost = [1] * (rows * cols)

    # ------------------------------------------------------------------ cells
    def __len__(self) -> int:
        return self.rows * self.cols

    def __repr__(self) -> str:
        return f"Maze(rows={self.rows}, cols={self.cols})"

    def _index(self, cell: Cell) -> int:
        row, col = cell
        if not (0 <= row < self.rows and 0 <= col < self.cols):
            raise IndexError(f"cell {cell} is outside a {self.rows}x{self.cols} maze")
        return row * self.cols + col

    def in_bounds(self, cell: Cell) -> bool:
        row, col = cell
        return 0 <= row < self.rows and 0 <= col < self.cols

    def cells(self) -> Iterator[Cell]:
        for row in range(self.rows):
            for col in range(self.cols):
                yield (row, col)

    def neighbors(self, cell: Cell) -> list[Cell]:
        """All in-bounds orthogonal neighbours, ignoring walls (N, E, S, W order)."""
        row, col = cell
        out = []
        for d in ALL_DIRECTIONS:
            dr, dc = DELTAS[d]
            n = (row + dr, col + dc)
            if self.in_bounds(n):
                out.append(n)
        return out

    @staticmethod
    def direction(a: Cell, b: Cell) -> Direction:
        """Direction from ``a`` to adjacent cell ``b``."""
        delta = (b[0] - a[0], b[1] - a[1])
        for d, dd in DELTAS.items():
            if dd == delta:
                return d
        raise ValueError(f"cells {a} and {b} are not adjacent")

    # ------------------------------------------------------------------ walls
    def carve(self, a: Cell, b: Cell) -> None:
        """Remove the wall between adjacent cells ``a`` and ``b``."""
        d = self.direction(a, b)
        self._open[self._index(a)] |= d
        self._open[self._index(b)] |= OPPOSITE[d]

    def build_wall(self, a: Cell, b: Cell) -> None:
        """Add a wall between adjacent cells ``a`` and ``b``."""
        d = self.direction(a, b)
        self._open[self._index(a)] &= ~d
        self._open[self._index(b)] &= ~OPPOSITE[d]

    def is_open(self, a: Cell, b: Cell) -> bool:
        return bool(self._open[self._index(a)] & self.direction(a, b))

    def open_directions(self, cell: Cell) -> Direction:
        return Direction(self._open[self._index(cell)])

    def has_wall(self, cell: Cell, d: Direction) -> bool:
        """True if ``cell`` is closed on side ``d`` (outer border counts as a wall)."""
        return not (self._open[self._index(cell)] & d)

    def passages(self, cell: Cell) -> list[Cell]:
        """Neighbours reachable from ``cell`` without crossing a wall (N, E, S, W order)."""
        mask = self._open[self._index(cell)]
        row, col = cell
        return [(row + DELTAS[d][0], col + DELTAS[d][1]) for d in ALL_DIRECTIONS if mask & d]

    def close_all(self) -> None:
        self._open = [0] * len(self._open)

    def open_all(self) -> None:
        """Remove every interior wall (useful as a starting point for wall-adding generators)."""
        self.close_all()
        for cell in self.cells():
            row, col = cell
            if row + 1 < self.rows:
                self.carve(cell, (row + 1, col))
            if col + 1 < self.cols:
                self.carve(cell, (row, col + 1))

    # ------------------------------------------------------------------ costs
    def cost(self, cell: Cell) -> int:
        """Cost of entering ``cell`` (1 by default; weighted solvers use this)."""
        return self._cost[self._index(cell)]

    def set_cost(self, cell: Cell, value: int) -> None:
        if value < 1:
            raise ValueError("cell cost must be >= 1")
        self._cost[self._index(cell)] = value

    # ------------------------------------------------------------------ utils
    def dead_ends(self) -> list[Cell]:
        return [c for c in self.cells() if len(self.passages(c)) == 1]

    def braid(self, fraction: float, rng: random.Random | None = None) -> int:
        """Remove dead ends to create loops.

        Visits ``fraction`` (0..1) of the current dead ends in random order and
        knocks down one extra wall at each, preferring a neighbour that is itself
        a dead end. A dead end already opened by an earlier carve is skipped, so
        the number of walls removed (the return value) can be lower than
        ``fraction`` times the dead-end count.
        """
        if not 0.0 <= fraction <= 1.0:
            raise ValueError("fraction must be between 0 and 1")
        rng = rng or random.Random()
        ends = self.dead_ends()
        rng.shuffle(ends)
        removed = 0
        for cell in ends[: round(len(ends) * fraction)]:
            if len(self.passages(cell)) != 1:  # already fixed by an earlier carve
                continue
            closed = [n for n in self.neighbors(cell) if not self.is_open(cell, n)]
            if not closed:
                continue
            preferred = [n for n in closed if len(self.passages(n)) == 1]
            self.carve(cell, rng.choice(preferred or closed))
            removed += 1
        return removed

    def copy(self) -> Maze:
        clone = Maze(self.rows, self.cols)
        clone._open = self._open.copy()
        clone._cost = self._cost.copy()
        return clone

    def edge_count(self) -> int:
        """Number of open passages (each counted once)."""
        return sum(bin(m).count("1") for m in self._open) // 2

    def to_ascii(self) -> str:
        """Render as ASCII art, handy for debugging and tests."""
        lines = ["+" + "---+" * self.cols]
        for row in range(self.rows):
            mid, bottom = "|", "+"
            for col in range(self.cols):
                cell = (row, col)
                mid += "   " + ("|" if self.has_wall(cell, Direction.E) else " ")
                bottom += ("---" if self.has_wall(cell, Direction.S) else "   ") + "+"
            lines += [mid, bottom]
        return "\n".join(lines)
