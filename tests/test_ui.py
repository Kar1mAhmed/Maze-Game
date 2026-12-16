"""Headless tests for the polished game UI: powers, pause, minimap, widgets and chunked rendering."""

import pygame
import pytest

from maze_rescue.app import App
from maze_rescue.config import Settings


@pytest.fixture
def app():
    a = App(Settings(rows=8, cols=9, kids=3, music=False))
    yield a
    pygame.quit()


def key(k):
    return pygame.event.Event(pygame.KEYDOWN, key=k, mod=0, unicode="")


def click(pos, button=1):
    return pygame.event.Event(pygame.MOUSEBUTTONDOWN, pos=pos, button=button)


def enter(app, scene):
    app.switch(scene)
    app._apply_switch()
    scene.draw(app.screen)
    return scene


# ------------------------------------------------------------------ powers
def test_power_slots_follow_order_and_skip_missing(monkeypatch):
    from maze_rescue.algorithms import SOLVERS
    from maze_rescue.game import power

    slots = power.power_slots()
    assert slots[1] == "bfs" and slots[2] == "dfs"
    for number, solver in slots.items():
        assert solver in SOLVERS
        if number <= len(power.POWER_ORDER):
            assert solver == power.POWER_ORDER[number - 1]

    monkeypatch.delitem(SOLVERS, "dfs")
    slots = power.power_slots()
    assert 2 not in slots and slots[1] == "bfs"


def test_every_power_key_has_a_distinct_colour():
    from maze_rescue.game.power import POWER_ORDER
    from maze_rescue.ui import theme

    colours = [theme.SOLVER_COLORS[k] for k in POWER_ORDER]
    assert len(set(colours)) == len(POWER_ORDER)


def test_power_records_exploration_and_animates(app):
    from maze_rescue.algorithms import solve
    from maze_rescue.game.level import Level
    from maze_rescue.game.power import EXPLORE_TIME, Power

    level = Level(app.settings, seed=5)
    power = Power.run(level.maze, level.start, level.kids.keys(), "bfs")
    expected = solve(level.maze, level.start, level.kids.keys(), "bfs")
    assert power.path == expected.path
    assert power.explored == len(power.visit_at) > 0
    assert power.stats() == f"BFS explored {power.explored} cells · path {len(power.path) - 1}"
    assert power.stats(with_name=False).startswith("explored ")
    assert max(power.visit_at.values()) < EXPLORE_TIME

    assert power.path_progress == 0 and power.explore_alpha == 1
    power.update(EXPLORE_TIME)
    assert power.path_progress == 0
    power.update(10)
    assert power.finished and power.path_progress == 1 and power.explore_alpha == 0


def test_toggle_switches_and_hides(app):
    from maze_rescue.game.level import Level

    level = Level(app.settings, seed=3)
    level.toggle_path("bfs")
    assert level.overlay_key == "bfs"
    level.toggle_path("dfs")
    assert level.overlay_key == "dfs"
    level.toggle_path("dfs")
    assert level.overlay is None
    level.toggle_path("not-a-solver")
    assert level.overlay is None


def test_number_keys_and_aliases_trigger_powers(app):
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=1))
    scene.handle_event(key(pygame.K_1))
    assert scene.level.overlay_key == "bfs"
    for _ in range(90):  # play the whole animation, drawing every frame
        scene.update(1 / 60)
        scene.draw(app.screen)
    assert scene.level.overlay.finished
    scene.handle_event(key(pygame.K_1))
    assert scene.level.overlay is None
    scene.handle_event(key(pygame.K_e))
    assert scene.level.overlay_key == "dfs"
    scene.handle_event(key(pygame.K_q))
    assert scene.level.overlay_key == "bfs"
    scene.handle_event(key(pygame.K_2))
    assert scene.level.overlay_key == "dfs"


# ------------------------------------------------------------- pause / map
def test_pause_freezes_timer_and_resumes(app):
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=1))
    scene.update(0.5)
    scene.handle_event(key(pygame.K_ESCAPE))
    assert scene.paused
    before = scene.elapsed
    for _ in range(30):
        scene.update(0.1)
        scene.draw(app.screen)
    assert scene.elapsed == before
    scene.handle_event(key(pygame.K_p))
    assert not scene.paused
    scene.update(0.1)
    assert scene.elapsed > before


