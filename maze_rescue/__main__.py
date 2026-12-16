"""Entry point: ``python -m maze_rescue`` or the ``maze-rescue`` console script."""

import asyncio


def main() -> None:
    from maze_rescue.app import App

    asyncio.run(App().run())


if __name__ == "__main__":
    main()
