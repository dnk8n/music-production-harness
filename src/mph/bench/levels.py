"""Level-matching kit sounds by role (spec/components/benchmarks.md, REQ-BEN-09).

A sound's *hit loudness* is the K-weighted power (the ITU-R BS.1770 filter)
of its loudest 100 ms, in dB. Each voice gets the gain that brings its sound
to its role's target, plus the score's own ``gain_db`` for that voice. A sound
too quiet for the most a gain may add stays under that, and ``under_db`` says
by how much.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

import numpy as np
from pyloudnorm.iirfilter import IIRfilter

from mph.bench.score import Voice

WINDOW_S = 0.1
DEFAULT_TARGET_DB = -18.0
GAIN_RANGE_DB = (-30.0, 12.0)
UNDER_DB = 3.0  # a voice that stays further under its level than this is said to
SILENT_DB = -120.0  # how loud a sound with nothing in it counts as
BS1770_OFFSET_DB = -0.691

# role -> target hit loudness in dB. The table in benchmarks.md is the source.
TARGETS_DB: dict[str, float] = {
    "kick": -12.0,
    "snare": -14.0,
    "clap": -14.0,
    "break": -14.0,
    "vocal": -15.0,
    "tom": -16.0,
    "dunun": -16.0,
    "conga": -17.0,
    "djembe": -17.0,
    "perc": -18.0,
    "bell": -19.0,
    "rim": -20.0,
    "clave": -20.0,
    "choir": -20.0,
    "kalimba": -22.0,
    "hat_open": -21.0,
    "hat": -22.0,
    "shaker": -24.0,
    "sub": -16.0,
    "sax": -19.0,
    "keys": -21.0,
    "strings": -24.0,
    "tambourine": -25.0,
    "place": -30.0,
}


def k_weight(data: np.ndarray, rate: int) -> np.ndarray:
    """The BS.1770 pre-filter: a high shelf, then a high pass (as pyloudnorm uses)."""
    shelf = IIRfilter(4.0, 1 / math.sqrt(2), 1500.0, rate, "high_shelf")
    high_pass = IIRfilter(0.0, 0.5, 38.0, rate, "high_pass")
    return np.asarray(high_pass.apply_filter(shelf.apply_filter(data)))


def hit_loudness(data: np.ndarray, rate: int) -> float:
    """dB of the loudest 100 ms after K-weighting; -inf for silence."""
    signal = data if data.ndim == 2 else data[:, None]  # noqa: PLR2004 - (frames, channels)
    weighted = np.stack([k_weight(signal[:, c], rate) for c in range(signal.shape[1])], axis=1)
    power = (weighted**2).sum(axis=1)
    window = max(1, min(len(power), round(WINDOW_S * rate)))
    if not power.size:
        return float("-inf")
    sums = np.convolve(power, np.ones(window), mode="valid") / window
    loudest = float(sums.max())
    return BS1770_OFFSET_DB + 10 * math.log10(loudest) if loudest > 0 else float("-inf")


def mean_loudness(loudness: Sequence[float]) -> float:
    """Loudnesses (dB) averaged as power, a silent one counting as none; -inf
    when every one is silent."""
    powers = [10 ** (db / 10) for db in loudness if math.isfinite(db)]
    return 10 * math.log10(sum(powers) / len(loudness)) if powers else float("-inf")


def target(role: str) -> float:
    """The hit loudness that sounds of a role are brought to."""
    return TARGETS_DB.get(role, DEFAULT_TARGET_DB)


def target_for(voice: Voice) -> float:
    return target(voice.sound.role or voice.name) + voice.gain_db


def gain_db(voice: Voice, loudness_db: float) -> float:
    """The gain that brings a sound to its voice's target, clamped."""
    low, high = GAIN_RANGE_DB
    if not math.isfinite(loudness_db):
        return 0.0
    return round(min(max(target_for(voice) - loudness_db, low), high), 2)


def under_db(target_db: float, loudness_db: float) -> float:
    """How far under its target a sound stays when a gain can't add enough, or 0
    when that is too little to matter."""
    under = target_db - max(loudness_db, SILENT_DB) - GAIN_RANGE_DB[1]
    return round(under, 1) if under > UNDER_DB else 0.0


def linear(db: float) -> float:
    return float(10 ** (db / 20))
