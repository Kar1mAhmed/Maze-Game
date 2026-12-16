"""Incremental maze rendering for the Lab.

Each :class:`MazeView` owns a cached surface holding the maze's floor colours
and walls. Walls are drawn once per maze; afterwards only the cells reported
dirty by the run (see :attr:`AlgorithmRun.dirty`) are repainted. Repainting a
cell clips to its rectangle, fills it, and redraws the walls of its 3x3
neighbourhood (clipped), so shared wall segments and corner posts stay exact
without touching the rest of the grid.

Things that move every frame (current head, path line, start/goal markers)
are drawn on top of the cached surface instead of being baked into it.
"""

from __future__ import annotations

import pygame

from maze_rescue.core.maze import Cell, Direction, Maze
from maze_rescue.lab import style
from maze_rescue.lab.runner import AlgorithmRun, GenerationRun


class Painter:
    """Decides the colour of a cell for one view."""

    def __init__(self, run: AlgorithmRun, maze: Maze) -> None:
        self.run = run
        self.maze = maze

    def color(self, cell: Cell) -> style.Color:
        raise NotImplementedError

    def uniform_color(self) -> style.Color | None:
        """A colour every cell currently has, if there is one (lets a full repaint use a single fill)."""
        return None

    def marker(self, cell: Cell) -> style.Color | None:
        """Colour of a small dot drawn in the middle of ``cell``, if any."""
        return None

    def wall_color(self, a: Cell, b: Cell | None) -> style.Color:
        """Colour of the wall between ``a`` and ``b`` (``None`` for the outer border)."""
        return style.WALL

    def take_dirty(self) -> tuple[bool, set[Cell]]:
        full, self.run.full_redraw = self.run.full_redraw, False
        return full, self.run.pop_dirty()


class GenerationPainter(Painter):
    run: GenerationRun

    def __init__(self, run: GenerationRun, maze: Maze) -> None:
        super().__init__(run, maze)
        self.total = len(maze)

    def color(self, cell: Cell) -> style.Color:
        run = self.run
        order = run.visit_order.get(cell)
        if self.joined(cell):
            if order is None or run.prefilled:
                return style.FLOOR
            # Subtle tint by join order shows how the maze grew.
            return style.lerp(style.GEN_EARLY, style.FLOOR, min(1.0, order / self.total * 1.6))
        if cell in run.frontier:
            return style.GEN_FRONTIER
        return style.ROCK

    def joined(self, cell: Cell) -> bool:
        """Fast :meth:`GenerationRun.joined` for the paint loop (reads the wall bitmask directly)."""
        run = self.run
        return (
            run.prefilled
            or run.done
            or cell in run.visit_order
            or bool(self.maze._open[cell[0] * self.maze.cols + cell[1]])
        )

    def wall_color(self, a: Cell, b: Cell | None) -> style.Color:
        # Walls between two untouched cells are dimmed so the growing maze stands out.
        joined = self.joined
        return style.WALL if joined(a) or (b is not None and joined(b)) else style.WALL_DIM

    def take_dirty(self) -> tuple[bool, set[Cell]]:
        full, dirty = super().take_dirty()
        if dirty and not self.run.prefilled:
            # A cell joining the maze brightens the walls it shares with neighbours that
            # are not in the maze yet (walls next to joined cells are already bright).
            joined = self.joined
            for cell in list(dirty):
                dirty.update(n for n in self.maze.neighbors(cell) if not joined(n))
        return full, dirty


