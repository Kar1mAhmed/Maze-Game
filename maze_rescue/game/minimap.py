"""Corner minimap: the whole maze in at most ``MAX_SIZE`` pixels, plus live markers.

It is the only thing drawn on top of the maze, so it is small, translucent and
fades further while the hero walks underneath it. The panel and walls are
rendered once into two pre-blended surfaces (normal and faded); each frame is
one blit plus a few dots.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from maze_rescue.config import TILE
from maze_rescue.core.maze import Direction
from maze_rescue.ui import theme

if TYPE_CHECKING:
    from maze_rescue.game.level import Level

MAX_SIZE = 132
PAD = 8
KID_COLOR = (255, 120, 170)
ALPHA = 205
"""Overall opacity of the minimap."""
FADED_ALPHA = 70
"""Opacity while the hero is underneath it."""


class Minimap:
    def __init__(self, level: Level) -> None:
        self.level = level
        maze = level.maze
        self.scale = max(2, min(MAX_SIZE // maze.cols, MAX_SIZE // maze.rows))
        self.surface = self._render()
        self._panels: dict[int, pygame.Surface] = {}
        self._path_key: tuple | None = None
        self._path_pts: list[tuple[int, int]] = []

    def _render(self) -> pygame.Surface:
        s = self.scale
        maze = self.level.maze
        surf = pygame.Surface((maze.cols * s + 1, maze.rows * s + 1), pygame.SRCALPHA)
        wall = (*theme.mix(theme.WALL, theme.FLOOR, 0.2), 255)
        for row, col in maze.cells():
            x, y = col * s, row * s
            if maze.has_wall((row, col), Direction.S):
                pygame.draw.line(surf, wall, (x, y + s), (x + s, y + s))
            if maze.has_wall((row, col), Direction.E):
                pygame.draw.line(surf, wall, (x + s, y), (x + s, y + s))
        pygame.draw.rect(surf, wall, surf.get_rect(), width=1)
        return surf

    def _panel(self, alpha: int) -> pygame.Surface:
        """Panel + walls blended at ``alpha``, cached per opacity."""
        panel = self._panels.get(alpha)
        if panel is None:
            w, h = self.surface.get_size()
            panel = pygame.Surface((w + 2 * PAD, h + 2 * PAD), pygame.SRCALPHA)
            rect = panel.get_rect()
            pygame.draw.rect(panel, (*theme.PANEL, 235), rect, border_radius=theme.RADIUS_S + 2)
            pygame.draw.rect(panel, (*theme.PANEL_BORDER, 220), rect, width=1, border_radius=theme.RADIUS_S + 2)
            panel.blit(self.surface, (PAD, PAD))
            panel.set_alpha(alpha)
            self._panels[alpha] = panel
        return panel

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
        r = pygame.Rect(0, 0, w + 2 * PAD, h + 2 * PAD)
        r.topright = topright
        return r

    def draw(self, surface: pygame.Surface, topright: tuple[int, int], view: pygame.Rect) -> pygame.Rect:
        level = self.level
        cam = level.camera_offset(view)
        panel = self.rect(topright)
        hero_on_screen = pygame.Rect(level.player.hitbox).move(cam.x, cam.y)
        faded = panel.inflate(24, 24).colliderect(hero_on_screen)
        surface.blit(self._panel(FADED_ALPHA if faded else ALPHA), panel)
        if faded:
            return panel  # keep the hero fully visible: skip the bright markers too
        ox, oy = panel.left + PAD, panel.top + PAD

        power = level.overlay
        if power is not None and len(power.path) > 1 and power.path_progress > 0:
            n = max(2, round(len(power.path) * power.path_progress))
            pts = self._path_points(power.path)[:n]
            pygame.draw.lines(surface, power.color, False, [(x + ox, y + oy) for x, y in pts], 2)

        # Camera viewport.
        tl = self.to_map((view.left - cam.x, view.top - cam.y))
        br = self.to_map((view.right - cam.x, view.bottom - cam.y))
        vp = pygame.Rect(tl[0] + ox, tl[1] + oy, br[0] - tl[0], br[1] - tl[1]).clip(
            pygame.Rect(ox, oy, *self.surface.get_size())
        )
        pygame.draw.rect(surface, theme.ACCENT, vp, width=1, border_radius=2)

        dot = max(2, self.scale // 3 + 1)
        for cell in level.kids:
            x, y = self.to_map(level.cell_center(cell))
            pygame.draw.circle(surface, KID_COLOR, (x + ox, y + oy), dot)
        px, py = self.to_map(level.player.hitbox.center)
        pygame.draw.circle(surface, theme.ACCENT, (px + ox, py + oy), dot + 2)
        pygame.draw.circle(surface, theme.TEXT, (px + ox, py + oy), dot)
        return panel
