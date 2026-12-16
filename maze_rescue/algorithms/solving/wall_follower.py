"""Wall follower (left-hand rule).

The classic way to escape a maze on foot: keep your left hand on the wall and
walk. At every cell the walker tries, in order, to turn left, go straight,
turn right, and finally turn back, taking the first open passage. It starts
facing a direction that puts a wall on its left when possible.

It needs no memory of the maze, but it only explores the wall it started on:
in a perfect maze (no loops) that wall touches every cell, so the goal is
always found; in a braided maze the goal may sit on a different wall (an
"island") and the walker circles forever. The walk is deterministic and has
at most ``4V`` distinct (cell, heading) states, so seeing a state twice proves
it is looping; the solver then gives up and reports no path.

The raw walk retraces dead ends, so the reported path is the *loop-erased*
walk: whenever the walker returns to a cell already on the path, the loop in
between is cut out. The result is a simple path, but not necessarily the
shortest one.

Guarantees: always terminates; finds a goal in any perfect maze when one is
reachable; **not** optimal and may miss reachable goals in mazes with loops.
Complexity: ``O(V)`` time (at most ``4V`` moves) and ``O(V)`` memory for loop
detection and the path.
"""

from __future__ import annotations

from collections.abc import Iterator

from maze_rescue.algorithms.registry import register_solver
from maze_rescue.core import steps
from maze_rescue.core.maze import DELTAS, Cell, Direction, Maze
from maze_rescue.core.steps import Step

LEFT: dict[Direction, Direction] = {
    Direction.N: Direction.W,
    Direction.W: Direction.S,
    Direction.S: Direction.E,
    Direction.E: Direction.N,
}
RIGHT: dict[Direction, Direction] = {v: k for k, v in LEFT.items()}
BACK: dict[Direction, Direction] = {d: LEFT[LEFT[d]] for d in LEFT}
HEADINGS: tuple[Direction, ...] = (Direction.E, Direction.S, Direction.W, Direction.N)


def _initial_heading(maze: Maze, cell: Cell) -> Direction:
    """Prefer facing an open passage with a wall on the left hand."""
    for heading in HEADINGS:
        if not maze.has_wall(cell, heading) and maze.has_wall(cell, LEFT[heading]):
            return heading
    for heading in HEADINGS:
        if not maze.has_wall(cell, heading):
            return heading
    return HEADINGS[0]


@register_solver(
    "wall_follower",
    "Wall Follower",
    "Keeps its left hand on the wall like a person lost in a maze; simple but can circle forever in loops.",
)
def wall_follower(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    cell = start
    heading = _initial_heading(maze, start)
    route: list[Cell] = [start]  # loop-erased walk
    index: dict[Cell, int] = {start: 0}
    seen_cells: set[Cell] = {start}
    seen_states: set[tuple[Cell, Direction]] = set()
    yield steps.frontier(start)
    yield steps.current(start)
    yield steps.visit(start)

    while cell not in goals:
        state = (cell, heading)
        if state in seen_states:
            break  # deterministic walk revisited a state: it will loop forever
        seen_states.add(state)

        for turn in (LEFT[heading], heading, RIGHT[heading], BACK[heading]):
            if not maze.has_wall(cell, turn):
                heading = turn
                break
        else:
            break  # walled in on all four sides
        dr, dc = DELTAS[heading]
        cell = (cell[0] + dr, cell[1] + dc)

        if cell in index:  # erase the loop we just closed
            cut = index[cell] + 1
            for dropped in route[cut:]:
                del index[dropped]
            del route[cut:]
        else:
            index[cell] = len(route)
            route.append(cell)

        if cell not in seen_cells:
            seen_cells.add(cell)
            yield steps.frontier(cell)
            yield steps.current(cell)
            yield steps.visit(cell)
        else:
            yield steps.current(cell)

    yield steps.path(route if cell in goals else ())
