"""How well a background is heard in its track, a few bars at a time (spec/components/briefs.md:
REQ-ASM-22).

    uv run python scripts/heard.py BM-HITF-05 place
    uv run python scripts/heard.py BM-HITF-05 crackle --bars 16

It renders the track in SuperCollider with and without the voices that play that role,
through the mix and before the master, and tells from the two what the background adds.
For every eight bars it prints how far the background is over the level at which it can just
be heard in what the others play, how much of the time it is over it, what share of all that
is heard is its own, and how loud it and the others are. Nothing is kept: the two passes go
to a folder of their own that is gone at the end.

The ear is a model in the manner of PEAQ's (ITU-R BS.1387): bands half an ERB wide, what the
outer and the middle ear let through, a masker's reach up and down the bands and on in time,
and a threshold a few dB under it. It knows nothing of what a listener is listening for, so it
says when a background can be heard, not when somebody notices it.
docs/research/rain-and-backgrounds.md has what it found, and how it holds up.
"""

from __future__ import annotations

import argparse
import math
import sqlite3
import sys
import tempfile
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, nullcontext
from dataclasses import dataclass, replace
from pathlib import Path

import numpy as np

from mph import config
from mph.bench import audio, kit, projects, render, sc
from mph.bench.score import BEATS, ScoreError
from mph.catalogue import db
from mph.proc import Runner, SubprocessRunner

RATE = 48000  # what the model listens at
SIZE, HOP = 2048, 1024  # 43 ms of sound at a time, every 21 ms
WIDTH = 0.5  # of a band, in ERBs: the ear's own bands are one wide
LOWEST, HIGHEST = 50.0, 16000.0  # Hz
REACH_DOWN, REACH_UP = 27.0, 12.0  # dB a bark that a masker loses under its band, and over it
HOLDS_LOW_S, HOLDS_HIGH_S = 0.050, 0.012  # how long the ear holds on to a sound, by its pitch
MARGIN_DB = 3.0  # how far under a masker a sound can just be heard, up to 12 bark
MARGIN_A_BARK = 0.25  # and over that, for each bark
ROOM_DB = -50.0  # a quiet room, against the others' mean
BEST = 6  # bands that have to stand out together: three of the ear's own
LOUDNESS = 0.23  # Zwicker's exponent: ten times the power is 1.7 times as loud
FAINTEST = 1e-30
CHUNK = 512  # frames at a time
PASS_TIMEOUT_S = 3600.0  # a long track takes minutes


class HeardError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Stretch:
    """How a background is heard over a few bars of its track."""

    first: int  # bar
    last: int
    over_db: float  # the median moment, against the level at which it can just be heard
    heard: float  # the part of the time that it is over that
    share: float  # of all the loudness there, its own
    lufs: float
    rest_lufs: float


# --- the ear --------------------------------------------------------------------------------


def _erbs(hz: np.ndarray | float) -> np.ndarray:
    return np.asarray(21.4 * np.log10(1 + 0.00437 * np.asarray(hz)))


def _hz(erbs: np.ndarray) -> np.ndarray:
    return np.asarray((10 ** (erbs / 21.4) - 1) / 0.00437)


EDGES = _hz(np.arange(_erbs(LOWEST), _erbs(HIGHEST) + WIDTH, WIDTH))
CENTRES = np.sqrt(EDGES[1:] * EDGES[:-1])
BARKS = 13 * np.arctan(0.00076 * CENTRES) + 3.5 * np.arctan((CENTRES / 7500) ** 2)
MARGINS = np.maximum(MARGIN_DB, MARGIN_A_BARK * BARKS)


