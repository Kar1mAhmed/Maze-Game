"""Corner minimap: the whole maze in at most ``MAX_SIZE`` pixels, plus live markers."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from maze_rescue.config import TILE
from maze_rescue.core.maze import Direction
from maze_rescue.ui import theme

if TYPE_CHECKING:
    from maze_rescue.game.level import Level

MAX_SIZE = 180
PAD = 10
KID_COLOR = (255, 120, 170)


class Minimap:
    def __init__(self, level: Level) -> None:
        self.level = level
        maze = level.maze
        self.scale = max(2, min(MAX_SIZE // maze.cols, MAX_SIZE // maze.rows))
        self.surface = self._render()
        self._path_key: tuple | None = None
        self._path_pts: list[tuple[int, int]] = []

    def _render(self) -> pygame.Surface:
        s = self.scale
        maze = self.level.maze
        surf = pygame.Surface((maze.cols * s + 1, maze.rows * s + 1))
        surf.fill(theme.FLOOR)
        wall = theme.mix(theme.WALL, theme.FLOOR, 0.25)
        for row, col in maze.cells():
            x, y = col * s, row * s
            if maze.has_wall((row, col), Direction.S):
                pygame.draw.line(surf, wall, (x, y + s), (x + s, y + s))
            if maze.has_wall((row, col), Direction.E):
                pygame.draw.line(surf, wall, (x + s, y), (x + s, y + s))
        pygame.draw.rect(surf, wall, surf.get_rect(), width=1)
        return surf

    def to_map(self, pos: tuple[float, float]) -> tuple[int, int]:
        """Level pixel position -> minimap pixel position."""
        from maze_rescue.game.level import MARGIN

        return (round((pos[0] - MARGIN) * self.scale / TILE), round((pos[1] - MARGIN) * self.scale / TILE))

    def _path_points(self, path: tuple) -> list[tuple[int, int]]:
        """Minimap positions of a power's route, mapped once per route instead of every frame."""
        if self._path_key is not path:
            self._path_key = path
            self._path_pts = [self.to_map(self.level.cell_center(c)) for c in path]
        return self._path_pts

    def rect(self, topright: tuple[int, int]) -> pygame.Rect:
        w, h = self.surface.get_size()
        r = pygame.Rect(0, 0, w + 2 * PAD, h + 2 * PAD + 18)
        r.topright = topright
        return r

    def draw(self, surface: pygame.Surface, topright: tuple[int, int], view: pygame.Rect) -> pygame.Rect:
        panel = theme.draw_panel(surface, self.rect(topright), radius=theme.RADIUS_S + 4)
        theme.draw_text(surface, "MAP", theme.FONT_TINY, theme.MUTED, topleft=(panel.left + PAD, panel.top + 5))
        theme.draw_text(surface, "M", theme.FONT_TINY, theme.SUBTLE, topright=(panel.right - PAD, panel.top + 5))
        ox, oy = panel.left + PAD, panel.top + PAD + 18
        surface.blit(self.surface, (ox, oy))

        level = self.level
        power = level.overlay
        if power is not None and len(power.path) > 1 and power.path_progress > 0:
            n = max(2, round(len(power.path) * power.path_progress))
            pts = self._path_points(power.path)[:n]
            pygame.draw.lines(surface, power.color, False, [(x + ox, y + oy) for x, y in pts], 2)

        # Camera viewport.
        cam = level.camera_offset(view)
        tl = self.to_map((view.left - cam.x, view.top - cam.y))
        br = self.to_map((view.right - cam.x, view.bottom - cam.y))
        vp = pygame.Rect(tl[0] + ox, tl[1] + oy, br[0] - tl[0], br[1] - tl[1]).clip(
            pygame.Rect(ox, oy, *self.surface.get_size())
        )
        pygame.draw.rect(surface, theme.TEXT, vp, width=1, border_radius=2)

        dot = max(2, self.scale // 2 + 1)
        for cell in level.kids:
            x, y = self.to_map(level.cell_center(cell))
            pygame.draw.circle(surface, KID_COLOR, (x + ox, y + oy), dot)
        px, py = self.to_map(level.player.hitbox.center)
        pygame.draw.circle(surface, theme.ACCENT, (px + ox, py + oy), dot + 3)
        pygame.draw.circle(surface, theme.TEXT, (px + ox, py + oy), dot + 1)
        return panel
