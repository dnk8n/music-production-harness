"""mph's own limiter, which masters a SuperCollider take
(spec/components/mastering.md, REQ-MST-08).

SuperCollider has no Maximizer, so a take rendered there is mastered after
it renders. Its master goes through a look-ahead limiter that holds its
sample peaks at or under the score's ceiling, the same in both channels.
The gain starts to fall ``LOOKAHEAD_S`` before a peak, and after it the
reduction fades away with a time constant of ``RELEASE_S``, so a deeper
reduction comes back faster and more boost always makes the master louder.
The boost into the limiter isn't the score's, which was set for Renoise's
Maximizer and would land somewhere else through another limiter. Measurement
finds it instead: it is the boost that brings the master to the score's
loudness as delivered, at the delivery's rate and after the trim that keeps
its true peaks under their limit (REQ-MST-05). A master that may settle
stops short of that loudness where the limiter saturates: where a dB more
boost adds ``SATURATED_LU`` or less to what comes out of it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np

from mph.bench import audio

LOOKAHEAD_S = 0.005  # the gain falls over this long, reaching its lowest on the peak
RELEASE_S = 0.02  # then the reduction fades by e every this long: see REQ-MST-08's Why
BOOST_DB = (-18.0, 18.0)  # as far as Renoise's Maximizer boosts (REQ-MST-01), either way
TOLERANCE_LU = 0.05  # a tenth of the loudness check's
SATURATED_LU = 1 / 3  # what a dB more boost adds, or less, once the limiter saturates
TRIES = 24
FLOOR = 1e-12  # a gain or peak treated as silence


@dataclass(frozen=True, slots=True)
class Mastered:
    """A master through the limiter, and what it took."""

    audio: audio.Audio
    boost_db: float  # the gain into the limiter
    loudness: float  # integrated, as delivered: after the trim (LUFS)
    trim_db: float  # the delivery's trim that holds true peaks under their limit (<= 0)
    settled: bool = False  # it stopped short of its loudness, where the limiter saturates

    @property
    def limited_loudness(self) -> float:
        """The loudness as it leaves the limiter, before the trim (LUFS)."""
        return self.loudness - self.trim_db


def limit(data: audio.Audio, rate: int, boost_db: float, ceiling_db: float) -> audio.Audio:
    """``data`` turned up by ``boost_db``, with its sample peaks held at or
    under ``ceiling_db`` (dBFS), both channels by the same gain."""
    gained = np.asarray(data * 10 ** (boost_db / 20), dtype=np.float64)
    if not gained.size:
        return gained
    peaks = np.abs(gained).max(axis=1)
    need = np.minimum(1.0, 10 ** (ceiling_db / 20) / np.maximum(peaks, FLOOR))
    span = 2 * (round(LOOKAHEAD_S * rate) // 2) + 1  # odd, so the window lines up
    # The least gain any sample in the coming span needs, as a reduction in dB...
    ahead = running_min(need, span)
    reduction = -20 * np.log10(np.maximum(ahead, FLOOR))
    # ...that fades by e every RELEASE_S once nothing asks for more: each reduction is the
    # most of those before it, each faded by its distance, which in logs is a running
    # maximum of (log reduction + j c), less n c.
    fade = np.arange(len(reduction)) / (RELEASE_S * rate)
    with np.errstate(divide="ignore"):
        logged = np.log(reduction)  # -inf where no reduction is needed
    held = np.exp(np.maximum.accumulate(logged + fade) - fade)
    # Each gain is then the mean of the span before it, so it falls in a ramp. Every gain
    # in that mean is no higher than the one the sample needs, so no peak gets through.
    gain = 10 ** (-held / 20)
    summed = np.cumsum(np.concatenate((np.full(span, gain[0]), gain)))
    smooth = (summed[span:] - summed[:-span]) / span
    return np.asarray(gained * np.minimum(smooth, need)[:, None], dtype=np.float64)


def running_min(values: np.ndarray, span: int) -> np.ndarray:
    """Each value's minimum with the ``span - 1`` after it (the last value
    repeating past the end), in two passes of blocks ``span`` long: within a
    block, the minimum from its start and the minimum to its end (van Herk,
    Gil and Werman)."""
    count = len(values)
    blocks = -(-(count + span - 1) // span)
    padded = np.full(blocks * span, values[-1], dtype=np.float64)
    padded[:count] = values
    rows = padded.reshape(blocks, span)
    from_start = np.minimum.accumulate(rows, axis=1).ravel()
    to_end = np.minimum.accumulate(rows[:, ::-1], axis=1)[:, ::-1].ravel()
    return np.minimum(to_end[:count], from_start[span - 1 : span - 1 + count])


def to_loudness(
    data: audio.Audio,
    rate: int,
    *,
    target: float,
    ceiling_db: float,
    true_peak: float,
    to_rate: int,
    settle: bool = False,
) -> Mastered:
    """``data`` through the limiter at the boost that brings it within
    ``TOLERANCE_LU`` of ``target`` as delivered at ``to_rate``, or as near
    as ``BOOST_DB`` reaches; or, if it may ``settle``, at the boost where the
    limiter saturates, when that comes first."""

    def made(boost: float) -> Mastered:
        limited = limit(data, rate, boost, ceiling_db)
        delivered = audio.resample(limited, rate, to_rate)
        trim = min(0.0, true_peak - audio.true_peak_dbtp(delivered, to_rate))
        loudness = audio.integrated_lufs(delivered, to_rate) + trim
        return Mastered(limited, boost, loudness, trim)

    found = _search(made, target)
    return _settled(made, found) if settle else found


def _settled(made: Callable[[float], Mastered], reached: Mastered) -> Mastered:
    """The master at the least whole dB of boost where the limiter saturates, or
    ``reached`` when it got there first. The more the boost, the less a dB more
    adds to what the limiter puts out, so halving the range finds it. The trim
    has no say, since one peak can move it by a dB at any boost. Only loudnesses
    are kept on the way: a whole track's audio is too big to keep several of."""
    loudness: dict[int, float] = {}

    def at(boost: int) -> float:
        if boost not in loudness:
            loudness[boost] = made(float(boost)).limited_loudness
        return loudness[boost]

    low = 0
    high = last = math.floor(reached.boost_db)
    while low < high:
        middle = (low + high) // 2
        if at(middle + 1) - at(middle) <= SATURATED_LU:
            high = middle
        else:
            low = middle + 1
    return replace(made(float(low)), settled=True) if low < last else reached


