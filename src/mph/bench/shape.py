"""What a finished track's loudest minute holds, band by band: its tone, its width and
how far it falls between hits (spec/components/mastering.md, REQ-MST-11).

A meter reads loudness and peaks, and a cold, narrow or empty track can pass both.
``of`` measures the three things that the difference lies in, and ``words`` says
which of them are out of line, as a person would. The lines go round the masters that
Dean loves and a record Dean plays (docs/research/warmth-and-depth.md).
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, dataclass

import numpy as np
from scipy import signal

from mph.bench import audio
from mph.bench.audio import Audio

BANDS = (  # Hz, an octave each
    *((30, 60), (60, 120), (120, 250), (250, 500), (500, 1000)),
    *((1000, 2000), (2000, 4000), (4000, 8000), (8000, 16000)),
)
LOW, MID, TOP = slice(0, 2), slice(3, 6), slice(7, 9)  # bands: under 120 Hz, to 2 kHz, over 4 kHz
LEVELLED = slice(2, 7)  # the bands a tone is measured against, 120 Hz to 4 kHz
FILLED = slice(1, 9)  # those that a full track fills between its hits, 60 Hz and up
SLOPE_DB = -4.5  # an octave: how electronic music falls towards the top, on average
MINUTE_S, HOP_S = 60.0, 0.5  # its loudest minute, looked for in steps this long
HEARD_HZ = (100, 4000)  # where that is judged, so a bass alone doesn't win
SPECTRUM, FRAME_S = 16384, 0.02  # samples in a spectrum, and seconds in a level
LOUD, QUIET = 90, 20  # percentiles of those levels: the hits, and what lies between them
FAINT = 1e-20  # so silence has a level

# what is out of line, by the numbers above it is read from: under or over, and the words
THIN_UNDER, BOOMY_OVER = -2.0, 8.0  # dB, the lows' tone
DULL_UNDER, SHARP_OVER = -8.0, 3.0  # the top's
NARROW_UNDER, LOOSE_OVER = -12.0, -4.0  # the mids' sides
EMPTY_OVER, DENSE_UNDER = 20.0, 5.0  # the gaps


@dataclass(frozen=True, slots=True)
class Shape:
    from_s: float  # where its loudest minute starts
    tone_db: tuple[float, ...]  # each band against a line that falls 4.5 dB an octave
    sides_db: tuple[float, ...]  # what the channels don't share against what they do
    gaps_db: tuple[float, ...]  # how far each band falls between hits

    @property
    def lows(self) -> float:
        return _mean(self.tone_db[LOW])

    @property
    def top(self) -> float:
        return _mean(self.tone_db[TOP])

    @property
    def width(self) -> float:
        return _mean(self.sides_db[MID])

    @property
    def gap(self) -> float:
        return _mean(self.gaps_db[FILLED])

    def to_dict(self) -> dict[str, object]:
        """The numbers as a report keeps them, the four that ``words`` reads, and those words."""
        read = {"lows_db": self.lows, "top_db": self.top, "width_db": self.width}
        whole = {**asdict(self), **read, "gap_db": self.gap}
        return {**whole, "bands_hz": [low for low, _ in BANDS], "says": list(words(self))}


def agreement(data: Audio, rate: int, below_hz: float) -> float:
    """How alike the two channels are under a frequency (REQ-MST-03): 1 when they are the
    same, 0 when they have nothing in common, -1 when a sum of them is silent. Nothing
    there counts as alike."""
    low = signal.butter(4, below_hz, "lowpass", fs=rate, output="sos")
    left, right = signal.sosfilt(low, data, axis=0).T
    power = float(np.sqrt((left**2).sum() * (right**2).sum()))
    return 1.0 if power <= audio.SILENCE**2 * len(data) else float((left * right).sum() / power)


def _mean(values: Sequence[float]) -> float:
    return round(sum(values) / len(values), 1)


def of(data: Audio, rate: int) -> Shape:
    """The shape of a track's loudest minute, or of all of a shorter one."""
    part, at = _loudest_minute(data, rate)
    middle, sides = part.mean(axis=1), (part[:, 0] - part[:, 1]) / 2
    size = min(SPECTRUM, len(part))
    freqs, shared = signal.welch(middle, rate, nperseg=size)
    _, apart = signal.welch(sides, rate, nperseg=size)
    tone, width, gaps = [], [], []
    for low, high in BANDS:
        band = (freqs >= low) & (freqs < high)
        octaves = np.log2(np.sqrt(low * high) / 1000)
        tone.append(_db((shared + apart)[band].mean()) - SLOPE_DB * octaves)
        width.append(_db(apart[band].sum()) - _db(shared[band].sum()))
        gaps.append(_gap(part, rate, low, high))
    level = float(np.mean(tone[LEVELLED]))
    return Shape(round(at, 1), _tenths(t - level for t in tone), _tenths(width), _tenths(gaps))