def test_pause_menu_restart_and_main_menu(app):
    from maze_rescue.scenes.menu import MenuScene
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=9))
    scene.handle_event(key(pygame.K_p))
    scene.handle_event(key(pygame.K_DOWN))
    scene.handle_event(key(pygame.K_RETURN))  # Restart
    app._apply_switch()
    assert isinstance(app.scene, PlayScene) and app.scene is not scene
    assert app.scene.seed == 9 and not app.scene.paused

    scene = app.scene
    scene.handle_event(key(pygame.K_p))
    menu_button = scene.pause_menu.buttons[2]
    scene.handle_event(click(menu_button.rect.center))
    app._apply_switch()
    assert isinstance(app.scene, MenuScene)


def test_minimap_toggle(app):
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=1))
    assert scene.show_minimap
    scene.handle_event(key(pygame.K_m))
    assert not scene.show_minimap
    scene.draw(app.screen)


def test_minimap_is_small_for_big_mazes():
    from maze_rescue.game.level import Level
    from maze_rescue.game.minimap import MAX_SIZE, Minimap

    pygame.init()
    try:
        level = Level(Settings(rows=60, cols=60, kids=2), seed=1)
        w, h = Minimap(level).surface.get_size()
        assert w <= MAX_SIZE + 1 and h <= MAX_SIZE + 1
    finally:
        pygame.quit()


# --------------------------------------------------------- chunked rendering
def test_chunk_cache_is_bounded_on_max_maze():
    from maze_rescue.game import level as level_mod
    from maze_rescue.game.level import CHUNK_PX, MAX_CHUNKS, Level

    a = App(Settings(rows=60, cols=60, kids=2, music=False))
    try:
        level = Level(a.settings, seed=1)
        view = pygame.Rect(0, 64, 1280, 656)
        for row in range(0, 60, 6):
            for col in range(0, 60, 6):
                level.player.hitbox.center = level.cell_center((row, col))
                level.draw(a.screen, view)
        assert len(level._chunks) <= MAX_CHUNKS
        assert all(s.get_width() <= CHUNK_PX and s.get_height() <= CHUNK_PX for s in level._chunks.values())
        assert level.cached_chunk_bytes <= MAX_CHUNKS * CHUNK_PX * CHUNK_PX * 4
        assert not hasattr(level, "background"), "no whole-maze surface any more"
        assert level_mod.MAX_CHUNKS * CHUNK_PX**2 * 4 < 16 * 2**20
    finally:
        pygame.quit()


