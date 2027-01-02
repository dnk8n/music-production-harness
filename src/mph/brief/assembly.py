"""What an assembled project is made of (spec/components/briefs.md: REQ-ASM-01 to
REQ-ASM-05 and REQ-ASM-09 to REQ-ASM-11): its form, its voices and the parts
they play, its mix, and the gaps found on the way. ``assemble.py`` works it
out, ``written.py`` writes it as score files and ``explain.py`` explains it.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import Any

from mph.bench import score
from mph.bench.score import Score, ScoreError
from mph.brief import choose, harmony
from mph.brief.brief import Brief, BriefError
from mph.brief.check import Gap
from mph.brief.choose import Choice, StarsOf, Worth, seeded
from mph.brief.forms import Section
from mph.brief.turns import Turns
from mph.config import MasterTargets
from mph.parts.registry import PATTERN, Part, Registry, Source

TRACK, BLOCK = "05", "01"  # a project's benchmarks (the new-track skill's layout)
A_FEW = 4  # patterns in common with one take that are more than anybody's kick and hats


def benchmark_id(brief: Brief, number: str) -> str:
    return f"BM-{brief.code}-{number}"


def elsewhere(brief: Brief, part: Part) -> tuple[Source, ...]:
    """The takes of other projects that a part has been played in. The project's own
    don't count: they say nothing of where the part is from (REQ-ASM-12)."""
    return tuple(s for s in part.sources if not s.benchmark.startswith(benchmark_id(brief, "")))


def too_close(shared: int, roles: int) -> bool:
    """Whether one take plays so many of a track's patterns that it may sound like that
    one (REQ-ASM-12)."""
    return shared >= A_FEW and shared * 2 > roles


def scored(brief: Brief, track: Mapping[str, Any], block: tuple[int, int] | None = None) -> Score:
    """A whole track's tables as the score they render as, or a block of its bars."""
    try:
        whole = score.parse(dict(track))
        return whole if block is None else score.excerpt(whole, *block, id=whole.id)
    except (ScoreError, ValueError, KeyError, TypeError) as exc:
        raise BriefError(
            f"{brief.project}: its parts don't make a score mph can play: {exc}"
        ) from exc


@dataclass(frozen=True, slots=True)
class Drawn:
    """What the seed drew for a track, and what its styles gave: a track that is there
    already keeps them (REQ-ASM-16)."""

    parts: Mapping[str, str] = field(default_factory=dict)  # a slot -> a part's id, "" for none
    bpm: float | None = None  # its styles' tempo
    triplets: bool | None = None  # the grid most of their patterns are on
    played: frozenset[str] = field(default=frozenset(), compare=False)  # the ids of all it had
    swing: float | None = None  # its styles', as its tempo is


