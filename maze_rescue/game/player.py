"""The hero controlled by the player."""

from __future__ import annotations

from typing import TYPE_CHECKING

import pygame

from maze_rescue import assets
from maze_rescue.config import WALL

if TYPE_CHECKING:
    from maze_rescue.game.level import Level

SPRITE_SIZE = 48  # 2x the 24 px source art keeps the pixels square
HITBOX_SIZE = 34
SPEED = 300  # pixels per second
MAX_SUBSTEP = WALL - 1  # never move further than a wall is thick in one go (no tunnelling)

FACING_IMAGES = {"up": "heroN.png", "down": "hero.png", "left": "heroW.png", "right": "heroE.png"}


class Player:
    def __init__(self, center: tuple[int, int]) -> None:
        self.hitbox = pygame.Rect(0, 0, HITBOX_SIZE, HITBOX_SIZE)
        self.hitbox.center = center
        self.pos = pygame.Vector2(center)
        self.facing = "down"

    @staticmethod
    def read_direction(keys: pygame.key.ScancodeWrapper) -> pygame.Vector2:
        d = pygame.Vector2(
            (keys[pygame.K_d] or keys[pygame.K_RIGHT]) - (keys[pygame.K_a] or keys[pygame.K_LEFT]),
            (keys[pygame.K_s] or keys[pygame.K_DOWN]) - (keys[pygame.K_w] or keys[pygame.K_UP]),
        )
        return d.normalize() if d.length_squared() else d

    def update(self, dt: float, keys: pygame.key.ScancodeWrapper, level: Level) -> None:
        direction = self.read_direction(keys)
        if not direction:
            return
        if direction.y:
            self.facing = "down" if direction.y > 0 else "up"
        if direction.x:
            self.facing = "right" if direction.x > 0 else "left"

        distance = SPEED * dt
        steps = max(1, int(distance // MAX_SUBSTEP) + 1)
        for _ in range(steps):
            self._move_axis(direction.x * distance / steps, 0, level)
            self._move_axis(0, direction.y * distance / steps, level)

    def _move_axis(self, dx: float, dy: float, level: Level) -> None:
        if not dx and not dy:
            return
        self.pos.x += dx
        self.pos.y += dy
        self.hitbox.center = (round(self.pos.x), round(self.pos.y))
        for wall in level.walls_near(self.hitbox):
            if not self.hitbox.colliderect(wall):
                continue
            if dx > 0:
                self.hitbox.right = wall.left
            elif dx < 0:
                self.hitbox.left = wall.right
            elif dy > 0:
                self.hitbox.bottom = wall.top
            elif dy < 0:
                self.hitbox.top = wall.bottom
            # Only snap the axis we moved on, so sliding along walls stays smooth.
            if dx:
                self.pos.x = self.hitbox.centerx
            else:
                self.pos.y = self.hitbox.centery

    def draw(self, surface: pygame.Surface, offset: pygame.Vector2) -> None:
        cx, cy = self.hitbox.centerx + int(offset.x), self.hitbox.centery + int(offset.y)
        shadow = pygame.Rect(0, 0, 30, 8)
        shadow.center = (cx, cy + SPRITE_SIZE // 2 - 2)
        pygame.draw.ellipse(surface, (20, 21, 36), shadow)
        img = assets.image(FACING_IMAGES[self.facing], (SPRITE_SIZE, SPRITE_SIZE))
        surface.blit(img, img.get_rect(center=(cx, cy)))