def _tenths(values: object) -> tuple[float, ...]:
    return tuple(round(float(v), 1) for v in values)  # type: ignore[attr-defined]


def _db(power: float) -> float:
    return float(10 * np.log10(power + FAINT))


def _loudest_minute(data: Audio, rate: int) -> tuple[Audio, float]:
    size, hop = round(MINUTE_S * rate), round(HOP_S * rate)
    if len(data) <= size:
        return data, 0.0
    heard = signal.butter(2, HEARD_HZ, "bandpass", fs=rate, output="sos")
    power = signal.sosfilt(heard, audio.mono(data)) ** 2
    steps = power[: len(power) // hop * hop].reshape(-1, hop).sum(axis=1)
    minutes = np.convolve(steps, np.ones(size // hop), "valid")
    first = int(minutes.argmax()) * hop
    return data[first : first + size], first / rate


def _gap(data: Audio, rate: int, low: float, high: float) -> float:
    """How far a band's quiet moments lie under its loud ones."""
    only = signal.butter(4, (low, min(high, rate * 0.49)), "bandpass", fs=rate, output="sos")
    band = signal.sosfiltfilt(only, data, axis=0)
    frame = round(FRAME_S * rate)
    power = (band[: len(band) // frame * frame].reshape(-1, frame, 2) ** 2).mean(axis=(1, 2))
    loud, quiet = np.percentile(10 * np.log10(power + FAINT), (LOUD, QUIET))
    return float(loud - quiet)


def words(shape: Shape) -> tuple[str, ...]:
    """What is out of line, each with its number and what usually helps."""
    found = (
        (shape.lows < THIN_UNDER, f"thin: its lows are {shape.lows:+.1f} dB (a sub or a bass)"),
        (shape.lows > BOOMY_OVER, f"boomy: its lows are {shape.lows:+.1f} dB (less bass)"),
        (shape.top < DULL_UNDER, f"dull: its top is {shape.top:+.1f} dB (louder hats, a ride)"),
        (shape.top > SHARP_OVER, f"sharp: its top is {shape.top:+.1f} dB (quieter hats, warmth)"),
        (
            shape.width < NARROW_UNDER,
            f"narrow: its sides are {-shape.width:.1f} dB under its middle from 250 Hz to 2 kHz "
            "(a chorus, a wider pad, parts panned apart)",
        ),
        (
            shape.width > LOOSE_OVER,
            f"loose: its sides are {-shape.width:.1f} dB under its middle from 250 Hz to 2 kHz, "
            "and are lost where a club plays it in mono (less width)",
        ),
        (
            shape.gap > EMPTY_OVER,
            f"empty: it falls {shape.gap:.0f} dB between hits (something held: a pad, strings, "
            "a ride, a longer room)",
        ),
        (shape.gap < DENSE_UNDER, f"dense: it falls only {shape.gap:.0f} dB between hits"),
    )
    return tuple(said for out, said in found if out)
