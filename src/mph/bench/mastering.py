"""mph's own mastering chain, up to its limiter
(spec/components/mastering.md, REQ-MST-09 and REQ-MST-10).

A SuperCollider take's master first loses what is too high to hear (``heard``,
REQ-MST-08). Then it goes through four stages before the limiter (``limiter.py``)
brings it to its loudness, each only if the score's ``[master]`` asks for it:

1. ``mono_below`` sums the low end to mono, so a club's subs get all of it.
2. ``warmth`` bends the lows and mids over a soft curve, as tape does.
3. ``glue`` turns the whole mix down a little while it is loud, slowly, as a
   bus compressor does.
4. the clipper, which works with the limiter, so it lives beside it.

``warmth`` and ``glue`` are asked for as what they take off, in dB, and
measurement finds the setting that takes it: a mix arrives here at any level,
so a threshold written in a score would do nothing to one and squash another.
A Renoise take has its own devices for this on its master track, and only its
low end is summed here, since nothing on Renoise's master splits a mix by
frequency (``render.out_of_renoise``, which centres the master too).
"""

from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np
import soxr
from scipy import signal

from mph.bench import audio

OVERSAMPLED = audio.TRUE_PEAK_OVERSAMPLING
HEARD_HZ, GONE_HZ = 20000.0, 21500.0  # what is over the first is out of hearing, and gone
GONE_DB = 90.0  # by the second, this far down
WARM_BELOW_HZ = 3000.0  # the curve bends what is under it; the top stays clean
BIAS = 0.15  # the curve is a little lopsided: even harmonics, an octave up, beside the odd
PEAK_S = 0.01  # the highest peaks are read in spans this long,
PEAK_SHARE = 99.0  # and this percentile of them stands for the lot, so one stray doesn't
LOWEST_HZ = 10.0  # under it is only the shift that a lopsided curve makes
RATIO = 2.0  # the bus compressor's: every 2 dB over the threshold come out as 1
KNEE_DB = 10.0  # and it eases in over this range
ATTACK_S, RELEASE_S = 0.03, 0.25  # slow enough to let a hit through, and back by the next
HEARS_FROM_HZ = 100.0  # it listens from here up, so the kick doesn't pump the rest
STEP_S = 0.001  # its gain is worked out this often,
WINDOW_S = 0.01  # from the level over this long
LOUDEST_S = audio.SHORT_TERM_S  # what ``glue`` takes off is measured over the loudest of these
TRIES = 24
FLOOR = 1e-12


@dataclass(frozen=True, slots=True)
class Asked:
    """What a score's ``[master]`` asks of the chain; 0 leaves a stage out."""

    mono_below: float = 0.0  # Hz
    warmth: float = 0.0  # dB off the highest peaks
    glue: float = 0.0  # dB off the loudest three seconds


@dataclass(frozen=True, slots=True)
class Glue:
    """What the bus compressor did."""

    threshold_db: float  # where it starts, against full scale
    loudest_db: float  # what it takes off, on average, over the loudest three seconds
    most_db: float  # and at its deepest


def heard(data: audio.Audio, rate: int) -> audio.Audio:
    """``data`` without what is too high to hear, and nothing else moved. A hiss that
    runs up to half the rate takes headroom from the rest, and makes peaks between
    samples that two meters, or two players, read differently."""
    count, beta = signal.kaiserord(GONE_DB, (GONE_HZ - HEARD_HZ) / (rate / 2))
    middle = (HEARD_HZ + GONE_HZ) / 2
    taps = signal.firwin(count | 1, middle, window=("kaiser", beta), fs=rate)[:, None]
    return audio.in_pieces(data, rate, lambda part: signal.oaconvolve(part, taps, "same", axes=0))


def mono_below(data: audio.Audio, rate: int, hz: float) -> audio.Audio:
    """``data`` with everything under ``hz`` the same in both channels: their
    difference loses its lows, 24 dB an octave, and their sum keeps every
    sample. The filter runs both ways, so nothing moves in time."""
    mid, side = (data[:, 0] + data[:, 1]) / 2, (data[:, 0] - data[:, 1]) / 2
    high = signal.butter(2, hz, "highpass", fs=rate, output="sos")
    side = audio.in_pieces(side, rate, lambda piece: signal.sosfiltfilt(high, piece))
    return np.stack([mid + side, mid - side], axis=1)


def _drive_of(take_db: float) -> float:
    """How far up the curve a peak sits when the curve takes ``take_db`` off it: off
    its swing, since a leaning curve takes more off one side than the other."""
    low, high = 0.0, 20.0
    for _ in range(50):
        middle = (low + high) / 2
        up, down = _bend(np.array([middle, -middle])).tolist()
        if -audio.db((up - down) / 2 / middle) < take_db:
            low = middle
        else:
            high = middle
    return (low + high) / 2


def _bend(x: np.ndarray) -> np.ndarray:
    """The curve: a tanh leaning by ``BIAS``, that leaves what is quiet as it is."""
    lean = math.tanh(BIAS)
    return np.asarray((np.tanh(x + BIAS) - lean) / (1 - lean * lean))


