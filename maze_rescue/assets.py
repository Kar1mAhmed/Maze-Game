"""Asset loading with caching.

Paths are resolved relative to this package, so the game works no matter
which directory it is launched from. Every image/font is loaded from
disk at most once; sounds go through :mod:`maze_rescue.audio`.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import pygame

if TYPE_CHECKING:
    from maze_rescue.audio import Sfx

ASSET_DIR = Path(__file__).resolve().parent / "assets"
FONT_FILE = ASSET_DIR / "Font" / "Righteous-Regular.ttf"


def path(*parts: str) -> str:
    return str(ASSET_DIR.joinpath(*parts))


@cache
def image(name: str, size: tuple[int, int] | None = None) -> pygame.Surface:
    """Load ``assets/Images/<name>`` (converted for fast blitting), optionally scaled."""
    surf = pygame.image.load(path("Images", name))
    if pygame.display.get_surface() is not None:
        surf = surf.convert_alpha()
    if size is not None:
        surf = pygame.transform.scale(surf, size)  # nearest-neighbour keeps pixel art crisp
    return surf


@cache
def font(size: int) -> pygame.font.Font:
    return pygame.font.Font(str(FONT_FILE), size)


def sound(name: str, volume: float = 1.0) -> Sfx:
    """A sound effect from ``assets/Sounds`` with ``.play()`` / ``.stop()`` (see :mod:`maze_rescue.audio`)."""
    from maze_rescue import audio

    return audio.sfx(name, volume)


def clear_cache() -> None:
    """Forget loaded assets (needed if pygame is re-initialised, e.g. between tests)."""
    image.cache_clear()
    font.cache_clear()
    from maze_rescue import audio

    audio.clear_cache()
