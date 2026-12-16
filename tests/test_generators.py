import random

import pytest

from maze_rescue.algorithms import GENERATORS, generate_maze
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import StepKind
from tests.helpers import assert_perfect

GEN_KEYS = sorted(GENERATORS)


@pytest.mark.parametrize("key", GEN_KEYS)
@pytest.mark.parametrize("size", [(1, 1), (1, 7), (7, 1), (2, 2), (12, 17), (40, 40)])
def test_generator_builds_perfect_maze(key, size):
    maze = generate_maze(*size, key, seed=42)
    assert_perfect(maze)


@pytest.mark.parametrize("key", GEN_KEYS)
def test_generator_is_deterministic_for_seed(key):
    a = generate_maze(10, 10, key, seed=7).to_ascii()
    b = generate_maze(10, 10, key, seed=7).to_ascii()
    assert a == b


@pytest.mark.parametrize("key", GEN_KEYS)
def test_generator_steps_reference_valid_cells(key):
    maze = Maze(8, 9)
    for step in GENERATORS[key].func(maze, random.Random(1)):
        assert isinstance(step.kind, StepKind)
        assert all(maze.in_bounds(c) for c in step.cells)
        if step.kind in (StepKind.CARVE, StepKind.WALL):
            assert len(step.cells) == 2


@pytest.mark.parametrize("key", GEN_KEYS)
def test_generator_handles_large_maze_without_recursion_error(key):
    assert_perfect(generate_maze(100, 100, key, seed=0))


def test_registry_metadata():
    for info in GENERATORS.values():
        assert info.name and info.description