def test_chunks_draw_walls_across_boundaries(app):
    from maze_rescue.core.maze import Direction
    from maze_rescue.game.level import CHUNK_PX, MARGIN, Level
    from maze_rescue.ui import theme

    level = Level(Settings(rows=12, cols=12, kids=1), seed=2)

    def pixel(x, y):
        return tuple(level.chunk((y // CHUNK_PX, x // CHUNK_PX)).get_at((x % CHUNK_PX, y % CHUNK_PX)))[:3]

    assert pixel(MARGIN + 20, MARGIN) == theme.WALL  # outer top wall
    assert pixel(MARGIN, MARGIN + 20) == theme.WALL  # outer left wall
    for cell in level.maze.cells():
        right = level.cell_rect(cell).right
        if right % CHUNK_PX in (0, 1, 2) or right % CHUNK_PX >= CHUNK_PX - 3:  # wall straddles a chunk edge
            expected = theme.WALL if level.maze.has_wall(cell, Direction.E) else None
            if expected:
                assert pixel(right, level.cell_rect(cell).centery) == expected
                assert pixel(right - 1, level.cell_rect(cell).centery) == expected


# ---------------------------------------------------------------- results
def test_star_rating():
    from maze_rescue.scenes.results import stars

    assert stars(False, 10, 60) == 0
    assert stars(True, 20, 60) == 3
    assert stars(True, 45, 60) == 2
    assert stars(True, 59, 60) == 1
    assert stars(True, 10, None) == 1


def test_session_best_score(app):
    from maze_rescue.scenes.results import ResultsScene

    first = enter(app, ResultsScene(app, won=True, seconds=10, rescued=3, total=3, size=(8, 9), time_limit=40))
    assert first.new_best and app.best_score == first.score
    worse = enter(app, ResultsScene(app, won=False, seconds=40, rescued=1, total=3, size=(8, 9), time_limit=40))
    assert not worse.new_best and worse.best == first.score
    # A loss never becomes the session best, even with a high score on a huge maze.
    app.best_score = 0.0
    big_loss = enter(app, ResultsScene(app, won=False, seconds=40, rescued=19, total=20, size=(60, 60), time_limit=40))
    assert not big_loss.new_best and app.best_score == 0.0


def test_power_with_no_path_animates_without_crashing(app):
    """Regression: a solver that finds no route (e.g. wall follower on a loop island) used to crash drawing."""
    from maze_rescue.core.maze import Maze
    from maze_rescue.game.level import Level
    from maze_rescue.game.power import Power
    from maze_rescue.scenes.play import PlayScene

    sealed = Maze(3, 3)
    sealed.carve((0, 0), (0, 1))
    power = Power.run(sealed, (0, 0), [(2, 2)], "bfs")
    assert power.path == ()
    assert power.stats().endswith("no path")

    scene = enter(app, PlayScene(app, seed=1))
    level: Level = scene.level
    level.overlay = power
    for _ in range(120):  # through exploration, path phase and fade
        scene.update(1 / 60)
        scene.draw(app.screen)


# ---------------------------------------------------------------- widgets
def test_options_steppers_keyboard_and_arrows(app):
    from maze_rescue.config import KIDS_RANGE
    from maze_rescue.scenes.options import OptionsScene

    scene = enter(app, OptionsScene(app))
    kids = app.settings.kids
    scene.handle_event(key(pygame.K_DOWN))
    scene.handle_event(key(pygame.K_DOWN))
    assert scene.steppers.selected == 2
    scene.handle_event(key(pygame.K_RIGHT))
    assert app.settings.kids == kids + 1
    scene.handle_event(key(pygame.K_LEFT))
    assert app.settings.kids == kids

    rows = app.settings.rows
    first = scene.steppers.steppers[0]
    scene.handle_event(click(first.arrow_rect(1).center))
    assert app.settings.rows == rows + 5
    scene.handle_event(click(first.arrow_rect(-1).center))
    assert app.settings.rows == rows

    app.settings.kids = KIDS_RANGE[1]
    scene.steppers.select(2)
    scene.handle_event(key(pygame.K_RIGHT))  # already at the limit
    assert app.settings.kids == KIDS_RANGE[1]
    scene.draw(app.screen)


def test_button_keeps_lab_compatible_signature(app):
    from maze_rescue.ui import theme
    from maze_rescue.ui.widgets import Button

    clicks = []
    b = Button("Run", (200, 200), clicks.append, size=30, hover=theme.SUCCESS)
    b.handle_event(pygame.event.Event(pygame.MOUSEMOTION, pos=b.rect.center, rel=(0, 0), buttons=(0, 0, 0)))
    assert b.hovered
    assert b.handle_event(click(b.rect.center, 3))
    assert clicks == [3]
    b.draw(app.screen)
    for name in ("BG", "PANEL", "TEXT", "MUTED", "ACCENT", "FRONTIER", "VISITED", "CURRENT", "PATH"):
        assert hasattr(theme, name)
    assert theme.solver_color("bfs") == theme.SOLVER_COLORS["bfs"]
    theme.draw_text(app.screen, "hi", 20, center=(10, 10))


def test_menu_keyboard_navigation(app):
    from maze_rescue.scenes.menu import MenuScene
    from maze_rescue.scenes.options import OptionsScene

    scene = enter(app, MenuScene(app))
    scene.handle_event(key(pygame.K_DOWN))
    scene.handle_event(key(pygame.K_DOWN))
    scene.handle_event(key(pygame.K_RETURN))
    app._apply_switch()
    assert isinstance(app.scene, OptionsScene)


def test_fps_overlay_draws(app):
    app.show_fps = True
    app.draw_fps(app.screen)


# ------------------------------------------------------- HUD keeps the maze visible
def _view_pixels(surface, view, holes=()):
    """Bytes of ``view`` on ``surface`` with the ``holes`` rects blanked out."""
    copy = surface.subsurface(view).copy()
    for hole in holes:
        copy.fill((0, 0, 0), hole.move(-view.x, -view.y))
    return pygame.image.tobytes(copy, "RGB")


def test_hud_bars_frame_the_maze_view_without_overlap(app):
    from maze_rescue.config import WINDOW_SIZE
    from maze_rescue.scenes.play import PlayScene
    from maze_rescue.ui import hud

    scene = enter(app, PlayScene(app, seed=1))
    top = pygame.Rect(0, 0, WINDOW_SIZE[0], hud.HUD_HEIGHT)
    bottom = hud.bottom_bar_rect(WINDOW_SIZE)
    assert not scene.view.colliderect(top) and not scene.view.colliderect(bottom)
    assert scene.view.top == top.bottom and scene.view.bottom == bottom.top
    assert scene.view.w == WINDOW_SIZE[0]

    # The level itself never paints outside the view (so nothing hides under the bars).
    magenta = (255, 0, 255)
    app.screen.fill(magenta)
    scene.level.draw(app.screen, scene.view)
    for y in (top.top, top.bottom - 1, bottom.top, bottom.bottom - 1):
        for x in range(0, WINDOW_SIZE[0], 97):
            assert tuple(app.screen.get_at((x, y)))[:3] == magenta


@pytest.mark.parametrize("power", [None, pygame.K_3])
def test_only_the_minimap_draws_over_the_maze(app, power):
    from maze_rescue.config import WINDOW_SIZE
    from maze_rescue.scenes.play import PlayScene

    app.settings.rows = app.settings.cols = 20
    scene = enter(app, PlayScene(app, seed=4))
    if power is not None:
        scene.handle_event(key(power))
    for _ in range(20):
        scene.update(1 / 60)
    scene.draw(app.screen)
    full = app.screen.copy()
    app.screen.fill((0, 0, 0))
    scene.level.draw(app.screen, scene.view)
    minimap = scene.minimap.rect((scene.view.right - 16, scene.view.top + 16))
    assert minimap.w <= 160 and minimap.h <= 160
    assert _view_pixels(full, scene.view, [minimap]) == _view_pixels(app.screen, scene.view, [minimap])

    scene.handle_event(key(pygame.K_m))  # minimap off: the whole view is pure maze
    scene.draw(app.screen)
    full = app.screen.copy()
    scene.level.draw(app.screen, scene.view)
    assert _view_pixels(full, scene.view) == _view_pixels(app.screen, scene.view)
    assert WINDOW_SIZE[1] - scene.view.bottom <= 48  # the bottom bar stays slim


def test_minimap_is_translucent_and_fades_under_the_hero(app):
    from maze_rescue.game import minimap as minimap_mod
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=1))
    mm = scene.minimap
    assert minimap_mod.ALPHA < 255 and minimap_mod.FADED_ALPHA < minimap_mod.ALPHA
    topright = (scene.view.right - 16, scene.view.top + 16)
    mm.draw(app.screen, topright, scene.view)
    assert mm._panels and all(p.get_alpha() < 255 for p in mm._panels.values())
    # Walk the hero (in screen space) under the minimap: it fades out.
    cam = scene.level.camera_offset(scene.view)
    target = mm.rect(topright).center
    scene.level.player.hitbox.center = (target[0] - cam.x, target[1] - cam.y)
    mm.draw(app.screen, topright, scene.view)
    assert minimap_mod.FADED_ALPHA in mm._panels


def test_pause_renders_the_frozen_game_once(app):
    from maze_rescue.scenes.play import PlayScene

    scene = enter(app, PlayScene(app, seed=1))
    scene.handle_event(key(pygame.K_p))
    scene.draw(app.screen)
    frozen = scene._frozen
    assert frozen is not None
    scene.draw(app.screen)
    assert scene._frozen is frozen
    scene.handle_event(key(pygame.K_p))
    scene.draw(app.screen)
    assert scene._frozen is None


# ------------------------------------------------------------------ title screen
@pytest.mark.parametrize("web", [False, True])
def test_menu_layout_is_balanced_with_and_without_quit(app, monkeypatch, web):
    from maze_rescue.config import WINDOW_SIZE
    from maze_rescue.scenes import menu

    monkeypatch.setattr(menu, "IS_WEB", web)
    scene = enter(app, menu.MenuScene(app))
    for _ in range(40):  # let the entrance animation finish
        scene.update(1 / 60)
    scene.draw(app.screen)
    labels = [b.text for b in scene.buttons]
    assert labels[:3] == ["Play", "Algorithm Lab", "Options"]
    assert ("Quit" in labels) is not web
    rects = [b.rect for b in scene.buttons]
    group = rects[0].unionall(rects[1:])
    assert abs(group.centerx - WINDOW_SIZE[0] // 2) <= 2
    assert rects[0].w > max(r.w for r in rects[1:]), "Play is the primary, widest action"
    for i, a in enumerate(rects):
        assert not a.colliderect(scene.howto_rect)
        for b in rects[i + 1 :]:
            assert not a.colliderect(b)
    # The button group sits in the middle of the free space above the how-to card.
    above, below = group.top - menu.CONTENT_TOP, scene.howto_rect.top - group.bottom
    assert abs(above - below) <= 4


def test_backdrop_drift_keeps_the_window_covered():
    from maze_rescue.config import WINDOW_SIZE
    from maze_rescue.ui import backdrop

    pygame.init()
    try:
        w, h = backdrop.maze_layer().get_size()
        for t in range(0, 600, 7):
            x, y = backdrop.offset(t)
            assert x <= 0 and y <= 0 and x + w >= WINDOW_SIZE[0] and y + h >= WINDOW_SIZE[1]
        assert len(backdrop.trace_points()) > 10
    finally:
        pygame.quit()
