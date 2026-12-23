"""What an assembled project is made of (spec/components/briefs.md: REQ-ASM-01 to
REQ-ASM-05 and REQ-ASM-09 to REQ-ASM-11): its form, its voices and the parts
they play, its mix, and the gaps found on the way. ``assemble.py`` works it
out, ``written.py`` writes it as score files and ``explain.py`` explains it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from typing import Any

from mph.bench import score
from mph.bench.score import Score, ScoreError
from mph.brief import choose
from mph.brief.brief import Brief, BriefError
from mph.brief.check import Gap
from mph.brief.choose import Choice, StarsOf
from mph.brief.forms import Section
from mph.brief.turns import Turns
from mph.config import MasterTargets
from mph.parts.registry import Part, Registry

TRACK, BLOCK = "05", "01"  # a project's benchmarks (the new-track skill's layout)


def benchmark_id(brief: Brief, number: str) -> str:
    return f"BM-{brief.code}-{number}"


def scored(brief: Brief, track: Mapping[str, Any], block: tuple[int, int] | None = None) -> Score:
    """A whole track's tables as the score they render as, or a block of its bars."""
    try:
        whole = score.parse(dict(track))
        return whole if block is None else score.excerpt(whole, *block, id=whole.id)
    except (ScoreError, ValueError, KeyError, TypeError) as exc:
        raise BriefError(
            f"{brief.project}: its parts don't make a score mph can play: {exc}"
        ) from exc


@dataclass(slots=True)
class Work:
    """What an assembly works from, and the gaps it finds."""

    brief: Brief
    registry: Registry
    targets: MasterTargets
    stars_of: StarsOf
    gaps: list[Gap] = field(default_factory=list)
    bars: int = 0  # the whole track's, once its form is laid out
    triplets: bool = field(init=False)  # the grid it plays on; False: sixteenths

    def __post_init__(self) -> None:
        self.triplets = choose.mostly_triplets(self.registry, self.brief.styles)

    def gap(self, what: str, instead: str) -> None:
        """What was asked for that no part fits, and what stands in for it."""
        found = Gap(what, instead)
        if found not in self.gaps:
            self.gaps.append(found)

    def tagged(self, role: str, tags: Iterable[str]) -> tuple[str, ...]:
        """Those of the tags a role's parts carry (or the mixes, or the forms), and
        a gap for each that none does."""
        have = choose.carried(choose.of_role(self.registry, role), tags)
        for tag in (t for t in tags if t not in have):
            self.gap(f"no {role} part carries the tag {tag}", "chosen without it")
        return have

    def blend(self) -> str:
        return ", ".join(f"{style} {weight:.0%}" for style, weight in self.brief.styles.items())


@dataclass(frozen=True, slots=True)
class Voice:
    """One role's pattern and sound as they play in some of the sections."""

    name: str  # in the score
    role: str
    pattern: Choice
    sound: Choice | None  # None: mph's own synth stands in
    feel: Choice | None  # the played pattern it borrows its feel from, if any
    sections: tuple[int, ...]  # which of the form's sections it plays in
    table: Mapping[str, Any]  # as the score writes it
    fitted: tuple[str, ...] = ()  # how the parts were fitted, in words
    rhythm: Choice | None = None  # the drum whose figure a line plays its notes in, if any
    turns: Turns = field(default_factory=Turns)  # the brief's knobs for it, by section
    left: tuple[str, ...] = ()  # those that aren't its own, for its strip


def closest(voices: Iterable[Voice]) -> tuple[str, tuple[str, ...]]:
    """The benchmark that plays the most of these roles' patterns together, and
    those roles (REQ-ASM-12). A line in a rhythm of its own is nobody else's."""
    found: dict[str, dict[str, None]] = {}
    for voice in voices:
        if voice.rhythm is None:
            for benchmark, _ in voice.pattern.part.takes:
                found.setdefault(benchmark, {})[voice.role] = None
    name = max(sorted(found), key=lambda n: len(found[n]), default="")
    return name, tuple(found.get(name, ()))


@dataclass(frozen=True, slots=True)
class Used:
    """A part the project was made from, and the voices or tables it became."""

    part: Part
    stars: int | None
    plays: tuple[str, ...]
    stand_in: bool = False  # it doesn't fit the brief's styles


@dataclass(frozen=True, slots=True)
class Assembly:
    brief: Brief
    sections: tuple[Section, ...]
    form: Choice | None  # the form part; None when the brief wrote its form out
    bpm: float
    swing: float
    key: str | None
    voices: tuple[Voice, ...]
    mix: Choice | None
    mix_fitted: tuple[str, ...]  # how the mix was fitted, in words
    block: tuple[int, int]
    gaps: tuple[Gap, ...]
    thin: tuple[str, ...]  # what its fullest section has none of, in words (REQ-ASM-14)
    track: Mapping[str, Any]  # the whole track's score, as its file holds it

    @property
    def track_id(self) -> str:
        return benchmark_id(self.brief, TRACK)

    @property
    def block_id(self) -> str:
        return benchmark_id(self.brief, BLOCK)

    def used(self) -> tuple[Used, ...]:
        """Every part the project was made from, and what each became."""
        found: dict[str, Used] = {}
        choices = [(self.form, "sections"), (self.mix, "mix")]
        for voice in self.voices:
            choices += [(voice.pattern, voice.name), (voice.sound, voice.name)]
            choices += [
                (voice.feel, f"{voice.name}'s feel"),
                (voice.rhythm, f"{voice.name}'s rhythm"),
            ]
        for choice, plays in choices:
            if choice is None:
                continue
            have = found.get(choice.part.id)
            names = (*(have.plays if have else ()), plays)
            found[choice.part.id] = Used(
                choice.part, choice.stars, tuple(dict.fromkeys(names)), choice.stand_in
            )
        return tuple(sorted(found.values(), key=lambda u: u.part.id))