def _weights() -> np.ndarray:
    """What each of the FFT's bins gives to each band: as much of the bin as is inside it,
    as loud as the outer and the middle ear let it through."""
    each = RATE / SIZE
    bins = np.arange(SIZE // 2 + 1) * each
    low, high = np.maximum(bins - each / 2, 0)[:, None], (bins + each / 2)[:, None]
    inside = np.clip(np.minimum(high, EDGES[1:]) - np.maximum(low, EDGES[:-1]), 0, None) / each
    khz = np.maximum(bins, 20) / 1000
    ear = -2.184 * khz**-0.8 + 6.5 * np.exp(-0.6 * (khz - 3.3) ** 2) - 1e-3 * khz**3.6
    return np.asarray(inside * 10 ** (ear[:, None] / 10))


def bands(data: np.ndarray) -> np.ndarray:
    """The power in each band, frame by frame, of both channels together."""
    window, weights = np.hanning(SIZE), _weights() / (np.sum(np.hanning(SIZE) ** 2) * RATE / 2)
    frames = np.lib.stride_tricks.sliding_window_view(data, SIZE, axis=0)[::HOP]
    found = [
        np.sum(np.abs(np.fft.rfft(frames[n : n + CHUNK] * window)) ** 2, axis=1) @ weights
        for n in range(0, len(frames), CHUNK)
    ]
    return np.concatenate(found)


def masking(power: np.ndarray) -> np.ndarray:
    """How loud another sound would have to be in each band to be as loud as what hides it
    there: these bands' power, reaching up and down and held on to for a while."""
    away = BARKS[:, None] - BARKS[None, :]  # from the masker to what it hides
    slopes = np.where(away < 0, REACH_DOWN * away, -REACH_UP * away)
    spread = power @ (10 ** (slopes / 10)).T
    holds_s = HOLDS_HIGH_S + 100 / np.maximum(CENTRES, 100) * (HOLDS_LOW_S - HOLDS_HIGH_S)
    fades, held = np.exp(-HOP / RATE / holds_s), np.empty_like(spread)
    last = spread[0]
    for n, now in enumerate(spread):
        last = np.maximum(now, last * fades)
        held[n] = last
    return held


def listen(background: np.ndarray, rest: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Frame by frame, how far a background is over the level at which it can just be heard
    in the rest, in dB, and its share of the loudness."""
    own, others = bands(background), bands(rest)
    room = 10 ** (ROOM_DB / 10) * float(np.mean(others.sum(axis=1))) / len(CENTRES)
    hides = masking(others) + room
    over = 10 * np.log10(own + FAINTEST) - 10 * np.log10(hides + FAINTEST) + MARGINS
    best = np.sort(over, axis=1)[:, -BEST:].mean(axis=1)
    both, without = (own + hides) ** LOUDNESS, hides**LOUDNESS
    whole = np.sum(both - room**LOUDNESS, axis=1)
    return best, np.sum(both - without, axis=1) / np.maximum(whole, FAINTEST)


def stretches(
    background: np.ndarray, rest: np.ndarray, *, bar_s: float, bars: int, every: int
) -> list[Stretch]:
    """How the background is heard, so many bars at a time."""
    over, share = listen(background, rest)
    at = (np.arange(len(over)) * HOP + SIZE / 2) / RATE / bar_s + 1  # in bars, from 1
    found = []
    for first in range(1, bars + 1, every):
        last = min(first + every - 1, bars)
        here = (at >= first) & (at < last + 1)
        cut = slice(round((first - 1) * bar_s * RATE), round(last * bar_s * RATE))
        found.append(
            Stretch(
                first,
                last,
                over_db=float(np.median(over[here])),
                heard=float(np.mean(over[here] > 0)),
                share=float(np.mean(share[here])),
                lufs=audio.integrated_lufs(background[cut], RATE),
                rest_lufs=audio.integrated_lufs(rest[cut], RATE),
            )
        )
    return found


# --- the track, with its background and without ------------------------------------------------


def plays(voice: str, role: str) -> bool:
    """Whether a voice plays a role: an assembled track calls a role's second voice place_b."""
    return voice == role or voice.startswith(f"{role}_")


def apart(
    cfg: config.Config, runner: Runner, conn: sqlite3.Connection | None, track: str, role: str
) -> tuple[np.ndarray, np.ndarray, float, int]:
    """What a role adds to a track and the track without it, through its mix and before
    its master; and how long its bars are, and how many it has."""
    score, _, _ = render.take(track, "", "supercollider", Path.home())
    score = replace(score, master=None, mastering=None)
    if not any(plays(v.name, role) for v in score.voices):
        names = ", ".join(v.name for v in score.voices)
        raise HeardError(f"no voice of {track} plays {role} (it has {names})")
    if not score.mixed:
        raise HeardError(f"{track} has no mix for a background to be heard in")
    choices = kit.choose(score, conn, cfg.data_dir)
    with tempfile.TemporaryDirectory(prefix="mph-heard-") as folder:
        own = replace(cfg, data_dir=Path(folder))  # so that nothing is left of it in mph's
        setup, tools, _ = render.prepare(own, runner, score, choices, "supercollider")
        if tools is None:
            raise HeardError("SuperCollider isn't installed: run `mph install supercollider`")
        plan = replace(setup.plan, master_only=True)
        others = [e for e in setup.found if not plays(e.voice, role)]

        def heard(events: Sequence[render.Event], name: str) -> np.ndarray:
            data, rate = audio.read(sc.render(runner, tools, plan, events, Path(folder) / name))
            return audio.resample(data, rate, RATE).astype(np.float64)

        with ThreadPoolExecutor(2) as both:
            whole = both.submit(heard, setup.found, "with.wav")
            rest = both.submit(heard, others, "without.wav")
        return whole.result() - rest.result(), rest.result(), BEATS * 60 / score.bpm, score.bars


def report(track: str, role: str, found: Sequence[Stretch]) -> str:
    """The stretches as a table."""
    lines = [
        f"{track}: how well its {role} is heard, through its mix and before its master",
        "",
        "bars        over its threshold  of the time  of the loudness     its LUFS  the others'",
    ]
    for s in found:
        own = f"{s.lufs:.1f}" if math.isfinite(s.lufs) else "silent"
        lines.append(
            f"{s.first:4d}-{s.last:<4d}   {s.over_db:+15.1f} dB  {s.heard:11.0%}  "
            f"{s.share:15.1%}  {own:>11}  {s.rest_lufs:11.1f}"
        )
    return "\n".join(lines)


def main(argv: Sequence[str] | None = None, runner: Runner | None = None) -> int:
    parser = argparse.ArgumentParser(description="How well a background is heard in its track.")
    parser.add_argument("track", help="a track or block with a mix, e.g. BM-HITF-05")
    parser.add_argument("role", help="what its background plays: place, crackle or far")
    parser.add_argument("--bars", type=int, default=8, help="how many at a time (8)")
    args = parser.parse_args(argv)
    cfg = config.load()
    projects.use(projects.settings_of(cfg))
    library = cfg.data_dir / db.FILENAME
    try:
        with closing(db.connect(library)) if library.is_file() else nullcontext() as conn:
            background, rest, bar_s, bars = apart(
                cfg, runner or SubprocessRunner(PASS_TIMEOUT_S), conn, args.track, args.role
            )
        found = stretches(background, rest, bar_s=bar_s, bars=bars, every=args.bars)
    except (HeardError, ScoreError, kit.KitError, sc.RenderError) as exc:
        print(exc, file=sys.stderr)
        return 2
    print(report(args.track, args.role, found))
    return 0


if __name__ == "__main__":
    sys.exit(main())
