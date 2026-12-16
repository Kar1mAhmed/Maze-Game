"""Asset loading with caching.

Paths are resolved relative to this package, so the game works no matter
which directory it is launched from. Every image/sound/font is loaded from
disk at most once.
"""

from __future__ import annotations

from functools import cache
from pathlib import Path

import pygame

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


class _SilentSound:
    """Stand-in used when audio is unavailable (CI, headless, some browsers)."""

    def play(self, *args: object, **kwargs: object) -> None: ...
    def stop(self) -> None: ...
    def set_volume(self, *args: object) -> None: ...


@cache
def sound(name: str, volume: float = 1.0) -> pygame.mixer.Sound | _SilentSound:
    if not pygame.mixer.get_init():
        return _SilentSound()
    try:
        snd = pygame.mixer.Sound(path("Sounds", name))
    except (pygame.error, FileNotFoundError):
        return _SilentSound()
    snd.set_volume(volume)
    return snd


def clear_cache() -> None:
    """Forget loaded assets (needed if pygame is re-initialised, e.g. between tests)."""
    image.cache_clear()
    font.cache_clear()
    sound.cache_clear()
