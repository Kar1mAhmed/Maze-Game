"""A playable level: maze geometry, walls, kids, the player and path overlays."""

from __future__ import annotations

import random

import pygame

from maze_rescue import assets
from maze_rescue.algorithms import SOLVERS, generate_maze, solve
from maze_rescue.config import TILE, WALL, Settings
from maze_rescue.core.maze import Cell, Direction, Maze
from maze_rescue.game.player import Player
from maze_rescue.ui import theme

MARGIN = WALL
KID_SIZE = 30


class Level:
    def __init__(self, settings: Settings, seed: int | None = None) -> None:
        self.rng = random.Random(seed)
        self.maze: Maze = generate_maze(
            settings.rows,
            settings.cols,
            settings.generator,
            seed=self.rng.randrange(2**32),
            braid=settings.braid,
        )
        self.start: Cell = (0, 0)
        candidates = [c for c in self.maze.cells() if c != self.start]
        count = min(settings.kids, len(candidates))
        self.kids: dict[Cell, pygame.Surface] = {
            cell: assets.image(f"kid-{self.rng.randrange(4)}.png", (KID_SIZE, KID_SIZE))
            for cell in self.rng.sample(candidates, count)
        }
        self.total_kids = count
        self.rescued = 0
        self.bomb_cell: Cell = (self.maze.rows // 2, self.maze.cols // 2)

        self.width = self.maze.cols * TILE + 2 * MARGIN
        self.height = self.maze.rows * TILE + 2 * MARGIN
        self._wall_buckets: dict[Cell, list[pygame.Rect]] = {c: [] for c in self.maze.cells()}
        self._build_walls()
        self.background = self._render_static()

        self.player = Player(self.cell_center(self.start))
        self.overlay_key: str | None = None
        self.overlay: pygame.Surface | None = None

    # ----------------------------------------------------------------- geometry
    def cell_rect(self, cell: Cell) -> pygame.Rect:
        row, col = cell
        return pygame.Rect(MARGIN + col * TILE, MARGIN + row * TILE, TILE, TILE)

    def cell_center(self, cell: Cell) -> tuple[int, int]:
        return self.cell_rect(cell).center

    def cell_at(self, pos: tuple[float, float]) -> Cell:
        col = int((pos[0] - MARGIN) // TILE)
        row = int((pos[1] - MARGIN) // TILE)
        return (min(max(row, 0), self.maze.rows - 1), min(max(col, 0), self.maze.cols - 1))

    def _build_walls(self) -> None:
        """Turn the maze graph into wall rectangles, bucketed by the cells they touch."""
        half = WALL // 2
        for cell in self.maze.cells():
            r = self.cell_rect(cell)
            sides = []
            if self.maze.has_wall(cell, Direction.S):
                sides.append(pygame.Rect(r.left - half, r.bottom - half, TILE + WALL, WALL))
            if self.maze.has_wall(cell, Direction.E):
                sides.append(pygame.Rect(r.right - half, r.top - half, WALL, TILE + WALL))
            if cell[0] == 0:
                sides.append(pygame.Rect(r.left - half, r.top - half, TILE + WALL, WALL))
            if cell[1] == 0:
                sides.append(pygame.Rect(r.left - half, r.top - half, WALL, TILE + WALL))
            self._wall_buckets[cell].extend(sides)

    def walls_near(self, rect: pygame.Rect) -> list[pygame.Rect]:
        """Wall rects that could touch ``rect``: only the 3x3 cells around it are checked."""
        row, col = self.cell_at(rect.center)
        out: list[pygame.Rect] = []
        for r in range(row - 1, row + 2):
            for c in range(col - 1, col + 2):
                bucket = self._wall_buckets.get((r, c))
                if bucket:
                    out.extend(bucket)
        return out

    def _render_static(self) -> pygame.Surface:
        """Draw floor + walls once; every frame just blits this surface."""
        surf = pygame.Surface((self.width, self.height))
        surf.fill(theme.FLOOR)
        for bucket in self._wall_buckets.values():
            for rect in bucket:
                pygame.draw.rect(surf, theme.WALL, rect)
        return surf

    # ----------------------------------------------------------------- gameplay
    @property
    def remaining(self) -> list[Cell]:
        return list(self.kids)

    @property
    def done(self) -> bool:
        return not self.kids

    def update(self, dt: float, keys: pygame.key.ScancodeWrapper) -> bool:
        """Advance one frame. Returns True if a kid was rescued this frame."""
        self.player.update(dt, keys, self)
        for cell in list(self.kids):
            kid_rect = pygame.Rect(0, 0, KID_SIZE, KID_SIZE)
            kid_rect.center = self.cell_center(cell)
            if self.player.hitbox.colliderect(kid_rect):
                del self.kids[cell]
                self.rescued += 1
                assets.sound("kid_sound.wav", 0.6).play()
                self.clear_overlay()
                return True
        return False

    # ------------------------------------------------------------- path powers
    def clear_overlay(self) -> None:
        self.overlay_key = None
        self.overlay = None

    def toggle_path(self, solver_key: str) -> None:
        """Show (or hide) the route a solver finds from the player to the nearest kid."""
        if self.overlay_key == solver_key or not self.kids:
            self.clear_overlay()
            return
        start = self.cell_at(self.player.hitbox.center)
        result = solve(self.maze, start, self.kids.keys(), solver_key)
        self.overlay_key = solver_key
        self.overlay = self._render_path(result.path, theme.solver_color(solver_key))

    def _render_path(self, path: tuple[Cell, ...], color: tuple[int, int, int]) -> pygame.Surface:
        surf = pygame.Surface((self.width, self.height), pygame.SRCALPHA)
        n = max(len(path), 1)
        for i, cell in enumerate(path):
            alpha = int(230 - 150 * i / n)
            pygame.draw.circle(surf, (*color, alpha), self.cell_center(cell), 9)
        return surf

    # ------------------------------------------------------------------ drawing
    def camera_offset(self, view: pygame.Rect) -> pygame.Vector2:
        """Top-left of the level in screen space: follow the player, clamp to edges."""

        def axis(level_size: int, view_size: int, target: float) -> float:
            if level_size <= view_size:
                return (view_size - level_size) / 2
            return -min(max(target - view_size / 2, 0), level_size - view_size)

        cx, cy = self.player.hitbox.center
        return pygame.Vector2(view.x + axis(self.width, view.w, cx), view.y + axis(self.height, view.h, cy))

    def draw(self, surface: pygame.Surface, view: pygame.Rect) -> None:
        offset = self.camera_offset(view)
        surface.blit(self.background, offset)
        if self.overlay is not None:
            surface.blit(self.overlay, offset)
        bomb = assets.image("time-bomb.png", (36, 36))
        surface.blit(bomb, bomb.get_rect(center=self.cell_center(self.bomb_cell) + offset))
        for cell, img in self.kids.items():
            surface.blit(img, img.get_rect(center=self.cell_center(cell) + offset))
        self.player.draw(surface, offset)

    @staticmethod
    def solver_name(key: str) -> str:
        return SOLVERS[key].name