def warm(data: audio.Audio, rate: int, take_db: float) -> audio.Audio:
    """``data`` with its lows and mids bent over a soft curve, 4x oversampled,
    that takes about ``take_db`` off their highest peaks and, in doing so, adds
    the harmonics above them that are heard as warmth."""
    split = signal.butter(2, WARM_BELOW_HZ, "lowpass", fs=rate, output="sos")
    lows = audio.in_pieces(data, rate, lambda piece: signal.sosfiltfilt(split, piece, axis=0))
    heights = np.abs(lows).max(axis=1)
    span = max(round(PEAK_S * rate), 1)
    tops = np.maximum.reduceat(heights, np.arange(0, len(heights), span))
    peak = float(np.percentile(tops, PEAK_SHARE))
    if peak <= FLOOR:
        return data
    drive = _drive_of(take_db) / peak

    def bent(piece: audio.Audio) -> audio.Audio:
        up = soxr.resample(piece, rate, rate * OVERSAMPLED, "VHQ")
        down = soxr.resample(_bend(up * drive) / drive, rate * OVERSAMPLED, rate, "VHQ")
        out = np.zeros_like(piece)
        out[: len(down)] = down[: len(out)]
        return out

    still = signal.butter(1, LOWEST_HZ, "highpass", fs=rate, output="sos")
    warmed = audio.in_pieces(lows, rate, bent)
    return np.asarray(data - lows + signal.sosfilt(still, warmed, axis=0))


def _heard(data: audio.Audio, rate: int) -> tuple[np.ndarray, int]:
    """The level the compressor hears every ``STEP_S``, in dB, and that step in
    samples: the louder a mix is from 100 Hz up, the more it turns down."""
    step = max(round(STEP_S * rate), 1)
    high = signal.butter(2, HEARS_FROM_HZ, "highpass", fs=rate, output="sos")
    power = (signal.sosfilt(high, data, axis=0) ** 2).mean(axis=1)
    count = -(-len(power) // step)
    steps = np.add.reduceat(power, np.arange(0, len(power), step)) / step
    window = max(round(WINDOW_S / STEP_S), 1)
    summed = np.cumsum(np.concatenate((np.zeros(window), steps)))
    level = (summed[window:] - summed[:-window]) / window
    return 10 * np.log10(np.maximum(level[:count], FLOOR)), step


def _reduction(level_db: np.ndarray, threshold_db: float) -> np.ndarray:
    """How far down the compressor turns at each step, in dB: what its curve
    asks for, reached with its attack and let go with its release."""
    over = level_db - threshold_db
    eased = np.clip(over + KNEE_DB / 2, 0, KNEE_DB)
    wanted = (1 - 1 / RATIO) * np.where(over > KNEE_DB / 2, over, eased * eased / (2 * KNEE_DB))
    fast, slow = math.exp(-STEP_S / ATTACK_S), math.exp(-STEP_S / RELEASE_S)
    found, now = np.empty(len(wanted)), 0.0
    for n, want in enumerate(wanted.tolist()):
        keep = fast if want > now else slow
        now = want + (now - want) * keep
        found[n] = now
    return found


def glue(data: audio.Audio, rate: int, take_db: float) -> tuple[audio.Audio, Glue]:
    """``data`` through a bus compressor, both channels alike, at the threshold
    that takes ``take_db`` off its loudest three seconds, on average."""
    level, step = _heard(data, rate)
    window = min(max(round(LOUDEST_S / STEP_S), 1), len(level))
    loudness = np.convolve(10 ** (level / 10), np.ones(window), "valid")
    at = int(loudness.argmax())

    def taken(threshold: float) -> tuple[float, np.ndarray]:
        turned = _reduction(level, threshold)
        return float(turned[at : at + window].mean()), turned

    low, high = -80.0, 6.0  # the lower the threshold, the more it takes
    found = (0.0, np.zeros(len(level)))
    for _ in range(TRIES):
        threshold = (low + high) / 2
        found = taken(threshold)
        if abs(found[0] - take_db) < 0.01:  # noqa: PLR2004 - a hundredth of a dB
            break
        if found[0] > take_db:
            low = threshold
        else:
            high = threshold
    loudest, turned = found
    places = np.arange(len(level)) * step
    gain = 10 ** (-np.interp(np.arange(len(data)), places, turned) / 20)
    return np.asarray(data * gain[:, None]), Glue(threshold, loudest, float(turned.max()))


def master(data: audio.Audio, rate: int, asked: Asked) -> tuple[audio.Audio, Glue | None]:
    """``data`` as far as it is heard, through the stages asked for, in order: ready
    for the limiter."""
    out = heard(np.asarray(data, dtype=np.float64), rate)
    if asked.mono_below:
        out = mono_below(out, rate, asked.mono_below)
    if asked.warmth:
        out = warm(out, rate, asked.warmth)
    if not asked.glue:
        return out, None
    return glue(out, rate, asked.glue)
