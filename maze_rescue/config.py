"""Game settings and tunable constants."""

from __future__ import annotations

import sys
from dataclasses import dataclass

IS_WEB = sys.platform == "emscripten"
"""Running in the browser (pygbag / WebAssembly)."""

WINDOW_SIZE = (1280, 720)
FPS = 60
TILE = 64
WALL = 6

ROWS_RANGE = (5, 60)
COLS_RANGE = (5, 60)
KIDS_RANGE = (1, 20)
BOMB_RANGE = (10, 600)


@dataclass
class Settings:
    rows: int = 12
    cols: int = 16
    kids: int = 3
    bomb_time: int | None = None
    """Seconds on the bomb timer, or ``None`` to scale with maze size."""
    generator: str = "backtracker"
    braid: float = 0.15
    """Fraction of dead ends opened into loops, so different solvers find different routes."""
    music: bool = True

    def level_time(self) -> int:
        if self.bomb_time is not None:
            return self.bomb_time
        return self.kids * 10 + self.rows + self.cols
