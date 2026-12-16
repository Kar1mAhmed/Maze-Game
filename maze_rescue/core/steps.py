"""Step events emitted by algorithms.

Every generator and solver is a Python *generator function* that yields
:class:`Step` objects as it works. Consumers decide what to do with them:

* the game just drains the iterator to get the final maze / path;
* the Algorithm Lab applies steps one at a time to animate the algorithm;
* benchmarks count them.

Steps are incremental (they describe what *changed*), so animating a large
maze never copies whole visited sets per frame.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum, auto

from maze_rescue.core.maze import Cell


class StepKind(Enum):
    CARVE = auto()
    """Generation: wall removed between ``cells[0]`` and ``cells[1]``."""
    WALL = auto()
    """Generation: wall added between ``cells[0]`` and ``cells[1]``."""
    CURRENT = auto()
    """The algorithm's current focus moved to ``cells[0]`` (or ``cells`` for multi-headed search)."""
    FRONTIER = auto()
    """``cells`` were added to the open set / frontier / generation candidates."""
    VISIT = auto()
    """``cells`` were expanded / finalised (closed set, or 'in maze' for generators)."""
    PATH = auto()
    """Solver finished: ``cells`` is the path from start to goal (empty if unreachable)."""


@dataclass(frozen=True, slots=True)
class Step:
    kind: StepKind
    cells: tuple[Cell, ...] = ()


def carve(a: Cell, b: Cell) -> Step:
    return Step(StepKind.CARVE, (a, b))


def wall(a: Cell, b: Cell) -> Step:
    return Step(StepKind.WALL, (a, b))


def current(*cells: Cell) -> Step:
    return Step(StepKind.CURRENT, cells)


def frontier(*cells: Cell) -> Step:
    return Step(StepKind.FRONTIER, cells)


def visit(*cells: Cell) -> Step:
    return Step(StepKind.VISIT, cells)


def path(cells: list[Cell] | tuple[Cell, ...]) -> Step:
    return Step(StepKind.PATH, tuple(cells))
