"""Generate Maze Rescue's menu music: an original, seamlessly looping chiptune track.

Pure standard library (no samples, no third-party audio), so the result is
entirely original and can be released under the project's MIT licence.

    python scripts/make_music.py out.wav      # then encode to OGG, e.g. with ffmpeg
"""

from __future__ import annotations

import random
import struct
import sys
import wave

RATE = 22050
BPM = 96
BEAT = 60 / BPM
BAR = 4 * BEAT
# Am - F - C - G, twice; the second pass ends on E for a turnaround back to Am.
PROGRESSION = [
    ("A", [57, 60, 64]),
    ("F", [53, 57, 60]),
    ("C", [48, 55, 60]),
    ("G", [50, 55, 59]),
    ("A", [57, 60, 64]),
    ("F", [53, 57, 60]),
    ("C", [48, 55, 60]),
    ("E", [52, 56, 59]),
]
MELODY = [  # (bar, beat offset, length in beats, midi note) - a simple hook over the second half
    (4, 0, 1.5, 76),
    (4, 1.5, 0.5, 74),
    (4, 2, 2, 72),
    (5, 0, 1, 72),
    (5, 1, 1, 74),
    (5, 2, 2, 69),
    (6, 0, 1.5, 67),
    (6, 1.5, 0.5, 69),
    (6, 2, 2, 72),
    (7, 0, 2, 71),
    (7, 2, 2, 68),
]


def freq(note: int) -> float:
    return 440.0 * 2 ** ((note - 69) / 12)


def envelope(t: float, length: float, attack: float = 0.01, release: float = 0.08) -> float:
    if t < attack:
        return t / attack
    if t > length - release:
        return max(0.0, (length - t) / release)
    return 1.0


def square(phase: float, duty: float = 0.25) -> float:
    return 1.0 if (phase % 1.0) < duty else -1.0


def triangle(phase: float) -> float:
    p = phase % 1.0
    return 4 * p - 1 if p < 0.5 else 3 - 4 * p


def add_note(buf: list[float], start: float, length: float, note: int, wave_fn, volume: float, **env) -> None:
    f = freq(note)
    i0 = int(start * RATE)
    n = int(length * RATE)
    for i in range(n):
        if i0 + i >= len(buf):
            break
        t = i / RATE
        buf[i0 + i] += wave_fn(f * t) * envelope(t, length, **env) * volume


def render() -> list[float]:
    total = len(PROGRESSION) * BAR
    buf = [0.0] * int(total * RATE)
    rng = random.Random(1986)
    eighth = BEAT / 2
    for bar, (_, chord) in enumerate(PROGRESSION):
        t0 = bar * BAR
        root = chord[0] - 12
        # Bass: root on every beat, octave pop on the off-beats.
        for b in range(4):
            add_note(buf, t0 + b * BEAT, eighth * 0.9, root, lambda p: square(p, 0.5), 0.10)
            add_note(buf, t0 + b * BEAT + eighth, eighth * 0.8, root + 12, lambda p: square(p, 0.5), 0.05)
        # Arpeggio: chord tones up an octave, eighth notes.
        arp = [chord[0] + 12, chord[1] + 12, chord[2] + 12, chord[1] + 12]
        for k in range(8):
            add_note(buf, t0 + k * eighth, eighth * 0.85, arp[k % 4], lambda p: square(p, 0.25), 0.045)
        # Pad: soft triangle chord for the whole bar.
        for note in chord:
            add_note(buf, t0, BAR, note, triangle, 0.05, attack=0.3, release=0.3)
        # Hi-hat: short noise bursts on the off-beats.
        for b in range(4):
            start = int((t0 + b * BEAT + eighth) * RATE)
            for i in range(int(0.03 * RATE)):
                if start + i < len(buf):
                    buf[start + i] += (rng.random() * 2 - 1) * 0.03 * (1 - i / (0.03 * RATE))
    for bar, beat, beats, note in MELODY:
        add_note(buf, bar * BAR + beat * BEAT, beats * BEAT * 0.95, note, triangle, 0.11, attack=0.02, release=0.12)
    # Gentle one-pole low-pass to round off the square waves, then normalise.
    out, prev = [], 0.0
    for s in buf:
        prev += 0.35 * (s - prev)
        out.append(prev)
    mean = sum(out) / len(out)  # remove the DC offset that pulse waves introduce
    out = [s - mean for s in out]
    peak = max(abs(s) for s in out) or 1.0
    return [s / peak * 0.8 for s in out]


def main(path: str) -> None:
    samples = render()
    with wave.open(path, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(b"".join(struct.pack("<h", int(s * 32767)) for s in samples))
    print(f"wrote {path}: {len(samples) / RATE:.1f}s loop at {BPM} BPM")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "menu_theme.wav")
