"""Music and sound effects behind one small API, with a desktop and a browser backend.

* **Desktop**: ``pygame.mixer``, exactly as before.
* **Browser** (pygbag): the page's own audio engine via ``HTMLAudioElement``. Under
  pygbag, SDL's mixer decodes and mixes OGG on the main thread together with the
  Python game loop, so every slow frame starves the audio buffer and the music
  stutters. The browser decodes and plays ``<audio>`` off that thread, so it can't lag
  with the frame rate. The mixer is never initialised on the web.

The web build serves the OGG files next to ``index.html`` (``sounds/<name>``, see
``.github/workflows/pages.yml``) because the browser can't read files inside pygbag's
bundle by URL.

Browsers only allow audio after a user gesture. The loading page's "Click to play"
button is one, but if a ``play()`` is still refused the JS helper keeps the track
queued and starts it on the next click / key press, without raising anything.
"""

from __future__ import annotations

import contextlib
import json
from typing import Any, Protocol

import pygame

from maze_rescue import assets
from maze_rescue.config import IS_WEB

MENU_THEME = "menu_theme.ogg"
GAME_MUSIC = "background.ogg"
MUSIC_VOLUME = {MENU_THEME: 0.3, GAME_MUSIC: 0.1}
"""Per-track music level, so every caller plays a track at the same loudness."""
DEFAULT_MUSIC_VOLUME = 0.3
WEB_SOUND_DIR = "sounds/"
"""Where the web build serves ``assets/Sounds`` from, relative to ``index.html``."""


class Sfx(Protocol):
    def play(self) -> None: ...
    def stop(self) -> None: ...


class _SilentSound:
    """Stand-in used when audio is unavailable (CI, headless, missing file)."""

    def play(self, *args: object, **kwargs: object) -> None: ...
    def stop(self) -> None: ...
    def set_volume(self, *args: object) -> None: ...


# --------------------------------------------------------------------- desktop
class MixerBackend:
    """``pygame.mixer``: what the desktop game has always used."""

    def init(self) -> None:
        with contextlib.suppress(pygame.error):  # no audio device: sounds become no-ops
            pygame.mixer.init()

    def play_music(self, name: str, volume: float, loop: bool = True) -> None:
        if not pygame.mixer.get_init():
            return
        try:
            pygame.mixer.music.load(assets.path("Sounds", name))
            pygame.mixer.music.set_volume(volume)
            pygame.mixer.music.play(-1 if loop else 0)
        except pygame.error:
            pass

    def stop_music(self) -> None:
        if pygame.mixer.get_init():
            pygame.mixer.music.stop()

    def pause_all(self) -> None:
        if pygame.mixer.get_init():
            pygame.mixer.pause()
            pygame.mixer.music.pause()

    def resume_all(self) -> None:
        if pygame.mixer.get_init():
            pygame.mixer.unpause()
            pygame.mixer.music.unpause()

    def sfx(self, name: str, volume: float) -> Sfx:
        if not pygame.mixer.get_init():
            return _SilentSound()
        try:
            snd = pygame.mixer.Sound(assets.path("Sounds", name))
        except (pygame.error, FileNotFoundError):
            return _SilentSound()
        snd.set_volume(volume)
        return snd


# ------------------------------------------------------------------------- web
# Installed once into the page. Python only ever sends it short ``eval`` calls with
# plain strings and numbers: the most robust part of pygbag's JS bridge.
WEB_HELPER_JS = r"""
(function () {
  if (window.MRAudio) return;
  const A = { music: null, musicUrl: "", wantMusic: false, paused: false, pools: {} };
  function tryPlay(el) {
    try {
      const p = el.play();
      if (p && p.catch) p.catch(function () { /* blocked until a user gesture: retried below */ });
    } catch (e) { /* never let audio break the game */ }
  }
  A.playMusic = function (url, volume, loop) {
    if (A.music && A.musicUrl === url) {  // already the current track: keep its position
      A.music.volume = volume; A.music.loop = !!loop; A.wantMusic = true;
      if (!A.paused && A.music.paused) tryPlay(A.music);
      return;
    }
    A.stopMusic();
    const el = new Audio(url);
    el.preload = "auto"; el.loop = !!loop; el.volume = volume;
    A.music = el; A.musicUrl = url; A.wantMusic = true;
    if (!A.paused) tryPlay(el);
  };
  A.stopMusic = function () {
    A.wantMusic = false;
    if (A.music) { A.music.pause(); A.music = null; A.musicUrl = ""; }
  };
  function pool(url) {
    let p = A.pools[url];
    if (!p) {
      const el = new Audio(url); el.preload = "auto";
      p = A.pools[url] = [el];
    }
    return p;
  }
  A.preload = function (url) { pool(url); };
  A.sfxPlay = function (url, volume) {
    if (A.paused) return;
    const p = pool(url);
    let el = p.find(function (e) { return e.paused || e.ended; });
    if (!el) {
      if (p.length >= 4) return;  // enough overlapping copies of one effect
      el = p[0].cloneNode(); p.push(el);
    }
    el.volume = volume;
    try { el.currentTime = 0; } catch (e) {}
    tryPlay(el);
  };
  A.sfxStop = function (url) {
    for (const el of A.pools[url] || []) { el.pause(); el.mrResume = false; try { el.currentTime = 0; } catch (e) {} }
  };
  A.pauseAll = function () {
    A.paused = true;
    if (A.music) A.music.pause();
    for (const url in A.pools) for (const el of A.pools[url]) {
      if (!el.paused && !el.ended) { el.pause(); el.mrResume = true; }
    }
  };
  A.resumeAll = function () {
    A.paused = false;
    if (A.music && A.wantMusic) tryPlay(A.music);
    for (const url in A.pools) for (const el of A.pools[url]) {
      if (el.mrResume) { el.mrResume = false; tryPlay(el); }
    }
  };
  // Autoplay rule: a refused play() leaves the wanted track paused; start it on the next gesture.
  function onGesture() {
    if (A.music && A.wantMusic && !A.paused && A.music.paused) tryPlay(A.music);
  }
  for (const t of ["pointerdown", "keydown", "touchend"]) window.addEventListener(t, onGesture, true);
  window.MRAudio = A;
})();
"""


