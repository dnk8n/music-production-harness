"""mph's own limiter, which masters a SuperCollider take
(spec/components/mastering.md, REQ-MST-08), and the clipper that shares its
work (REQ-MST-10).

SuperCollider has no Maximizer, so a take rendered there is mastered after
it renders. Its master goes through a look-ahead limiter that holds its true
peaks at the score's limit, the same in both channels: the peaks between the
samples of the file as delivered, 4x oversampled, and not only those on them.
The gain starts to fall ``LOOKAHEAD_S`` before a peak, and after it the
reduction fades away with a time constant of ``RELEASE_S``, so a deeper
reduction comes back faster and more boost always makes the master louder.

A master may leave the last of each peak to a soft clipper. The limiter then
lets peaks through at up to ``clip`` dB over their limit, and the clipper
rounds those off, so a short peak costs the sound around it nothing.

A kick swings further one way than the other, so holding its peaks moves the
middle of the wave off zero (DC). The master is centred again, one last pass
of the limiter holds the peaks that this moved, and what little that pass
shifts is centred too. Renoise's Maximizer does the same to a kick, so a master
that comes out of Renoise is centred as well (REQ-MST-01).

The boost into the limiter isn't the score's, which was set for Renoise's
Maximizer and would land somewhere else through another limiter. Measurement
finds it instead: it is the boost that brings the master to the score's
loudness as delivered, at the delivery's rate. A master that may settle
stops short of that loudness where the limiter saturates: where a dB more
boost adds ``SATURATED_LU`` or less to what comes out of it.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, replace

import numpy as np
import soxr

from mph.bench import audio

LOOKAHEAD_S = 0.005  # the gain falls over this long, reaching its lowest on the peak
RELEASE_S = 0.02  # then the reduction fades by e every this long: see REQ-MST-08's Why
BOOST_DB = (-18.0, 18.0)  # as far as Renoise's Maximizer boosts (REQ-MST-01), either way
TOLERANCE_LU = 0.05  # a tenth of the loudness check's
SATURATED_LU = 1 / 3  # what a dB more boost adds, or less, once the limiter saturates
TRIES = 24
NUDGE_DB = 0.5  # how far apart two boosts are tried to see what a dB more adds
CENTRE_S = 1.0  # the middle of the wave is its mean over this long
FLOOR = 1e-12  # a gain or peak treated as silence
OVERSAMPLED = audio.TRUE_PEAK_OVERSAMPLING
KNEE = 0.8  # where the clipper starts to round a peak off, as a share of its ceiling


@dataclass(frozen=True, slots=True)
class Mastered:
    """A master through the limiter, and what it took."""

    audio: audio.Audio
    boost_db: float  # the gain into the limiter
    loudness: float  # integrated, as delivered: after the trim (LUFS)
    trim_db: float  # what the delivery still turns it down to hold true peaks (<= 0)
    settled: bool = False  # it stopped short of its loudness, where the limiter saturates

    @property
    def limited_loudness(self) -> float:
        """The loudness as it leaves the limiter, before the trim (LUFS)."""
        return self.loudness - self.trim_db


def true_peaks(data: audio.Audio, rate: int, to_rate: int | None = None) -> np.ndarray:
    """How high the louder channel goes at and around each sample, between
    samples too, in ``data`` as delivered at ``to_rate`` (its own rate, unless
    given)."""
    to_rate = to_rate or rate
    if not data.size:
        return np.zeros(len(data))

    def around(piece: audio.Audio) -> audio.Audio:
        """From each sample to the next, and from the one before it."""
        up = np.abs(soxr.resample(piece, to_rate, to_rate * OVERSAMPLED, "VHQ")).max(axis=1)
        up = np.concatenate((up, np.zeros(max(len(piece) * OVERSAMPLED - len(up), 0))))
        after = up[: len(piece) * OVERSAMPLED].reshape(len(piece), OVERSAMPLED).max(axis=1)
        after = np.maximum(after, np.abs(piece).max(axis=1))  # the resampler takes a click's top
        return np.asarray(np.maximum(after, np.concatenate((after[:1], after[:-1]))))

    peaks = audio.in_pieces(audio.resample(data, rate, to_rate), to_rate, around)
    if rate == to_rate:
        return np.asarray(peaks, dtype=np.float64)
    at = np.arange(len(data)) * (to_rate / rate)  # each sample's place among the delivered ones
    last = len(peaks) - 1
    low = np.minimum(np.floor(at).astype(np.int64), last)
    high = np.minimum(np.ceil(at).astype(np.int64), last)
    return np.asarray(np.maximum(peaks[low], peaks[high]))


def limit(
    data: audio.Audio,
    rate: int,
    boost_db: float,
    ceiling_db: float,
    *,
    peaks: np.ndarray | None = None,
) -> audio.Audio:
    """``data`` turned up by ``boost_db``, with its true peaks held at
    ``ceiling_db`` (dBTP), both channels by the same gain. ``peaks`` are its
    ``true_peaks`` before the boost, when they are known."""
    boost = 10 ** (boost_db / 20)
    gained = np.asarray(data * boost, dtype=np.float64)
    if not gained.size:
        return gained
    heights = (true_peaks(data, rate) if peaks is None else peaks) * boost
    need = np.minimum(1.0, 10 ** (ceiling_db / 20) / np.maximum(heights, FLOOR))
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


def rounded(data: audio.Audio, ceiling: float) -> audio.Audio:
    """``data`` with what goes past ``KNEE`` of ``ceiling`` bent over so that it
    never passes the ceiling. Under the knee nothing changes."""
    height = np.abs(data) / ceiling
    bent = KNEE + (1 - KNEE) * np.tanh((height - KNEE) / (1 - KNEE))
    return np.asarray(np.where(height > KNEE, np.sign(data) * ceiling * bent, data))


def clip(data: audio.Audio, rate: int, ceiling_db: float) -> audio.Audio:
    """``data`` through the soft clipper at ``ceiling_db`` (dBTP), 4x
    oversampled, so what it adds doesn't fold back into what is heard. Where
    nothing reaches the knee, it comes back as it was."""
    ceiling = 10 ** (ceiling_db / 20)

    def work(piece: audio.Audio) -> audio.Audio:
        up = soxr.resample(piece, rate, rate * OVERSAMPLED, "VHQ")
        over = up - rounded(up, ceiling)
        if not over.any():
            return piece
        taken = soxr.resample(over, rate * OVERSAMPLED, rate, "VHQ")
        out = piece.copy()
        out[: len(taken)] -= taken[: len(out)]
        return out

    return np.asarray(audio.in_pieces(np.asarray(data, dtype=np.float64), rate, work))


def centred(data: audio.Audio, rate: int) -> audio.Audio:
    """``data`` around zero: less its own mean over the second around each sample,
    smoothed once more, so nothing that is heard is touched."""
    span = 2 * (round(CENTRE_S * rate) // 2) + 1
    return np.asarray(data - _mean_around(_mean_around(data, span), span))


def _mean_around(data: audio.Audio, span: int) -> audio.Audio:
    """The mean of the ``span`` samples around each sample, silence past the ends."""
    half = span // 2
    before, after = np.zeros((half + 1, data.shape[1])), np.zeros((half, data.shape[1]))
    summed = np.cumsum(np.concatenate((before, data, after)), axis=0)
    return np.asarray((summed[span:] - summed[:-span]) / span)


@dataclass(frozen=True, slots=True)
class Chain:
    """A master on its way out: ``data``, how high its true peaks go as
    delivered, and what they are held at."""

    data: audio.Audio
    peaks: np.ndarray
    rate: int
    to_rate: int
    true_peak: float  # dBTP
    clip_db: float = 0.0  # what the clipper takes off a peak, at most

    @classmethod
    def of(
        cls, data: audio.Audio, rate: int, *, to_rate: int, true_peak: float, clip_db: float = 0.0
    ) -> Chain:
        return cls(data, true_peaks(data, rate, to_rate), rate, to_rate, true_peak, clip_db)

    def quick(self, boost: float) -> Mastered:
        """The master at a boost, near enough to measure its loudness by: the
        clipper isn't oversampled, and nothing holds what little that lets past."""
        held = limit(self.data, self.rate, boost, self.true_peak + self.clip_db, peaks=self.peaks)
        if self.clip_db:
            held = rounded(held, 10 ** (self.true_peak / 20))
        delivered = audio.resample(held, self.rate, self.to_rate)
        return Mastered(held, boost, audio.integrated_lufs(delivered, self.to_rate), 0.0)

    def finished(self, boost: float) -> Mastered:
        """The master at a boost, as it is delivered. What the clipper's own
        filtering and centring let back over the limit goes through the limiter
        again."""
        held = limit(self.data, self.rate, boost, self.true_peak + self.clip_db, peaks=self.peaks)
        if self.clip_db:
            held = clip(held, self.rate, self.true_peak)
        held = centred(held, self.rate)
        peaks = true_peaks(held, self.rate, self.to_rate)
        held = centred(limit(held, self.rate, 0.0, self.true_peak, peaks=peaks), self.rate)
        delivered = audio.resample(held, self.rate, self.to_rate)
        trim = min(0.0, self.true_peak - audio.true_peak_dbtp(delivered, self.to_rate))
        loudness = audio.integrated_lufs(delivered, self.to_rate) + trim
        return Mastered(held, boost, loudness, trim)


