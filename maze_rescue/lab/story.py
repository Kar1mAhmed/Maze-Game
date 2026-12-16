"""Plain-English story for the Algorithm Lab: phases, narration and the results summary.

Everything a viewer reads (step names, captions, solver one-liners, award
titles and the generated results sentence) is produced here, without pygame,
so the wording and the award logic are unit-tested directly.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from enum import Enum
from typing import Protocol

from maze_rescue.algorithms.registry import GENERATORS, SOLVERS


class Phase(Enum):
    BUILD = "build"
    """A generator is carving the maze."""
    READY = "ready"
    """Maze built, racers on the start line (autoplay counts down)."""
    RACE = "race"
    """Solvers advance in lockstep, one cell each per tick."""
    RESULTS = "results"
    """Everyone finished: awards and summary."""


STEPS: tuple[str, ...] = ("Build a maze", "Race the algorithms", "Compare results")
"""The three steps shown at the top of the Lab."""

STEP_OF: dict[Phase, int] = {Phase.BUILD: 0, Phase.READY: 1, Phase.RACE: 1, Phase.RESULTS: 2}


# ------------------------------------------------------------------ solvers
SHORT_NAMES: dict[str, str] = {
    "bfs": "BFS",
    "dfs": "DFS",
    "astar": "A*",
    "dijkstra": "Dijkstra",
    "greedy": "Greedy",
    "bidirectional": "Bidirectional BFS",
    "wall_follower": "Wall Follower",
}

ONE_LINERS: dict[str, str] = {
    "bfs": "Spreads out evenly in every direction",
    "dfs": "Follows one corridor, then backtracks",
    "astar": "Guided by a sense of direction",
    "dijkstra": "Like BFS, but steers around mud",
    "greedy": "Rushes at the goal; route can be long",
    "bidirectional": "Searches from both ends at once",
    "wall_follower": "Keeps one hand on the wall",
}
"""Card text: what each solver does, in under ~38 characters and no jargon."""

EXPLAINERS: dict[str, str] = {
    "bfs": "BFS checks every direction evenly, ring by ring, so the first route it finds is the shortest.",
    "dfs": "DFS follows one corridor as far as it can, then backtracks. It can get lucky, "
    "but its route is rarely the shortest.",
    "astar": "A* uses a sense of direction toward the goal, so it wastes fewer steps and still finds the "
    "shortest route.",
    "dijkstra": "Dijkstra always extends the cheapest route found so far, so it finds the cheapest path even "
    "through mud.",
    "greedy": "Greedy heads straight for the goal. Quick when the way is clear, but its route can be long.",
    "bidirectional": "Bidirectional BFS searches from START and from GOAL at once and stops where the two searches "
    "meet.",
    "wall_follower": "The Wall Follower keeps one hand on the wall, like a person lost in a maze: simple, but slow.",
}


def short_name(key: str) -> str:
    if key in SHORT_NAMES:
        return SHORT_NAMES[key]
    return SOLVERS[key].name if key in SOLVERS else key


def one_liner(key: str) -> str:
    if key in ONE_LINERS:
        return ONE_LINERS[key]
    desc = SOLVERS[key].description if key in SOLVERS else ""
    return desc.split(";")[0].split(".")[0]


def explainer(key: str) -> str:
    if key in EXPLAINERS:
        return EXPLAINERS[key]
    return f"{short_name(key)}: {SOLVERS[key].description}" if key in SOLVERS else key


# --------------------------------------------------------------- generators
GENERATOR_STORIES: dict[str, str] = {
    "prim": "Prim's algorithm grows the maze outward from one cell. Gold cells are candidates it can expand into; "
    "it picks one at random each time.",
    "backtracker": "The Recursive Backtracker digs a tunnel (pink square) until it hits a dead end, then backs up "
    "and branches off. That makes long, winding corridors.",
    "kruskal": "Kruskal's algorithm knocks down random walls, but only between areas that are not connected yet, "
    "so the maze never gets a loop.",
    "aldous_broder": "Aldous-Broder wanders completely at random (pink square) and digs into every cell it has "
    "never seen. Perfectly fair, but slow to finish.",
    "wilson": "Wilson's algorithm sends out random walks (gold) that erase their own loops, then adds each "
    "finished walk to the maze.",
    "binary_tree": "Binary Tree visits every cell and flips a coin: open the wall up, or to the right. Fast, but "
    "the maze leans diagonally.",
    "sidewinder": "Sidewinder works row by row: it carves runs to the right, then links each run upward once.",
    "eller": "Eller's algorithm builds the maze one row at a time, remembering which cells are already connected.",
    "hunt_and_kill": "Hunt-and-Kill digs a random tunnel (pink square) until it is stuck, then scans for a new "
    "place to continue.",
    "recursive_division": "Recursive Division starts with one big empty room and keeps splitting it with walls "
    "that each have a single gap.",
}


def generator_story(key: str) -> str:
    if key in GENERATOR_STORIES:
        return GENERATOR_STORIES[key]
    info = GENERATORS.get(key)
    return f"{info.name}: {info.description}" if info else key


# ------------------------------------------------------------------ summary
class RaceResult(Protocol):
    """What the summary needs from a racer (``runner.ResultRow`` fits)."""

    key: str
    found: bool
    visited: int
    path_length: int
    path_cost: int


@dataclass(frozen=True)
class Award:
    title: str
    """e.g. "Shortest path", "Cheapest path", "Fewest cells explored"."""
    winners: tuple[str, ...]
    value: int
    detail: str
    """The value in words, e.g. "40 steps", "cost 95", "120 cells"."""


@dataclass(frozen=True)
class Summary:
    route: Award | None
    explored: Award | None
    sentence: str
    longer_pct: dict[str, int]
    """For each finisher: how much worse its route is than the best, in percent (0 for the winners)."""


def _pct(worse: int, better: int) -> int:
    return round((worse - better) / better * 100) if better else 0


def join_names(names: Sequence[str]) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + " and " + names[-1]


def route_metric(row: RaceResult, weighted: bool) -> int:
    return row.path_cost if weighted else row.path_length


def route_detail(value: int, weighted: bool) -> str:
    return f"cost {value}" if weighted else f"{value} steps"


def summarize(rows: Iterable[RaceResult], *, weighted: bool) -> Summary:
    """Pick the awards and write one honest summary of a finished race.

    The route award goes to the shortest (or, with mud, cheapest) route. Exploring
    fewer cells is a separate award and never makes a longer route the winner.
    """
    rows = list(rows)
    finishers = [r for r in rows if r.found]
    lost = [r for r in rows if not r.found]
    if not finishers:
        return Summary(None, None, "No algorithm reached the goal.", {})

    order = {r.key: i for i, r in enumerate(rows)}
    best = min(route_metric(r, weighted) for r in finishers)
    best_rows = [r for r in finishers if route_metric(r, weighted) == best]
    # The headline goes to the best-route finder that explored the least.
    best_rows.sort(key=lambda r: (r.visited, order[r.key]))
    lead = best_rows[0]
    fewest = min(r.visited for r in finishers)
    explore_rows = [r for r in finishers if r.visited == fewest]

    route_award = Award(
        "Cheapest path" if weighted else "Shortest path",
        tuple(r.key for r in best_rows),
        best,
        route_detail(best, weighted),
    )
    explore_award = Award("Fewest cells explored", tuple(r.key for r in explore_rows), fewest, f"{fewest} cells")
    longer = {r.key: _pct(route_metric(r, weighted), best) for r in finishers}

    noun = "cheapest route" if weighted else "shortest route"
    value = route_detail(best, weighted)
    parts: list[str] = []
    if len(best_rows) == 1:
        head = f"{short_name(lead.key)} found the {noun} ({value})"
    else:
        both = "both" if len(best_rows) == 2 else "all"
        head = f"{join_names([short_name(r.key) for r in best_rows])} {both} found the {noun} ({value})"

    # Compare the lead's effort with the hardest-working other finder of the best route,
    # or (if it found it alone) with the hardest-working finisher overall.
    rivals = [r for r in best_rows[1:] if r.visited > lead.visited]
    if not rivals and len(best_rows) == 1:
        rivals = [r for r in finishers if r is not lead and r.visited > lead.visited]
    if rivals:
        rival = max(rivals, key=lambda r: (r.visited, -order[r.key]))
        fewer = round((rival.visited - lead.visited) / rival.visited * 100)
        rival_name = short_name(rival.key)
        effort = f"explored {fewer}% fewer cells than {rival_name}" if fewer else "explored slightly fewer cells"
        if len(best_rows) == 1:
            head += f" and {effort}"
        else:
            head += f", but {short_name(lead.key)} {effort}"
    elif len(best_rows) > 1 and len({r.visited for r in best_rows}) == 1:
        head += " after exploring the same number of cells"
    parts.append(head + ".")

    worse = sorted((r for r in finishers if route_metric(r, weighted) > best), key=lambda r: (r.visited, order[r.key]))
    for r in worse[:2]:
        pct = longer[r.key]
        amount = f"{pct}%" if pct else "slightly"
        tail = f"its route cost {amount} more" if weighted else f"its route was {amount} longer"
        name = short_name(r.key)
        if r.visited * 5 <= lead.visited * 4:
            parts.append(f"{name} finished sooner (only {r.visited} cells explored), but {tail}.")
        elif r.visited < lead.visited:
            parts.append(f"{name} finished slightly sooner, but {tail}.")
        else:
            parts.append(f"{name} also reached the goal, but {tail}.")
    for r in lost:
        parts.append(f"{short_name(r.key)} never reached the goal.")
    return Summary(route_award, explore_award, " ".join(parts), longer)


# ---------------------------------------------------------------- narration
RACE_INTRO = (
    "Each algorithm explores one cell per tick. Shaded cells show where it has looked: darker means earlier. "
    "White dots are the cells it plans to check next."
)
MUD_NOTE = "Brown mud cells cost more to cross, so the cheapest route is not always the shortest one."


def narrate(
    phase: Phase,
    *,
    generator: str,
    racers: Sequence[str],
    mud: bool = False,
    loops: bool = True,
    countdown: float | None = None,
    finished: Sequence[str] = (),
    elapsed: float = 0.0,
    summary: Summary | None = None,
) -> str:
    """The caption for the current moment, in plain English."""
    if phase is Phase.BUILD:
        return generator_story(generator)
    names = join_names([short_name(k) for k in racers])
    if phase is Phase.READY:
        who = f"{names} will race" if len(racers) > 1 else f"{names} will search"
        text = f"The maze is ready. {who} from START to GOAL on identical copies of it."
        if loops:
            text += " A few extra openings mean there is more than one route."
        if mud:
            text += " Mud makes some cells cost more."
        if countdown is not None:
            text += f" Starting in {max(1, math.ceil(countdown))}..."
        return text
    if phase is Phase.RACE:
        if finished and len(finished) < len(racers):
            done = join_names([short_name(k) for k in finished])
            verb = "has" if len(finished) == 1 else "have"
            waiting = [k for k in racers if k not in finished]
            left = join_names([short_name(k) for k in waiting])
            be = "is" if len(waiting) == 1 else "are"
            return (
                f"{done} {verb} reached the goal; {left} {be} still searching. "
                "Shaded cells show where each one has looked: darker means earlier."
            )
        lines = [RACE_INTRO]
        if mud:
            lines.append(MUD_NOTE)
        lines += [explainer(k) for k in racers]
        return lines[int(elapsed / 5.0) % len(lines)]
    if summary is not None:
        return summary.sentence
    return "Race finished."


def legend(phase: Phase, *, mud: bool, has_frontier: bool, has_head: bool, prefilled: bool) -> list[str]:
    """Which legend entries apply right now (keys understood by the scene)."""
    if phase is Phase.BUILD:
        items = []
        if has_head:
            items.append("digger")
        if has_frontier:
            items.append("candidate")
        items.append("built")
        if not prefilled:
            items.append("rock")
        return items
    items = ["start", "goal"]
    if phase is Phase.RACE:
        items += ["explored", "next", "now"]
    elif phase is Phase.RESULTS:
        items += ["explored", "route"]
    if mud:
        items.append("mud")
    return items