class _WebSfx:
    def __init__(self, backend: WebBackend, url: str, volume: float) -> None:
        self.backend, self.url, self.volume = backend, url, volume

    def play(self, *args: object, **kwargs: object) -> None:
        self.backend.call("sfxPlay", self.url, self.volume)

    def stop(self) -> None:
        self.backend.call("sfxStop", self.url)

    def set_volume(self, volume: float) -> None:
        self.volume = volume


class WebBackend:
    """Plays audio with the browser through pygbag's ``platform.window`` bridge."""

    def __init__(self, window: Any, base_url: str = WEB_SOUND_DIR) -> None:
        self.window = window
        self.base_url = base_url
        self.ready = False

    def init(self) -> None:
        try:
            self.window.eval(WEB_HELPER_JS)
            self.ready = True
        except Exception:  # no JS bridge: stay silent rather than crash
            self.ready = False

    def url(self, name: str) -> str:
        return self.base_url + name

    def call(self, method: str, *args: object) -> None:
        if not self.ready:
            return
        js_args = ", ".join(json.dumps(a) for a in args)
        with contextlib.suppress(Exception):  # audio must never break the game
            self.window.eval(f"window.MRAudio && window.MRAudio.{method}({js_args})")

    def play_music(self, name: str, volume: float, loop: bool = True) -> None:
        self.call("playMusic", self.url(name), round(float(volume), 3), 1 if loop else 0)

    def stop_music(self) -> None:
        self.call("stopMusic")

    def pause_all(self) -> None:
        self.call("pauseAll")

    def resume_all(self) -> None:
        self.call("resumeAll")

    def sfx(self, name: str, volume: float) -> Sfx:
        url = self.url(name)
        self.call("preload", url)  # fetch now so the first play has no delay
        return _WebSfx(self, url, round(float(volume), 3))


# ---------------------------------------------------------------------- facade
_backend: MixerBackend | WebBackend | None = None
_sfx_cache: dict[tuple[str, float], Sfx] = {}


def _browser_window() -> Any:
    import platform  # pygbag replaces this module with a bridge to the browser

    return platform.window


def init(backend: MixerBackend | WebBackend | None = None) -> MixerBackend | WebBackend:
    """Pick (or set) the backend and initialise it. Called once by ``App``."""
    global _backend
    if backend is None:
        if IS_WEB:
            try:
                backend = WebBackend(_browser_window())
            except Exception:
                backend = MixerBackend()
        else:
            backend = MixerBackend()
    _backend = backend
    _sfx_cache.clear()
    backend.init()
    return backend


def backend() -> MixerBackend | WebBackend:
    global _backend
    if _backend is None:  # used before App() (tests, scripts): desktop behaviour, no init
        _backend = MixerBackend()
    return _backend


def play_music(name: str, volume: float | None = None, loop: bool = True) -> None:
    """Start ``assets/Sounds/<name>`` as the music track (looping by default)."""
    if volume is None:
        volume = MUSIC_VOLUME.get(name, DEFAULT_MUSIC_VOLUME)
    backend().play_music(name, volume, loop)


def stop_music() -> None:
    backend().stop_music()


def pause_all() -> None:
    """Pause music and every playing effect (the pause menu)."""
    backend().pause_all()


def resume_all() -> None:
    backend().resume_all()


def sfx(name: str, volume: float = 1.0) -> Sfx:
    """A sound effect with ``.play()`` / ``.stop()``; loaded once per (name, volume)."""
    key = (name, volume)
    snd = _sfx_cache.get(key)
    if snd is None:
        snd = _sfx_cache[key] = backend().sfx(name, volume)
    return snd


def clear_cache() -> None:
    _sfx_cache.clear()
