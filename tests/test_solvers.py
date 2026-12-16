import pytest

from maze_rescue.algorithms import SOLVERS, generate_maze, solve
from maze_rescue.core.maze import Maze
from maze_rescue.core.steps import StepKind
from tests.helpers import assert_valid_path, shortest_length

SOLVER_KEYS = sorted(SOLVERS)
OPTIMAL = sorted(k for k, v in SOLVERS.items() if v.optimal)


def mazes():
    yield generate_maze(15, 20, seed=1)  # perfect maze
    yield generate_maze(15, 20, seed=2, braid=0.6)  # loops -> multiple routes
    open_room = Maze(10, 10)
    open_room.open_all()
    yield open_room


@pytest.mark.parametrize("key", SOLVER_KEYS)
@pytest.mark.parametrize("maze_index", range(3))
def test_solver_finds_valid_path(key, maze_index):
    maze = list(mazes())[maze_index]
    start, goal = (0, 0), (maze.rows - 1, maze.cols - 1)
    result = solve(maze, start, [goal], key)
    assert_valid_path(maze, result.path, start, {goal})
    assert result.visited >= 1


@pytest.mark.parametrize("key", OPTIMAL)
@pytest.mark.parametrize("maze_index", range(3))
def test_optimal_solvers_find_shortest_path(key, maze_index):
    maze = list(mazes())[maze_index]
    if SOLVERS[key].weighted:
        pytest.skip("weighted solvers are checked against costs in their own tests")
    goals = {(maze.rows - 1, maze.cols - 1), (maze.rows // 2, 0)}
    result = solve(maze, (0, maze.cols - 1), goals, key)
    assert len(result.path) == shortest_length(maze, (0, maze.cols - 1), goals)


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_solver_reports_unreachable_goal(key):
    maze = Maze(3, 3)
    maze.carve((0, 0), (0, 1))  # (2, 2) is sealed off
    result = solve(maze, (0, 0), [(2, 2)], key)
    assert result.path == ()
    assert not result.found


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_start_is_goal(key):
    maze = generate_maze(5, 5, seed=0)
    result = solve(maze, (2, 2), [(2, 2)], key)
    assert result.path == ((2, 2),)


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_solver_does_not_mutate_maze(key):
    maze = generate_maze(12, 12, seed=5, braid=0.3)
    before = maze.to_ascii()
    solve(maze, (0, 0), [(11, 11)], key)
    assert maze.to_ascii() == before


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_last_step_is_path(key):
    maze = generate_maze(8, 8, seed=9)
    steps = list(SOLVERS[key].func(maze, (0, 0), frozenset({(7, 7)})))
    assert steps[-1].kind is StepKind.PATH
    assert sum(s.kind is StepKind.PATH for s in steps) == 1


@pytest.mark.parametrize("key", SOLVER_KEYS)
def test_large_maze_no_recursion_error(key):
    maze = generate_maze(100, 100, seed=0)
    assert solve(maze, (0, 0), [(99, 99)], key).found
