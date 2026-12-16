"""Maze generation and path-finding algorithms.

Importing this package registers every algorithm in :data:`GENERATORS` and
:data:`SOLVERS`.
"""

from maze_rescue.algorithms import generation, solving  # noqa: F401  (registers algorithms)
from maze_rescue.algorithms.registry import (
    GENERATORS,
    SOLVERS,
    GeneratorInfo,
    SolverInfo,
    register_generator,
    register_solver,
)
from maze_rescue.algorithms.runner import SolveResult, generate_maze, solve

__all__ = [
    "GENERATORS",
    "SOLVERS",
    "GeneratorInfo",
    "SolveResult",
    "SolverInfo",
    "generate_maze",
    "register_generator",
    "register_solver",
    "solve",
]