class SolvePainter(Painter):
    """Colours a solver's search: cells it explored take the solver's own colour, darker = earlier.

    Cells waiting in the open set get a small white dot. Once the run is over the
    dots are cleared so the final route stands out.
    """

    LEVELS = 64

    def __init__(self, run: AlgorithmRun, maze: Maze, *, weighted: bool, color: style.Color = style.ACCENT) -> None:
        super().__init__(run, maze)
        self.weighted = weighted
        self.heat_span = max(1, len(maze) * 2 // 5)
        self.ramp = style.explored_ramp(color, self.LEVELS)
        self._final = False

    def uniform_color(self) -> style.Color | None:
        run = self.run
        return None if self.weighted or run.visit_order or run.frontier else style.FLOOR

    def color(self, cell: Cell) -> style.Color:
        run = self.run
        order = run.visit_order.get(cell)
        if order is None:
            return style.terrain_floor(self.maze.cost(cell)) if self.weighted else style.FLOOR
        # Normalised by maze size (not by this run's total) so the same shade
        # means the same moment in every pane of a race.
        color = self.ramp[min(self.LEVELS - 1, order * self.LEVELS // self.heat_span)]
        return color

    def marker(self, cell: Cell) -> style.Color | None:
        run = self.run
        if not run.done and cell in run.frontier and cell not in run.visit_order:
            return style.NEXT_DOT
        return None

    def take_dirty(self) -> tuple[bool, set[Cell]]:
        full, dirty = super().take_dirty()
        if self.run.done and not self._final:
            self._final = True
            dirty |= self.run.frontier
        return full, dirty


def cell_size_for(rows: int, cols: int, width: int, height: int) -> int:
    return max(2, min((width - 4) // cols, (height - 4) // rows))


_N, _S, _E, _W = (int(d) for d in (Direction.N, Direction.S, Direction.E, Direction.W))
_KEY = (255, 0, 255)


class MazeView:
    """Cached, incrementally repainted picture of one maze.

    With ``static_walls`` (solver panes: the maze no longer changes) the walls
    are rendered once into a colour-keyed layer, which can be shared between
    panes showing the same maze; repainting a cell is then one fill plus one
    blit. Otherwise (generation) walls are redrawn locally around each dirty cell.
    """

    def __init__(
        self,
        maze: Maze,
        rect: pygame.Rect,
        painter: Painter,
        *,
        static_walls: bool = False,
        walls: pygame.Surface | None = None,
        terrain: bool = False,
    ) -> None:
        self.maze = maze
        self.painter = painter
        self.area = pygame.Rect(rect)
        self.cs = cs = cell_size_for(maze.rows, maze.cols, rect.w, rect.h)
        self.t = max(1, round(cs / 7))
        self.pad = self.t
        self.dot_inset = max(2, cs * 2 // 3)
        size = (maze.cols * cs + 2 * self.pad, maze.rows * cs + 2 * self.pad)
        self.surface = self._new_surface(size)
        self.rect = self.surface.get_rect(center=rect.center)
        self.repaints = 0
        """Cells repainted incrementally (for tests / profiling)."""
        self.walls: pygame.Surface | None = None
        if static_walls:
            if walls is None or walls.get_size() != size:
                walls = self._new_surface(size)
                walls.fill(_KEY)
                walls.set_colorkey(_KEY)
                if terrain:
                    self._mud(walls)
                for cell in maze.cells():
                    self._walls(cell, walls)
            self.walls = walls
        self.full_repaint()

    @staticmethod
    def _new_surface(size: tuple[int, int]) -> pygame.Surface:
        surf = pygame.Surface(size)
        return surf.convert() if pygame.display.get_surface() is not None else surf

    # ------------------------------------------------------------- geometry
    def cell_rect(self, cell: Cell) -> pygame.Rect:
        r, c = cell
        return pygame.Rect(self.pad + c * self.cs, self.pad + r * self.cs, self.cs, self.cs)

    def cell_center(self, cell: Cell) -> tuple[int, int]:
        r, c = cell
        half = self.cs // 2
        return (self.rect.x + self.pad + c * self.cs + half, self.rect.y + self.pad + r * self.cs + half)

    def cell_at(self, pos: tuple[int, int]) -> Cell | None:
        x = pos[0] - self.rect.x - self.pad
        y = pos[1] - self.rect.y - self.pad
        if x < 0 or y < 0:
            return None
        cell = (y // self.cs, x // self.cs)
        return cell if self.maze.in_bounds(cell) else None

    # -------------------------------------------------------------- painting
    def _mud(self, surf: pygame.Surface) -> None:
        """Diagonal brown stripes on costly cells (more stripes = higher cost).

        They live in the colour-keyed wall layer, so mud stays visible on top of
        explored cells without changing their colour (shade means time, not cost).
        """
        cs = self.cs
        width = max(1, cs // 7)
        for cell in self.maze.cells():
            cost = self.maze.cost(cell)
            if cost <= 1:
                continue
            rect = self.cell_rect(cell)
            surf.set_clip(rect)
            stripes = 1 + (cost - 1) * 3 // 8
            for i in range(stripes):
                off = (i + 1) * 2 * cs // (stripes + 1) - cs // 2
                a = (rect.x + off - cs // 2, rect.bottom + cs // 2)
                b = (rect.x + off + cs, rect.y - cs // 2)
                pygame.draw.line(surf, style.MUD_STRIPE, a, b, width + 1)
        surf.set_clip(None)

    def _walls(self, cell: Cell, surf: pygame.Surface) -> None:
        r, c = cell
        cs, t, pad = self.cs, self.t, self.pad
        h = t // 2
        x0, y0 = pad + c * cs, pad + r * cs
        maze, color = self.maze, self.painter.wall_color
        # Hot path: read the wall bitmask directly instead of building a Direction flag per call.
        mask = maze._open[r * maze.cols + c]
        if not mask & _E:
            surf.fill(color(cell, (r, c + 1) if c + 1 < maze.cols else None), (x0 + cs - h, y0 - h, t, cs + t))
        if not mask & _S:
            surf.fill(color(cell, (r + 1, c) if r + 1 < maze.rows else None), (x0 - h, y0 + cs - h, cs + t, t))
        if r == 0 and not mask & _N:
            surf.fill(color(cell, None), (x0 - h, y0 - h, cs + t, t))
        if c == 0 and not mask & _W:
            surf.fill(color(cell, None), (x0 - h, y0 - h, t, cs + t))

    def full_repaint(self) -> None:
        surf = self.surface
        surf.fill(style.PANEL)
        uniform = self.painter.uniform_color()
        if uniform is not None:
            surf.fill(uniform, (self.pad, self.pad, self.maze.cols * self.cs, self.maze.rows * self.cs))
        else:
            color, marker = self.painter.color, self.painter.marker
            for cell in self.maze.cells():
                rect = self.cell_rect(cell)
                surf.fill(color(cell), rect)
                dot = marker(cell)
                if dot is not None:
                    surf.fill(dot, rect.inflate(-self.dot_inset, -self.dot_inset))
        if self.walls is not None:
            surf.blit(self.walls, (0, 0))
        else:
            for cell in self.maze.cells():
                self._walls(cell, surf)

    def paint(self, cells: set[Cell]) -> None:
        surf, maze, color, walls = self.surface, self.maze, self.painter.color, self.walls
        marker, inset = self.painter.marker, self.dot_inset
        for cell in cells:
            rect = self.cell_rect(cell)
            surf.fill(color(cell), rect)
            dot = marker(cell)
            if dot is not None:
                surf.fill(dot, rect.inflate(-inset, -inset))
            if walls is not None:
                surf.blit(walls, rect, rect)
                continue
            surf.set_clip(rect)
            r, c = cell
            for rr in (r - 1, r, r + 1):
                for cc in (c - 1, c, c + 1):
                    if 0 <= rr < maze.rows and 0 <= cc < maze.cols:
                        self._walls((rr, cc), surf)
            surf.set_clip(None)
        self.repaints += len(cells)

    def flush(self) -> None:
        """Bring the cached surface up to date with the run."""
        full, dirty = self.painter.take_dirty()
        if full:
            self.full_repaint()
        elif dirty:
            self.paint(dirty)

    # --------------------------------------------------------------- overlays
    def draw(self, target: pygame.Surface) -> None:
        target.blit(self.surface, self.rect)

    def draw_cells(
        self, target: pygame.Surface, cells: tuple[Cell, ...], color: style.Color, inset: float = 0.18
    ) -> None:
        cs = self.cs
        k = max(0, int(cs * inset)) if len(cells) <= 4 else max(0, int(cs * 0.3))
        for cell in cells:
            x, y = self.cell_center(cell)
            rect = pygame.Rect(0, 0, cs - 2 * k, cs - 2 * k)
            rect.center = (x, y)
            pygame.draw.rect(target, color, rect, border_radius=max(1, rect.w // 3))

    def draw_marker(self, target: pygame.Surface, cell: Cell, color: style.Color) -> None:
        x, y = self.cell_center(cell)
        radius = max(3, int(self.cs * 0.42))
        pygame.draw.circle(target, style.OUTLINE, (x, y), radius + 2)
        pygame.draw.circle(target, color, (x, y), radius)
        pygame.draw.circle(target, (255, 255, 255), (x, y), max(1, radius // 3))

    def draw_tag(self, target: pygame.Surface, cell: Cell, label: str, color: style.Color) -> None:
        """A small pill label (e.g. START / GOAL) next to ``cell``, kept inside the view."""
        surf = style.text(label, 12, style.OUTLINE)
        w, h = surf.get_width() + 10, surf.get_height() + 2
        x, y = self.cell_center(cell)
        gap = max(4, int(self.cs * 0.42)) + 4
        tag = pygame.Rect(0, 0, w, h)
        tag.midleft = (x + gap, y)
        if tag.right > self.rect.right - 2:
            tag.midright = (x - gap, y)
        tag.clamp_ip(self.rect)
        pygame.draw.rect(target, style.OUTLINE, tag.inflate(4, 4), border_radius=7)
        pygame.draw.rect(target, color, tag, border_radius=6)
        target.blit(surf, surf.get_rect(center=(tag.centerx, tag.centery + 1)))

    def draw_path(self, target: pygame.Surface, path: tuple[Cell, ...], color: style.Color, progress: float) -> None:
        if len(path) < 2 or progress <= 0:
            return
        n = max(2, int(len(path) * min(1.0, progress)))
        points = [self.cell_center(c) for c in path[:n]]
        # Joints only where the path turns (plus the ends) keep wide lines tidy and cheap.
        joints = [points[0], points[-1]]
        joints += [
            b for a, b, c in zip(points, points[1:], points[2:], strict=False) if (a[0] == b[0]) != (b[0] == c[0])
        ]
        width = max(2, self.cs // 3)
        for w, col in ((width + 4, style.OUTLINE), (width, color)):
            pygame.draw.lines(target, col, False, points, w)
            if w > 3:
                for p in joints:
                    pygame.draw.circle(target, col, p, w // 2)
