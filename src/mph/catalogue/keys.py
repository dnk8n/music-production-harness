"""Which key a set of pitches is in (REQ-CAT-04; spec/components/briefs.md,
REQ-ASM-09).

A key is estimated by correlating how much each pitch class sounds with a
profile of how much each does in a major and a minor key, for all 24 keys.
Audio analysis (``analysis.py``) uses it on a sound's chroma, and the brief
assembler on a written line's notes. It needs only numpy, so the assembler
doesn't load the audio libraries.
"""

from __future__ import annotations

from collections.abc import Sequence

import numpy as np
from numpy.typing import NDArray

from mph.catalogue.names import SHARP_NAMES

# Temperley (Kostka-Payne) key profiles, index 0 = tonic. On 50 labelled loops
# from Dean's library they matched the pack's key (or its relative) on 25,
# against 18 for the Krumhansl-Kessler profiles used in v1.
PROFILES = {
    "major": np.array([5.0, 2.0, 3.5, 2.0, 4.5, 4.0, 2.0, 4.5, 2.0, 3.5, 1.5, 4.0]),
    "minor": np.array([5.0, 2.0, 3.5, 4.5, 2.0, 4.0, 2.0, 4.5, 3.5, 2.0, 1.5, 4.0]),
}
FLATS = {"Db": "C#", "Eb": "D#", "Gb": "F#", "Ab": "G#", "Bb": "A#", "Cb": "B", "Fb": "E"}

Chroma = Sequence[float] | NDArray[np.float64]  # how much each pitch class sounds, C first


def estimate_key(chroma_mean: Chroma) -> tuple[str | None, float]:
    """Best-correlating key and its margin over the runner-up (0 = ambiguous)."""
    chroma = np.asarray(chroma_mean)
    if not np.any(chroma > 0):
        return None, 0.0
    scores = [
        (_correlation(chroma, tonic, quality), f"{SHARP_NAMES[tonic]}:{quality}")
        for tonic in range(12)
        for quality in PROFILES
    ]
    scores.sort(reverse=True)
    return scores[0][1], round(max(scores[0][0] - scores[1][0], 0.0), 3)


def fit(chroma: Chroma, key: str) -> float:
    """How well pitches fit a key such as "F# minor", from -1 to 1."""
    return _correlation(np.asarray(chroma), *parts_of(key))


def parts_of(key: str) -> tuple[int, str]:
    """A key such as "F# minor" as its tonic, in semitones from C, and "major" or
    "minor"."""
    tonic, _, quality = key.partition(" ")
    name = FLATS.get(tonic, tonic)
    if name not in SHARP_NAMES or quality not in PROFILES:
        raise ValueError(f"not a key: {key!r}")
    return SHARP_NAMES.index(name), quality


def _correlation(chroma: NDArray[np.float64], tonic: int, quality: str) -> float:
    return float(np.corrcoef(np.roll(chroma, -tonic), PROFILES[quality])[0, 1])
