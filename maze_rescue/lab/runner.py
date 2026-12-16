"""Pygame-free run state for the Algorithm Lab.

An :class:`AlgorithmRun` wraps the step iterator of one generator or solver
and folds every :class:`~maze_rescue.core.steps.Step` into a small, queryable
state: which cells are on the frontier, the order in which cells were visited,
the current head(s), the final path and a set of live statistics. It also
records which cells changed since the renderer last looked (``dirty``), so the
view can repaint only those cells.

A :class:`Race` advances several solver runs in lockstep (one expansion per
solver per tick) and ranks them by the tick on which they finished.

Nothing here imports pygame, so it is unit-tested directly.
"""

from __future__ import annotations

import random
from collections.abc import Iterable, Iterator
from dataclasses import dataclass

from maze_rescue.core.maze import Cell, Maze
from maze_rescue.core.steps import Step, StepKind

SOLVER_BOUNDARY = frozenset({StepKind.VISIT})
"""A solver tick ends after one expansion, so races are fair."""


class AlgorithmRun:
    """Incrementally consumes a step iterator and keeps the resulting state."""

    def __init__(
        self,
        steps: Iterable[Step],
        maze: Maze | None = None,
        *,
        boundary: frozenset[StepKind] = SOLVER_BOUNDARY,
        max_steps_per_tick: int = 10_000,
    ) -> None:
        self._it: Iterator[Step] = iter(steps)
        self.maze = maze
        self.boundary = boundary
        self.max_steps_per_tick = max_steps_per_tick

        self.visit_order: dict[Cell, int] = {}
        """Cell -> index of its first VISIT (0-based)."""
        self.frontier: set[Cell] = set()
        """Cells announced by FRONTIER and not yet visited (the open set)."""
        self.current: tuple[Cell, ...] = ()
        self.path: tuple[Cell, ...] = ()
        self._path_cost: int | None = None
        self.done = False
        self.steps = 0
        """Step events consumed."""
        self.ticks = 0
        self.carved = 0
        self.walls_added = 0
        self.max_frontier = 0

        self.dirty: set[Cell] = set()
        """Cells whose appearance changed since the last :meth:`pop_dirty`."""
        self.full_redraw = False
        """Set when the whole view must be repainted (e.g. the maze changed wholesale)."""

    # ----------------------------------------------------------------- stats
    @property
    def visited(self) -> int:
        """Distinct cells expanded so far."""
        return len(self.visit_order)

    @property
    def frontier_size(self) -> int:
        return len(self.frontier)

    @property
    def found(self) -> bool:
        return bool(self.path)

    @property
    def path_length(self) -> int:
        """Moves along the final path (cells - 1), 0 if no path yet."""
        return max(0, len(self.path) - 1)

    @property
    def path_cost(self) -> int:
        """Sum of the costs of the cells entered along the path (start excluded)."""
        if self._path_cost is None:
            maze = self.maze
            self._path_cost = self.path_length if maze is None else sum(maze.cost(c) for c in self.path[1:])
        return self._path_cost

    # --------------------------------------------------------------- driving
    def step(self) -> Step | None:
        """Consume and apply a single step. Returns ``None`` once the run is over."""
        if self.done:
            return None
        try:
            step = next(self._it)
        except StopIteration:
            self._finish()
            return None
        self._apply(step)
        return step

    def tick(self) -> int:
        """Advance to the next boundary step (e.g. one VISIT). Returns the number of steps applied."""
        applied = 0
        while not self.done and applied < self.max_steps_per_tick:
            step = self.step()
            if step is None:
                break
            if self._counts(step):
                applied += 1
            if self._is_boundary(step):
                break
        if applied or self.done:
            self.ticks += 1
        return applied

    def run_to_end(self) -> None:
        while not self.done:
            self.step()

    def pop_dirty(self) -> set[Cell]:
        dirty, self.dirty = self.dirty, set()
        return dirty

    # -------------------------------------------------------------- internals
    def _counts(self, step: Step) -> bool:
        """Whether ``step`` counts towards ``max_steps_per_tick``."""
        return True

    def _is_boundary(self, step: Step) -> bool:
        return step.kind in self.boundary

    def _apply(self, step: Step) -> None:
        self.steps += 1
        kind = step.kind
        if kind is StepKind.VISIT:
            for cell in step.cells:
                if cell not in self.visit_order:
                    self.visit_order[cell] = len(self.visit_order)
                self.frontier.discard(cell)
                self.dirty.add(cell)
        elif kind is StepKind.FRONTIER:
            self.frontier.update(step.cells)
            self.dirty.update(step.cells)
            self.max_frontier = max(self.max_frontier, len(self.frontier))
        elif kind is StepKind.CURRENT:
            self.current = step.cells
        elif kind is StepKind.CARVE:
            self.carved += 1
            self.dirty.update(step.cells)
        elif kind is StepKind.WALL:
            self.walls_added += 1
            self.dirty.update(step.cells)
        elif kind is StepKind.PATH:
            # By contract PATH is a solver's last step.
            self.path = step.cells
            self._path_cost = None
            self._finish()

    def _finish(self) -> None:
        self.done = True
        self.current = ()


