"""How syncopated each part is (spec/components/benchmarks.md, REQ-BEN-21).

Longuet-Higgins and Lee's measure (1984). Every step of a bar has a weight:
the downbeat 0, the third beat -1, the second and fourth beats -2, the eighth
notes between them -3, and the sixteenths between those -4; on a triplet grid
the two triplets inside each beat are -3. A note syncopates when no note
starts on a heavier step before the voice's next note: by how much heavier
the heaviest such step is. A pattern wraps round from the take's last bar to
its first, as a loop does. The drums together are the sum of theirs: a
steady kick and hats fill every strong step, so the drums heard as one
rhythm would hardly ever score, though each part pulls against the beat.

Steps are counted on a bar of 48, which holds sixteenths (every 3) and
triplets (every 4) both. Only the steps a voice plays on can be silent for
it: a sixteenth voice isn't syncopated by a triplet nobody plays.
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence

from mph.bench.score import STEPS, TRIPLETS, Event, Score, Voice

BAR = 48  # steps in a bar here: sixteenths and triplets both fall on them
SIXTEENTH = BAR // STEPS
TRIPLET = BAR // TRIPLETS
HALF, BEAT, EIGHTH = BAR // 2, BAR // 4, BAR // 8
PLACES = 2  # decimals in the report


def weight(position: int) -> int:
    """A step's metrical weight, its position counted on a bar of 48."""
    at = position % BAR
    if at == 0:
        return 0
    if at % HALF == 0:
        return -1
    if at % BEAT == 0:
        return -2
    if at % EIGHTH == 0 or at % TRIPLET == 0:
        return -3
    return -4


def _grid(voice: Voice) -> int:
    """How far apart a voice's steps are, on a bar of 48."""
    return TRIPLET if voice.triplets else SIXTEENTH


def _measured(voice: Voice) -> bool:
    """Voices whose notes sit on a grid: drums, pulses and melodic voices.
    A break's hits are inside its slices, and a clip is a recording."""
    return not (voice.chopped or voice.clips)


def onsets(voice: Voice, found: Sequence[Event]) -> set[int]:
    """Where a voice's notes start, on bars of 48: one per note it plays, so
    not a double tap's second strike, nor a melodic note slid into."""
    own = sorted((e for e in found if e.voice == voice.name), key=lambda e: e.time_s)
    starts = set()
    tied = False
    for event in own:
        slid_into = bool(event.pitch) and tied
        tied = event.tie
        if not event.strike and not slid_into:
            starts.add(event.step * _grid(voice))
    return starts


def measure(starts: set[int], spacing: int, bars: int) -> float:
    """Syncopation per bar, on average over the bars with a note in them, for
    notes starting at ``starts`` on a grid ``spacing`` apart."""
    if not starts or bars <= 0:
        return 0.0
    length = bars * BAR
    places = sorted(set(range(0, length, spacing)) | starts)
    ordered = sorted(starts)
    total = 0
    for n, start in enumerate(ordered):
        following = ordered[n + 1] if n + 1 < len(ordered) else ordered[0] + length
        silent = [weight(p % length) for p in _between(places, start, following, length)]
        heaviest = max(silent, default=weight(start))
        total += max(heaviest - weight(start), 0)
    played = len({start // BAR for start in starts})
    return total / played


def _between(places: Sequence[int], start: int, end: int, length: int) -> list[int]:
    """The places strictly between two notes, wrapping past the take's end."""
    found = list(places[bisect.bisect_right(places, start) : bisect.bisect_left(places, end)])
    if end > length:
        found += [p + length for p in places[: bisect.bisect_left(places, end - length)]]
    return found


def of(score: Score, found: Sequence[Event]) -> dict[str, object]:
    """The report's syncopation: each voice with notes on a grid, and the drums
    together, the sum of theirs (REQ-BEN-21). Reported, not judged."""
    voices = [v for v in score.voices if _measured(v)]
    each = {v.name: measure(onsets(v, found), _grid(v), score.bars) for v in voices}
    drums = [each[v.name] for v in voices if not v.melodic]
    return {
        "voices": {name: round(value, PLACES) for name, value in each.items()},
        "drums": round(sum(drums), PLACES) if drums else None,
    }