def to_loudness(chain: Chain, target: float, *, settle: bool = False) -> Mastered:
    """The chain's master at the boost that brings it within ``TOLERANCE_LU``
    of ``target`` as delivered, or as near as ``BOOST_DB`` reaches; or, if it
    may ``settle``, at the boost where the limiter saturates, when that comes
    first."""
    found = _search(chain.quick, target)
    if settle:
        found = _settled(chain.quick, found)
    made = chain.finished(found.boost_db)
    if found.settled or abs(found.loudness - target) > TOLERANCE_LU:
        return replace(made, settled=found.settled)  # as loud as it gets
    return _corrected(chain, found, made, target)


def _corrected(chain: Chain, found: Mastered, made: Mastered, target: float) -> Mastered:
    """``made``, or the master at the boost that makes up what finishing took off
    it: the search listens to a quicker measure (``Chain.quick``)."""
    short = target - made.loudness
    if abs(short) <= TOLERANCE_LU:
        return made
    more = chain.quick(found.boost_db + NUDGE_DB).loudness - found.loudness
    a_db_adds = max(more / NUDGE_DB, SATURATED_LU)
    return chain.finished(min(max(found.boost_db + short / a_db_adds, BOOST_DB[0]), BOOST_DB[1]))


def _settled(made: Callable[[float], Mastered], reached: Mastered) -> Mastered:
    """The master at the least whole dB of boost where the limiter saturates, or
    ``reached`` when it got there first. The more the boost, the less a dB more
    adds to what the limiter puts out, so halving the range finds it. Only
    loudnesses are kept on the way: a whole track's audio is too big to keep
    several of."""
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