class GenerationRun(AlgorithmRun):
    """A run over a maze generator.

    A tick ends at each move of the generator's head (CURRENT); generators that
    never report a head tick on every CARVE/WALL instead. Wall-adding
    generators (which call ``maze.open_all()`` before their first step) are
    detected so the view can start from an open grid.
    """

    def __init__(self, steps: Iterable[Step], maze: Maze, *, max_steps_per_tick: int = 256) -> None:
        super().__init__(steps, maze, boundary=frozenset(), max_steps_per_tick=max_steps_per_tick)
        self.maze: Maze = maze
        self.has_head = False
        self.prefilled = False
        """True if the generator started from an open grid and adds walls."""

    def _counts(self, step: Step) -> bool:
        # Wall-adding generators may re-announce every open passage as CARVE
        # before adding walls; those are no-ops on screen, so fast-forward them.
        return not (self.prefilled and step.kind is StepKind.CARVE)

    def _is_boundary(self, step: Step) -> bool:
        if self.prefilled and step.kind is StepKind.CARVE:
            return False
        if step.kind is StepKind.CURRENT:
            self.has_head = True
            return True
        return not self.has_head and step.kind in (StepKind.CARVE, StepKind.WALL)

    def _apply(self, step: Step) -> None:
        super()._apply(step)
        if self.steps == 1 and self.maze.edge_count() > self.carved:
            self.prefilled = True
            self.full_redraw = True
        if self.prefilled and step.kind is StepKind.CARVE:
            self.carved -= 1  # re-announced passages of the open grid are not new

    def _finish(self) -> None:
        super()._finish()
        self.frontier.clear()
        self.full_redraw = True

    def joined(self, cell: Cell) -> bool:
        """Whether ``cell`` is part of the maze built so far."""
        return self.prefilled or self.done or cell in self.visit_order or bool(self.maze.open_directions(cell))


# ---------------------------------------------------------------------- race
@dataclass
class RaceEntry:
    key: str
    run: AlgorithmRun
    finish_tick: int | None = None


@dataclass(frozen=True)
class ResultRow:
    rank: int | None
    key: str
    found: bool
    visited: int
    frontier: int
    path_length: int
    path_cost: int
    steps: int
    finish_tick: int | None


class Race:
    """Advance several runs in lockstep: each unfinished run does one tick per race tick."""

    def __init__(self, entries: Iterable[tuple[str, AlgorithmRun]]) -> None:
        self.entries = [RaceEntry(key, run) for key, run in entries]
        self.ticks = 0

    @property
    def done(self) -> bool:
        return all(e.run.done for e in self.entries)

    def tick(self) -> None:
        if self.done:
            return
        self.ticks += 1
        for e in self.entries:
            if e.run.done:
                continue
            e.run.tick()
            if e.run.done:
                e.finish_tick = self.ticks

    def run_to_end(self) -> None:
        while not self.done:
            self.tick()

    def ranks(self) -> dict[str, int]:
        """Competition ranking (1, 1, 3, ...) of finished runs that found a path, by finish tick."""
        finishers = sorted(
            (e for e in self.entries if e.finish_tick is not None and e.run.found), key=lambda e: e.finish_tick or 0
        )
        out: dict[str, int] = {}
        for i, e in enumerate(finishers):
            prev = finishers[i - 1] if i else None
            out[e.key] = out[prev.key] if prev is not None and prev.finish_tick == e.finish_tick else i + 1
        return out

    def results(self) -> list[ResultRow]:
        ranks = self.ranks()
        rows = [
            ResultRow(
                ranks.get(e.key),
                e.key,
                e.run.found,
                e.run.visited,
                e.run.frontier_size,
                e.run.path_length,
                e.run.path_cost,
                e.run.steps,
                e.finish_tick,
            )
            for e in self.entries
        ]
        rows.sort(key=lambda r: (r.rank is None, r.rank or 0))
        return rows


# ------------------------------------------------------------------- terrain
def make_terrain(maze: Maze, rng: random.Random, *, scale: int = 5, max_cost: int = 9) -> None:
    """Assign smooth, blobby cell costs in ``1..max_cost`` (value noise), like swamps and hills."""
    gr, gc = maze.rows // scale + 2, maze.cols // scale + 2
    grid = [[rng.random() for _ in range(gc)] for _ in range(gr)]

    def smooth(t: float) -> float:
        return t * t * (3 - 2 * t)

    for r, c in maze.cells():
        y, x = r / scale, c / scale
        r0, c0 = int(y), int(x)
        ty, tx = smooth(y - r0), smooth(x - c0)
        top = grid[r0][c0] * (1 - tx) + grid[r0][c0 + 1] * tx
        bottom = grid[r0 + 1][c0] * (1 - tx) + grid[r0 + 1][c0 + 1] * tx
        v = top * (1 - ty) + bottom * ty
        level = min(1.0, max(0.0, (v - 0.3) / 0.6))
        maze.set_cost((r, c), 1 + round(level * (max_cost - 1)))


def clear_terrain(maze: Maze) -> None:
    for cell in maze.cells():
        maze.set_cost(cell, 1)
