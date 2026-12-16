"""The audio facade: desktop mixer backend and the browser backend (driven through a fake JS bridge)."""

from __future__ import annotations

import json
import re

import pygame
import pytest

from maze_rescue import assets, audio
from maze_rescue.app import App
from maze_rescue.config import Settings


class FakeWindow:
    """Stands in for pygbag's ``platform.window``: records every ``eval`` instead of running JS."""

    def __init__(self, fail: bool = False) -> None:
        self.scripts: list[str] = []
        self.fail = fail

    def eval(self, source: str) -> None:
        if self.fail:
            raise RuntimeError("no JS bridge")
        self.scripts.append(source)

    def calls(self) -> list[tuple[str, list[object]]]:
        """``MRAudio.<method>(<json args>)`` calls, decoded."""
        out = []
        for src in self.scripts:
            m = re.fullmatch(r"window\.MRAudio && window\.MRAudio\.(\w+)\((.*)\)", src)
            if m:
                out.append((m.group(1), json.loads(f"[{m.group(2)}]")))
        return out


class Recorder:
    """A backend that only records what the game asked for."""

    def __init__(self) -> None:
        self.log: list[tuple] = []

    def init(self) -> None:
        self.log.append(("init",))

    def play_music(self, name: str, volume: float, loop: bool = True) -> None:
        self.log.append(("play_music", name, volume, loop))

    def stop_music(self) -> None:
        self.log.append(("stop_music",))

    def pause_all(self) -> None:
        self.log.append(("pause_all",))

    def resume_all(self) -> None:
        self.log.append(("resume_all",))

    def sfx(self, name: str, volume: float) -> audio._SilentSound:
        self.log.append(("sfx", name, volume))
        return audio._SilentSound()


@pytest.fixture(autouse=True)
def _restore_backend():
    yield
    audio.init(audio.MixerBackend())


@pytest.fixture
def web():
    win = FakeWindow()
    backend = audio.init(audio.WebBackend(win))
    return win, backend


# ----------------------------------------------------------------------- web
def test_web_init_installs_the_js_helper_once(web):
    win, backend = web
    assert backend.ready
    assert win.scripts == [audio.WEB_HELPER_JS]
    assert "window.MRAudio = A" in audio.WEB_HELPER_JS


def test_web_music_uses_relative_urls_and_per_track_volume(web):
    win, _ = web
    audio.play_music(audio.MENU_THEME)
    audio.play_music(audio.GAME_MUSIC)
    audio.play_music("other.ogg", 0.5, loop=False)
    audio.stop_music()
    assert win.calls() == [
        ("playMusic", ["sounds/menu_theme.ogg", 0.3, 1]),
        ("playMusic", ["sounds/background.ogg", 0.1, 1]),
        ("playMusic", ["sounds/other.ogg", 0.5, 0]),
        ("stopMusic", []),
    ]


def test_web_pause_and_resume(web):
    win, _ = web
    audio.pause_all()
    audio.resume_all()
    assert win.calls() == [("pauseAll", []), ("resumeAll", [])]


def test_web_sfx_preloads_and_plays(web):
    win, _ = web
    snd = audio.sfx("kid_sound.ogg", 0.6)
    assert audio.sfx("kid_sound.ogg", 0.6) is snd  # cached: one preload per effect
    snd.play()
    snd.stop()
    assert win.calls() == [
        ("preload", ["sounds/kid_sound.ogg"]),
        ("sfxPlay", ["sounds/kid_sound.ogg", 0.6]),
        ("sfxStop", ["sounds/kid_sound.ogg"]),
    ]


def test_web_assets_sound_goes_through_the_facade(web):
    win, _ = web
    assets.sound("Last_beb.ogg", 0.15).play()
    assert ("sfxPlay", ["sounds/Last_beb.ogg", 0.15]) in win.calls()


def test_web_without_bridge_is_silent_not_fatal():
    win = FakeWindow(fail=True)
    backend = audio.init(audio.WebBackend(win))
    assert not backend.ready
    audio.play_music(audio.MENU_THEME)
    audio.sfx("kid_sound.ogg").play()
    audio.pause_all()
    audio.resume_all()
    audio.stop_music()


def test_web_bridge_error_after_init_is_swallowed(web):
    win, _ = web
    win.fail = True
    audio.play_music(audio.MENU_THEME)  # must not raise


def test_init_picks_web_backend_in_browser(monkeypatch):
    win = FakeWindow()
    monkeypatch.setattr(audio, "IS_WEB", True)
    monkeypatch.setattr(audio, "_browser_window", lambda: win)
    assert isinstance(audio.init(), audio.WebBackend)
    assert win.scripts == [audio.WEB_HELPER_JS]


def test_init_picks_mixer_on_desktop(monkeypatch):
    monkeypatch.setattr(audio, "IS_WEB", False)
    assert isinstance(audio.init(), audio.MixerBackend)


def test_web_js_helper_handles_autoplay_and_pause():
    js = audio.WEB_HELPER_JS
    assert "catch" in js  # a refused play() never throws
    for gesture in ("pointerdown", "keydown"):
        assert gesture in js  # queued music starts on the first gesture
    for method in ("playMusic", "stopMusic", "pauseAll", "resumeAll", "sfxPlay", "sfxStop", "preload"):
        assert f"A.{method} = function" in js


# ------------------------------------------------------------------- desktop
def test_mixer_sfx_without_mixer_is_silent():
    if pygame.mixer.get_init():
        pygame.mixer.quit()
    snd = audio.MixerBackend().sfx("kid_sound.ogg", 0.5)
    assert isinstance(snd, audio._SilentSound)
    snd.play()
    snd.stop()


def test_mixer_backend_calls_do_not_fail():
    pygame.init()
    backend = audio.init(audio.MixerBackend())
    backend.play_music(audio.MENU_THEME, 0.3)
    backend.pause_all()
    backend.resume_all()
    backend.stop_music()
    backend.sfx("missing.ogg", 1.0).play()  # missing file -> silent stand-in
    pygame.quit()


# --------------------------------------------------------------- integration
def _app(music: bool = True) -> tuple[App, Recorder]:
    app = App(Settings(rows=6, cols=7, kids=2, music=music))
    rec = Recorder()
    audio.init(rec)
    return app, rec


def test_app_music_respects_settings():
    app, rec = _app(music=False)
    app.play_music()
    assert not [e for e in rec.log if e[0] == "play_music"]
    app.settings.music = True
    app.play_music()
    app.stop_music()
    assert rec.log[-2:] == [("play_music", audio.MENU_THEME, 0.3, True), ("stop_music",)]
    pygame.quit()


def test_play_scene_routes_audio_through_the_facade():
    from maze_rescue.scenes.play import PlayScene

    app, rec = _app()
    scene = PlayScene(app, seed=1)
    app.switch(scene)
    app._apply_switch()
    assert ("play_music", audio.GAME_MUSIC, 0.1, True) in rec.log
    scene.pause()
    scene.resume()
    scene.on_exit()
    tail = [e[0] for e in rec.log[-3:]]
    assert tail == ["pause_all", "resume_all", "resume_all"]
    pygame.quit()
