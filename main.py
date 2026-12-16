"""Launcher kept at the repo root so ``python main.py`` and pygbag (web build) both work."""

import asyncio

import pygame  # noqa: F401  # pygbag decides which WebAssembly packages to ship from main.py's imports

from maze_rescue.app import App


async def main() -> None:
    await App().run()


if __name__ == "__main__":
    asyncio.run(main())
