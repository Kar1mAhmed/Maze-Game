"""The step stream drives the visualiser, so it must be consistent for every solver."""

from __future__ import annotations

import pytest

from maze_rescue.algorithms import SOLVERS, generate_maze
from maze_rescue.core.steps import StepKind

SOLVER_KEYS = sorted(SOLVERS)


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_cells_enter_frontier_before_being_expanded(key):
    maze = generate_maze(20, 20, seed=3, braid=0.5)
    goals = frozenset({(19, 19), (10, 0)})
    opened = set()
    for step in SOLVERS[key].func(maze, (0, 19), goals):
        if step.kind is StepKind.FRONTIER:
            opened.update(step.cells)
        elif step.kind in (StepKind.CURRENT, StepKind.VISIT):
            assert set(step.cells) <= opened, f"{step.kind.name} on a cell never added to the frontier"
        elif step.kind is StepKind.PATH:
            assert set(step.cells) <= opened
