<div align="center">

# 🧭 Maze Rescue

**A maze game and an interactive visualizer for maze generation and path-finding algorithms, written in Python and pygame.**

[![CI](https://github.com/Kar1mAhmed/Maze-Game/actions/workflows/ci.yml/badge.svg)](https://github.com/Kar1mAhmed/Maze-Game/actions/workflows/ci.yml)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](pyproject.toml)
[![pygame-ce](https://img.shields.io/badge/pygame--ce-2.4%2B-green.svg)](https://pyga.me)
[![License: MIT](https://img.shields.io/badge/license-MIT-lightgrey.svg)](LICENSE)
[![Play in browser](https://img.shields.io/badge/%E2%96%B6%20play-in%20your%20browser-ff006e.svg)](https://kar1mahmed.github.io/Maze-Game/)

[**▶ Play it in your browser**](https://kar1mahmed.github.io/Maze-Game/) · [Algorithms](#-algorithms) · [Architecture](#-architecture) · [Run locally](#-quick-start)

<img src="docs/screenshots/lab-race.gif" alt="Four path-finding algorithms racing through the same maze in the Algorithm Lab" width="760">

</div>

---

## ✨ Highlights

- **Game:** guide the hero through a randomly generated maze and rescue every kid before the bomb goes off. When you're stuck, use an algorithm "power" to animate a search and reveal the route to the nearest kid.
- **Algorithm Lab:** a guided, self-explaining visualizer. Watch one of **10 maze generators** build a maze, then race up to **4 path-finding algorithms** side by side on it. It ends with honest awards (*shortest path* vs *fewest cells explored*) and a one-sentence summary of who did best and why.
- **Mud terrain:** make some cells cost more and watch Dijkstra and A\* find the *cheapest* path while BFS only finds the *shortest*. In the screenshot below, BFS's route costs 395 against 208 for Dijkstra and A\*.
- **Runs in the browser:** the same code is compiled to WebAssembly with [pygbag](https://github.com/pygame-web/pygbag) and hosted on GitHub Pages.
- **Engineered properly:** pure-Python core with no pygame dependency, one event-stream interface shared by every algorithm, ~350 tests, and CI on Linux, Windows and macOS.

## 📸 Screenshots

| Gameplay | Solver power (animated search) |
|---|---|
| ![Gameplay](docs/screenshots/gameplay.png) | ![Solver power](docs/screenshots/gameplay-power-astar.png) |
| **Algorithm Lab: generation (Prim's)** | **Algorithm Lab: weighted terrain** |
| ![Maze generation](docs/screenshots/lab-generation.png) | ![Weighted terrain](docs/screenshots/lab-weighted.png) |
| **Menu** | **Options** |
| ![Menu](docs/screenshots/menu.png) | ![Options](docs/screenshots/options.png) |

## 🚀 Quick start

**Play online:** <https://kar1mahmed.github.io/Maze-Game/>

**Run locally** (Python 3.10+):

```bash
git clone https://github.com/Kar1mAhmed/Maze-Game.git
cd Maze-Game
pip install -e .
maze-rescue            # or: python main.py
```

<details>
<summary>Development setup</summary>

```bash
pip install -e ".[dev]"
pytest                 # ~350 tests, runs headless
ruff check . && ruff format --check .
```

</details>

## 🎮 Controls

**Game**

| Action | Keys |
|---|---|
| Move | `WASD` / arrow keys |
| Algorithm powers (animate the search to the nearest kid) | `1` BFS · `2` DFS · `3` A\* · `4` Dijkstra · `5` Greedy · `6` Bidirectional · `7` Wall follower (`Q` / `E` = BFS / DFS) |
| Pause (resume / restart / menu) | `P` / `Esc` |
| Minimap · FPS counter | `M` · `F3` |

**Algorithm Lab**: it plays the whole story on its own (① build a maze → ② race the algorithms → ③ compare results), with a plain-English caption explaining each step. One big button always shows the next action.

| Action | Keys |
|---|---|
| Next step (the big blue button) · play / pause · one tick | `Enter` · `Space` · `→` |
| Slower / faster | `-` / `+` (or Slow · Normal · Fast · Max) |
| New maze · race again on the same maze | `N` · `R` |
| Maze builder · maze size | `G` / `Shift+G` · `S` |
| Loops (extra routes) · mud (some cells cost more) | `L` · `M` |
| Add or remove a racer (up to 4) | `1`–`9` |
| Move START / GOAL | left / right click on a maze |
| Help · back to menu | `?` · `Esc` |

Every Lab control is also clickable in the side panel.

## 🧠 Algorithms

### Maze generation

Every generator produces a **perfect maze** (exactly one path between any two cells). An optional *braid* pass then removes dead ends to create loops, so different solvers find different routes.

| Algorithm | Idea | Character |
|---|---|---|
| Recursive Backtracker | Randomised DFS with an explicit stack | Long, winding corridors |
| Prim's | Grow from a seed by joining random frontier cells | Short, bushy branches |
| Kruskal's | Remove random walls that join separate sets (union-find) | Many short dead ends |
| Wilson's | Loop-erased random walks | Uniform spanning tree (unbiased) |
| Aldous–Broder | Random walk, carving into unvisited cells | Uniform spanning tree (unbiased) |
| Hunt-and-Kill | Random walk, then scan for a new starting cell | Long corridors |
| Eller's | One row at a time, tracking connected sets | Only one row of bookkeeping at a time (O(cols)); can stream endless mazes |
| Sidewinder | Runs east, each run linked north | Open top corridor |
| Binary Tree | Each cell links north or east | Strong diagonal bias |
| Recursive Division | Split open space with walls that each have one gap | Straight, boxy rooms |

### Path finding

| Algorithm | Shortest? | Uses cell costs? | Idea |
|---|:---:|:---:|---|
| Breadth-First Search | ✅ | – | Expands in rings around the start |
| Depth-First Search | ❌ | – | Follows one corridor as deep as possible |
| Dijkstra | ✅ | ✅ | Always expands the cheapest known cell |
| A\* | ✅ | ✅ | Dijkstra guided by a Manhattan-distance heuristic |
| Greedy Best-First | ❌ | – | Rushes toward whatever looks closest to the goal |
| Bidirectional BFS | ✅ | – | Searches from both ends and meets in the middle |
| Wall Follower | ❌ | – | Left-hand rule, with loop erasure |

**Benchmark:** 60×60 maze with loops, corner to corner (`maze_rescue.algorithms.solve`, median of 7 runs):

| Solver | Cells visited | Path length | Time |
|---|---:|---:|---:|
| BFS | 3063 | 209 | 23 ms |
| Dijkstra | 3063 | 209 | 18 ms |
| Bidirectional BFS | 2631 | 209 | 16 ms |
| **A\*** | **2384** | **209** | **18 ms** |
| Greedy Best-First | 303 | 241 | 3 ms |
| DFS | 353 | 273 | 3 ms |
| Wall Follower | 352 | 271 | 2 ms |

A\* visits about 22% fewer cells than BFS and still finds a shortest path. Greedy and DFS are much faster but return longer paths.

## 🏗 Architecture

```mermaid
flowchart LR
    subgraph core["core (pure Python)"]
        Maze["Maze<br/>bitmask walls, costs, braiding"]
        Step["Step events<br/>CARVE · WALL · FRONTIER · VISIT · CURRENT · PATH"]
    end
    subgraph algorithms
        Gen["10 generators"]
        Sol["7 solvers"]
        Reg["registry<br/>@register_generator / @register_solver"]
    end
    subgraph pygame layer
        App["App<br/>async main loop + scenes"]
        Game["Game scene<br/>level, player, solver powers"]
        Lab["Algorithm Lab<br/>incremental renderer"]
    end
    Gen & Sol --> Reg
    Gen & Sol -- "yield" --> Step
    Gen -- "mutates" --> Maze
    Reg --> Game & Lab
    App --> Game & Lab
```

**One interface for every algorithm.** Each generator and solver is a Python *generator function* that yields small `Step` events describing what changed:

```python
@register_solver("bfs", "Breadth-First Search", optimal=True)
def bfs(maze: Maze, start: Cell, goals: frozenset[Cell]) -> Iterator[Step]:
    ...
    yield steps.frontier(*new_cells)  # cells entered the queue
    yield steps.visit(cell)  # cell expanded
    yield steps.path(route)  # final answer
```

- The **game** runs a solver to completion in under a millisecond, or replays its events as an animation.
- The **Lab** applies events one at a time and repaints only the cells that changed, so it stays at 60 FPS on large mazes.
- The **tests** are parametrised over the registry, so a new algorithm is automatically checked for correctness: perfect mazes, valid and shortest paths, unreachable goals, determinism and 100×100 mazes.

Adding an algorithm is one decorated function plus one import line.

### Project layout

```
maze_rescue/
├── core/          # Maze model and Step events (no pygame)
├── algorithms/
│   ├── generation/  # 10 maze generators
│   ├── solving/     # 7 path-finding algorithms
│   ├── registry.py  # decorators and metadata
│   └── runner.py    # generate_maze(), solve() → SolveResult
├── game/          # level, player, collisions, chunked rendering
├── lab/           # Algorithm Lab: run state, renderer, controls
├── scenes/        # menu, options, play, results
├── ui/            # theme and widgets
└── app.py         # window, async main loop, scene switching
tests/             # pytest suite (headless via SDL dummy drivers)
```

## 🌐 Web build

The main loop is `async` and yields to the browser every frame, so the desktop code runs unchanged under WebAssembly. A GitHub Actions workflow builds it with pygbag and deploys it to GitHub Pages on every push to `main`.

## 📜 History

Maze Rescue started in 2023 as a pygame project with a playable maze, BFS/DFS hints and a menu system ([original demo video, in Arabic](https://youtu.be/hOv1X4Lt8CM)). The 2026 rewrite added the algorithm library, the Algorithm Lab, the test suite, CI and the browser build.

## Credits

- Music: "Stage Select" (menu) and "Stage 1" (gameplay) from [*Chiptune Adventures*](https://opengameart.org/content/4-chiptunes-adventure) by [Juhani Junkala](https://juhanijunkala.com/), released under [CC0](https://creativecommons.org/publicdomain/zero/1.0/).
- Font: [Righteous](https://fonts.google.com/specimen/Righteous) (SIL Open Font License).

## License

[MIT](LICENSE) © Karim Ahmed
