import random

import pytest

from maze_rescue.core.maze import Direction, Maze


def test_new_maze_is_fully_walled():
    m = Maze(3, 4)
    assert len(m) == 12
    assert all(m.passages(c) == [] for c in m.cells())
    assert m.edge_count() == 0


def test_carve_is_symmetric_and_reversible():
    m = Maze(2, 2)
    m.carve((0, 0), (0, 1))
    assert m.is_open((0, 0), (0, 1)) and m.is_open((0, 1), (0, 0))
    assert not m.has_wall((0, 0), Direction.E)
    assert not m.has_wall((0, 1), Direction.W)
    m.build_wall((0, 1), (0, 0))
    assert not m.is_open((0, 0), (0, 1))


def test_non_adjacent_cells_rejected():
    m = Maze(3, 3)
    with pytest.raises(ValueError):
        m.carve((0, 0), (1, 1))


def test_out_of_bounds_rejected():
    m = Maze(2, 2)
    with pytest.raises(IndexError):
        m.passages((2, 0))
    with pytest.raises(ValueError):
        Maze(0, 5)


def test_neighbors_respect_bounds():
    m = Maze(3, 3)
    assert sorted(m.neighbors((0, 0))) == [(0, 1), (1, 0)]
    assert len(m.neighbors((1, 1))) == 4


def test_open_all_and_edge_count():
    m = Maze(3, 3)
    m.open_all()
    # 3 rows * 2 horizontal + 3 cols * 2 vertical
    assert m.edge_count() == 12


def test_braid_removes_dead_ends():
    from maze_rescue.algorithms import generate_maze

    m = generate_maze(15, 15, seed=3)
    before = len(m.dead_ends())
    removed = m.braid(1.0, random.Random(0))
    assert removed > 0
    assert len(m.dead_ends()) < before


def test_costs_and_copy_are_independent():
    m = Maze(2, 2)
    m.set_cost((1, 1), 5)
    clone = m.copy()
    clone.carve((0, 0), (1, 0))
    clone.set_cost((1, 1), 2)
    assert m.cost((1, 1)) == 5
    assert not m.is_open((0, 0), (1, 0))
    with pytest.raises(ValueError):
        m.set_cost((0, 0), 0)


def test_ascii_render_shape():
    art = Maze(2, 3).to_ascii().splitlines()
    assert len(art) == 5
    assert all(len(line) == 13 for line in art)
