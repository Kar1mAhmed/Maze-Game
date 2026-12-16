"""A playable level: maze geometry, walls, kids, the player and solver powers.

Rendering is bounded by the screen, not the maze: the static floor and walls
are drawn into small square *chunks* on demand and kept in a fixed-size LRU
cache, and only chunks that intersect the camera view are blitted. A 60x60
maze no longer needs a ~3.8k x 3.8k px surface (60 MB) in memory.
"""

from __future__ import annotations

import math
import random
from collections import OrderedDict

import pygame

from maze_rescue import assets
from maze_rescue.algorithms import SOLVERS
from maze_rescue.config import TILE, WALL, Settings
from maze_rescue.core.maze import Cell, Direction, Maze
from maze_rescue.game.player import Player
from maze_rescue.game.power import Power
from maze_rescue.ui import theme

MARGIN = WALL
KID_SIZE = 30
CHUNK_CELLS = 4
CHUNK_PX = CHUNK_CELLS * TILE  # 256 px squares
MAX_CHUNKS = 40
"""Chunk cache size. A 1280x720 view touches at most 6x4 = 24 chunks; 40 x 256 KB = 10 MB worst case."""


class Level:
    def __init__(self, settings: Settings, seed: int | None = None) -> None:
        from maze_rescue.algorithms import generate_maze

        self.rng = random.Random(seed)
        self.maze: Maze = generate_maze(
            settings.rows,
            settings.cols,
            settings.generator,
            seed=self.rng.randrange(2**32),
            braid=settings.braid,
        )
        self.start: Cell = (0, 0)
        self.bomb_cell: Cell = (self.maze.rows // 2, self.maze.cols // 2)
        candidates = [c for c in self.maze.cells() if c not in (self.start, self.bomb_cell)]
        count = min(settings.kids, len(candidates))
        self.kids: dict[Cell, pygame.Surface] = {
            cell: assets.image(f"kid-{self.rng.randrange(4)}.png", (KID_SIZE, KID_SIZE))
            for cell in self.rng.sample(candidates, count)
        }
        self.kid_phase = {cell: self.rng.random() * math.tau for cell in self.kids}
        self.total_kids = count
        self.rescued = 0
        self.time = 0.0

        self.width = self.maze.cols * TILE + 2 * MARGIN
        self.height = self.maze.rows * TILE + 2 * MARGIN
        self._wall_buckets: dict[Cell, list[pygame.Rect]] = {c: [] for c in self.maze.cells()}
        self._build_walls()
        self._chunks: OrderedDict[tuple[int, int], pygame.Surface] = OrderedDict()

        self.player = Player(self.cell_center(self.start))
        self.overlay: Power | None = None
        self.rescue_sound = assets.sound("kid_sound.ogg", 0.6)  # loaded (web: fetched) now, not on first rescue

    # ----------------------------------------------------------------- geometry
    def cell_rect(self, cell: Cell) -> pygame.Rect:
        row, col = cell
        return pygame.Rect(MARGIN + col * TILE, MARGIN + row * TILE, TILE, TILE)

    def cell_center(self, cell: Cell) -> tuple[int, int]:
        row, col = cell
        return (MARGIN + col * TILE + TILE // 2, MARGIN + row * TILE + TILE // 2)

    def cell_at(self, pos: tuple[float, float]) -> Cell:
        col = int((pos[0] - MARGIN) // TILE)
        row = int((pos[1] - MARGIN) // TILE)
        return (min(max(row, 0), self.maze.rows - 1), min(max(col, 0), self.maze.cols - 1))

    @property
    def player_cell(self) -> Cell:
        return self.cell_at(self.player.hitbox.center)

    def visible_cells(self, offset: tuple[float, float], view: pygame.Rect) -> tuple[Cell, Cell]:
        """Top-left and bottom-right cells (inclusive) that intersect ``view`` for a camera ``offset``."""
        ox, oy = offset
        top_left = self.cell_at((view.left - ox, view.top - oy))
        bottom_right = self.cell_at((view.right - 1 - ox, view.bottom - 1 - oy))
        return top_left, bottom_right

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

    # ------------------------------------------------------------ static chunks
    @property
    def chunk_grid(self) -> tuple[int, int]:
        """Number of chunk (rows, cols) covering the level."""
        return math.ceil(self.height / CHUNK_PX), math.ceil(self.width / CHUNK_PX)

    def chunk(self, key: tuple[int, int]) -> pygame.Surface:
        """The pre-rendered floor + walls for chunk ``(row, col)``, from the LRU cache."""
        surf = self._chunks.get(key)
        if surf is not None:
            self._chunks.move_to_end(key)
            return surf
        surf = self._render_chunk(key)
        self._chunks[key] = surf
        if len(self._chunks) > MAX_CHUNKS:
            self._chunks.popitem(last=False)
        return surf

    def _render_chunk(self, key: tuple[int, int]) -> pygame.Surface:
        crow, ccol = key
        x0, y0 = ccol * CHUNK_PX, crow * CHUNK_PX
        w, h = min(CHUNK_PX, self.width - x0), min(CHUNK_PX, self.height - y0)
        surf = pygame.Surface((w, h))
        if pygame.display.get_surface() is not None:
            surf = surf.convert()
        surf.fill(theme.FLOOR)
        # Cells whose floor or walls can reach into this chunk (walls overhang by half their width).
        rows = range(max(0, (y0 - MARGIN) // TILE - 1), min(self.maze.rows, (y0 + h - MARGIN) // TILE + 2))
        cols = range(max(0, (x0 - MARGIN) // TILE - 1), min(self.maze.cols, (x0 + w - MARGIN) // TILE + 2))
        for r in rows:
            for c in cols:
                if (r + c) % 2:
                    surf.fill(theme.FLOOR_ALT, self.cell_rect((r, c)).move(-x0, -y0))
        walls = [rect.move(-x0, -y0) for r in rows for c in cols for rect in self._wall_buckets[(r, c)]]
        for rect in walls:  # soft drop shadow under every wall
            surf.fill(theme.WALL_SHADOW, rect.move(2, 3))
        for rect in walls:
            surf.fill(theme.WALL, rect)
        return surf

    @property
    def cached_chunk_bytes(self) -> int:
        return sum(s.get_width() * s.get_height() * s.get_bytesize() for s in self._chunks.values())

    # ----------------------------------------------------------------- gameplay
    @property
    def done(self) -> bool:
        return not self.kids

    def update(self, dt: float, keys: pygame.key.ScancodeWrapper) -> bool:
        """Advance one frame. Returns True if a kid was rescued this frame."""
        self.time += dt
        if self.overlay is not None:
            self.overlay.update(dt)
        self.player.update(dt, keys, self)
        hitbox = self.player.hitbox
        # Kids sit at cell centres and the hitbox is smaller than a tile, so only the 3x3 cells
        # around the hero can touch it: no need to test every kid every frame.
        row, col = self.cell_at(hitbox.center)
        for cell in [(r, c) for r in (row - 1, row, row + 1) for c in (col - 1, col, col + 1)]:
            if cell not in self.kids:
                continue
            kid_rect = pygame.Rect(0, 0, KID_SIZE, KID_SIZE)
            kid_rect.center = self.cell_center(cell)
            if hitbox.colliderect(kid_rect):
                del self.kids[cell]
                self.rescued += 1
                self.rescue_sound.play()
                self.clear_overlay()
                return True
        return False

    # ------------------------------------------------------------- path powers
    @property
    def overlay_key(self) -> str | None:
        return self.overlay.key if self.overlay is not None else None

    def clear_overlay(self) -> None:
        self.overlay = None

    def toggle_path(self, solver_key: str) -> Power | None:
        """Show (or hide) how a solver finds its way from the player to the nearest kid."""
        if self.overlay_key == solver_key or not self.kids or solver_key not in SOLVERS:
            self.clear_overlay()
            return None
        self.overlay = Power.run(self.maze, self.player_cell, self.kids.keys(), solver_key)
        return self.overlay

    # ------------------------------------------------------------------ drawing
    def camera_offset(self, view: pygame.Rect) -> pygame.Vector2:
        """Top-left of the level in screen space: follow the player, clamp to edges."""

        def axis(level_size: int, view_size: int, target: float) -> float:
            if level_size <= view_size:
                return (view_size - level_size) / 2
            return -min(max(target - view_size / 2, 0), level_size - view_size)

        cx, cy = self.player.hitbox.center
        return pygame.Vector2(
            round(view.x + axis(self.width, view.w, cx)), round(view.y + axis(self.height, view.h, cy))
        )

    def draw(self, surface: pygame.Surface, view: pygame.Rect) -> None:
        offset = self.camera_offset(view)
        ox, oy = int(offset.x), int(offset.y)
        clip = surface.get_clip()
        surface.set_clip(view)

        # Static maze: blit only the chunks under the view.
        chunk_rows, chunk_cols = self.chunk_grid
        r0 = max(0, (view.top - oy) // CHUNK_PX)
        r1 = min(chunk_rows - 1, (view.bottom - 1 - oy) // CHUNK_PX)
        c0 = max(0, (view.left - ox) // CHUNK_PX)
        c1 = min(chunk_cols - 1, (view.right - 1 - ox) // CHUNK_PX)
        surface.fblits(
            [
                (self.chunk((r, c)), (ox + c * CHUNK_PX, oy + r * CHUNK_PX))
                for r in range(r0, r1 + 1)
                for c in range(c0, c1 + 1)
            ]
        )

        if self.overlay is not None:
            self.overlay.draw(surface, self, (ox, oy), view)

        bomb = assets.image("time-bomb.png", (36, 36))
        bx, by = self.cell_center(self.bomb_cell)
        surface.blit(bomb, bomb.get_rect(center=(bx + ox, by + oy)))
        local_view = view.move(-ox, -oy).inflate(TILE, TILE)
        for cell, img in self.kids.items():
            cx, cy = self.cell_center(cell)
            if not local_view.collidepoint(cx, cy):
                continue
            bob = round(3 * math.sin(self.time * 4 + self.kid_phase[cell]))
            shadow = pygame.Rect(0, 0, 22, 6)
            shadow.center = (cx + ox, cy + oy + KID_SIZE // 2 + 2)
            pygame.draw.ellipse(surface, theme.WALL_SHADOW, shadow)
            surface.blit(img, img.get_rect(center=(cx + ox, cy + oy + bob)))
        self.player.draw(surface, offset)
        surface.set_clip(clip)