@dataclass(slots=True)
class Work:
    """What an assembly works from, and what it draws and the gaps it finds."""

    brief: Brief
    registry: Registry
    targets: MasterTargets
    stars_of: StarsOf
    had: Drawn = field(default_factory=Drawn)  # the last time, when the brief asks the same
    gaps: list[Gap] = field(default_factory=list)
    drawn: dict[str, str] = field(default_factory=dict)  # this time
    choices: dict[str, Choice | None] = field(default_factory=dict)  # and what each was
    patterns: list[Part] = field(default_factory=list)  # as the track gets them
    lines: list[Part] = field(default_factory=list)  # and those with notes of their own
    played: harmony.Played = field(init=False)  # the lines of each take
    sections: tuple[Section, ...] = ()  # the track's, once its form is laid out
    styled: float = field(init=False)  # its styles' tempo
    swing: float = field(init=False)  # and their swing
    triplets: bool = field(init=False)  # the grid it plays on; False: sixteenths

    def __post_init__(self) -> None:
        had, known = self.had, (self.registry, self.brief.styles)
        self.styled = choose.styled_tempo(*known) if had.bpm is None else had.bpm
        self.swing = choose.styled_swing(*known) if had.swing is None else had.swing
        self.triplets = choose.mostly_triplets(*known) if had.triplets is None else had.triplets
        self.played = harmony.by_take(self.registry.of(PATTERN))

    @property
    def bars(self) -> int:
        """The whole track's."""
        return self.sections[-1].last if self.sections else 0

    @property
    def roles(self) -> frozenset[str]:
        """Everyone who plays in some section."""
        return frozenset(role for section in self.sections for role in section.roles)

    def before(self, *slot: str) -> str | None:
        """The part a slot had by its id, "" for none, or None when the track hadn't it."""
        return self.had.parts.get(" ".join(slot))

    def keep(self, part_id: str, *slot: str) -> None:
        """Record what a slot has, for the next time."""
        self.drawn[" ".join(slot)] = part_id

    def ruled(self, says: str, part: Choice | None, *slot: str) -> str:
        """What a rule of mph's says of a slot, or "" in a track that had the part before
        mph had the rule: it keeps what it was (REQ-ASM-16)."""
        found = self.before(*slot)
        if found is None:
            found = "" if part is not None and part.part.id in self.had.played else says
        self.keep(found, *slot)
        return found

    def draw(
        self,
        candidates: Sequence[Part],
        *slot: str,
        tags: Sequence[str] = (),
        worth: Worth = lambda part: 1.0,
    ) -> Choice | None:
        """A part for a slot, named by what it is for: the one the track had, or else
        one the seed draws. A slot is drawn once, whatever the track gets after it."""
        named = (*slot, *tags)
        label = " ".join(named)
        if label not in self.choices:
            found = choose.choose(
                candidates,
                styles=self.brief.styles,
                tags=tags,
                draw=seeded(self.brief.seed, *named),
                stars_of=self.stars_of,
                worth=worth,
                had=self.before(*named) or "",
            )
            self.choices[label] = found
            self.keep("" if found is None else found.part.id, *named)
        return self.choices[label]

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
    strip: Choice | None = None  # the mix that lends it a strip, when the track's has none
    line: Part | None = None  # another role's pattern, whose notes it plays (REQ-ASM-19)


def closest(brief: Brief, voices: Iterable[Voice]) -> tuple[str, tuple[str, ...]]:
    """The benchmark of another project that plays the most of these roles' patterns
    together, and those roles (REQ-ASM-12). A line in a rhythm of its own is nobody
    else's, and nor is one that follows another role's. The first version of a track
    stands for them all."""
    found: dict[str, dict[str, None]] = {}
    playing = list(voices)
    roles = {voice.role for voice in playing}
    for voice in playing:
        lead = None if voice.pattern.pinned else voice.pattern.part.follows
        if voice.rhythm is None and (lead is None or lead.role not in roles):
            for source in elsewhere(brief, voice.pattern.part):
                found.setdefault(source.track, {})[voice.role] = None
    name = max(sorted(found), key=lambda n: len(found[n]), default="")
    return name, tuple(found.get(name, ()))


@dataclass(frozen=True, slots=True)
class Used:
    """A part the project was made from, and the voices or tables it became."""

    part: Part
    stars: int | None
    plays: tuple[str, ...]
    stand_in: bool = False  # it doesn't fit the brief's styles
    moved: bool = False  # it plays in another key, or over other sections, than it has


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
    drawn: Drawn = field(default_factory=Drawn)  # what the seed drew for it
    moved: frozenset[str] = frozenset()  # the ids of parts it plays in another key, or
    # over other sections, than they have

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
                (voice.strip, f"{voice.name}'s strip"),
            ]
        for choice, plays in choices:
            if choice is None:
                continue
            have = found.get(choice.part.id)
            names = (*(have.plays if have else ()), plays)
            found[choice.part.id] = Used(
                choice.part,
                choice.stars,
                tuple(dict.fromkeys(names)),
                choice.stand_in,
                choice.part.id in self.moved,
            )
        return tuple(sorted(found.values(), key=lambda u: u.part.id))