def _search(made: Callable[[float], Mastered], target: float) -> Mastered:
    """The boost whose loudness is ``target``, by false position (the Illinois
    variant), since loudness rises with boost: more slowly once the limiter
    holds most of the peaks."""
    found = _bracket(made, target)
    if isinstance(found, Mastered):
        return found
    low, high = found
    low_off, high_off = low.loudness - target, high.loudness - target
    best, moved = min(found, key=lambda m: abs(m.loudness - target)), 0
    for _ in range(TRIES):
        tried = made(low.boost_db - low_off * (high.boost_db - low.boost_db) / (high_off - low_off))
        off = tried.loudness - target
        best = min(best, tried, key=lambda m: abs(m.loudness - target))
        if abs(off) <= TOLERANCE_LU:
            return tried
        if off < 0:
            low, low_off = tried, off
            high_off /= 2 if moved == -1 else 1  # the same end twice: halve the other's pull
            moved = -1
        else:
            high, high_off = tried, off
            low_off /= 2 if moved == 1 else 1
            moved = 1
    return best


def _bracket(
    made: Callable[[float], Mastered], target: float
) -> Mastered | tuple[Mastered, Mastered]:
    """Two masters either side of ``target``, quieter first, or the one master
    to keep when ``BOOST_DB`` can't reach it."""
    low, high = made(0.0), made(BOOST_DB[1])
    if high.loudness <= target:
        return high  # as loud as it goes; the loudness check says so
    if low.loudness < target:
        return low, high
    quietest = made(BOOST_DB[0])  # louder than asked already: turn it down instead
    return quietest if quietest.loudness >= target else (quietest, low)
