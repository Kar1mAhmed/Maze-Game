"""Registries of maze generators and solvers.

Adding an algorithm is one decorator::

    @register_solver("bfs", "Breadth-First Search", optimal=True,
                     description="Explores in rings; shortest path on unweighted mazes.")
    def bfs(maze, start, goals):
        ...
        yield steps.path(found)

and an import in the package ``__init__`` so the module gets loaded. Every
registered algorithm is automatically covered by the parametrised tests in
``tests/`` and shows up in the game menus and the Algorithm Lab.

Contracts
---------
Generator: ``func(maze: Maze, rng: random.Random) -> Iterator[Step]``.
    Receives a maze with **all walls closed** and must leave it a connected
    *perfect* maze (exactly one path between any two cells). Generators that
    work by adding walls should call ``maze.open_all()`` first.

Solver: ``func(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]``.
    Must not mutate the maze. Stops at the first goal reached and its **last**
    step must be ``StepKind.PATH`` with the path from ``start`` to that goal
    inclusive (an empty path if no goal is reachable).
"""

from __future__ import annotations

import random
from collections.abc import Callable, Iterator
from dataclasses import dataclass

from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step

GeneratorFunc = Callable[[Maze, random.Random], Iterator[Step]]
SolverFunc = Callable[[Maze, Cell, frozenset[Cell]], Iterator[Step]]


@dataclass(frozen=True)
class GeneratorInfo:
    key: str
    name: str
    func: GeneratorFunc
    description: str = ""


@dataclass(frozen=True)
class SolverInfo:
    key: str
    name: str
    func: SolverFunc
    description: str = ""
    optimal: bool = False
    """Guarantees a shortest path (by step count, or by cost if ``weighted``)."""
    weighted: bool = False
    """Takes cell costs (``Maze.cost``) into account."""


GENERATORS: dict[str, GeneratorInfo] = {}
SOLVERS: dict[str, SolverInfo] = {}


def register_generator(key: str, name: str, description: str = "") -> Callable[[GeneratorFunc], GeneratorFunc]:
    def decorator(func: GeneratorFunc) -> GeneratorFunc:
        if key in GENERATORS:
            raise ValueError(f"generator {key!r} registered twice")
        GENERATORS[key] = GeneratorInfo(key, name, func, description)
        return func

    return decorator


def register_solver(
    key: str,
    name: str,
    description: str = "",
    *,
    optimal: bool = False,
    weighted: bool = False,
) -> Callable[[SolverFunc], SolverFunc]:
    def decorator(func: SolverFunc) -> SolverFunc:
        if key in SOLVERS:
            raise ValueError(f"solver {key!r} registered twice")
        SOLVERS[key] = SolverInfo(key, name, func, description, optimal, weighted)
        return func

    return decorator
