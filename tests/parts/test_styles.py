"""A whole track in every style that one of mph's own forms fits, from a brief of two
lines (spec/components/briefs.md, REQ-PRT-06)."""

from __future__ import annotations

import re
from collections.abc import Sequence
from itertools import batched, groupby

import pytest

from mph.bench.score import bars_of
from mph.brief import check, choose, harmony, together, turnaround
from mph.brief.assembly import Assembly
from mph.parts import registry
from mph.parts.registry import FORM, MIX, PATTERN, PRODUCTION, ROOT, Part
from tests.brief import samples

KNOWN = registry.discover()
PLAYED = harmony.by_take(KNOWN.of(PATTERN))
PAGE = (ROOT / "README.md").read_text(encoding="utf-8")
STYLES = re.findall(r"^\| `([a-z-]+)` \| `[a-z-]+` \|", PAGE, re.MULTILINE)  # its table of them
SEEDS = range(1, 7)
CLOSE = "parts play together in BM-"  # the one thing it may be told (REQ-ASM-12)
RUB = 1 / 3  # of the time a line sounds with the others, in which it clashes at most
IN_A_ROW = 3  # times at most that a beat plays one bar, before its phrase turns (REQ-ASM-21)


def two_lines(seed: int, **styles: float) -> Assembly:
    """The track of a brief that says its styles and a seed, with synths alone."""
    return samples.assembled(KNOWN, styles=styles, seed=seed)


def whole(made: Assembly, seed: int) -> None:
    """Whether a track misses nothing, lasts, each voice has a place, its lines go
    together and its beat isn't one bar over and over."""
    assert [gap.what for gap in made.gaps if CLOSE not in gap.what] == [], seed
    assert made.mix is not None
    placed = made.mix.part.body["voices"].keys()
    assert [v.name for v in made.voices if v.role not in placed and v.strip is None] == [], seed
    assert made.thin == (), seed
    assert made.form is not None
    if made.form.part.made:  # one from a take is as long as Dean passed it
        assert made.track["bars"] * 240 / made.form.part.bpm > 300, seed  # five minutes or more
    # a line that plays another role's goes with the others as that one does (REQ-ASM-19)
    own = [v for v in made.voices if v.line is None and harmony.pitched(v.pattern.part.body)]
    lines = list({v.pattern.part.id: v.pattern.part for v in own}.values())
    for part in lines:
        assert rubs(made, part, lines) < RUB, (seed, part.id)
    assert in_a_row(made) <= IN_A_ROW, seed


def in_a_row(made: Assembly) -> int:
    """The most times in a row that a track's beat, a kick, a backbeat, a hat or a hand with
    another of them, plays the same bar in a phrase."""
    grids = {
        v.name: bars_of(made.track["voices"][v.name]["grid"])
        for v in made.voices
        if v.role in turnaround.ROLES and "grid" in v.pattern.part.body
    }
    most = 0
    for section in made.track["sections"]:
        beat = [grids[name] for entry in section["play"] if (name := entry.split("@")[0]) in grids]
        first, last = section["bars"]
        bars = [[grid[n % len(grid)] for grid in beat] for n in range(first - 1, last)]
        if len(beat) > 1:
            same = (len([*run]) for phrase in batched(bars, 8) for _, run in groupby(phrase))
            most = max(most, *same)
    return most


def rubs(made: Assembly, part: Part, lines: Sequence[Part]) -> float:
    """How much of the time that a line plays with others it clashes with them, over all
    the sections it plays in, as they are heard."""
    roles = {role for section in made.sections for role in section.roles}
    beside = {
        section: together.beside(part, [p for p in lines if p.role in section.roles], [section])
        for section in made.sections
        if part.role in section.roles
    }
    bars = {section: section.last - section.first + 1 for section, found in beside.items() if found}
    rubbed = sum(
        n * together.clash(part, beside[section], made.key, PLAYED, roles)
        for section, n in bars.items()
    )
    return rubbed / sum(bars.values()) if bars else 0.0


@pytest.mark.req("REQ-PRT-06")
def test_the_page_about_the_parts_lists_every_style_a_form_fits() -> None:
    assert sorted(STYLES) == sorted({style for form in KNOWN.of(FORM) for style in form.styles})


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.parametrize("style", STYLES)
def test_a_style_has_a_form_a_mix_and_parts_of_its_own(style: str) -> None:
    """Whoever its form names has a pattern and a synthesised sound, and a mix made to
    carry a whole track has a place for them all."""
    own = [form for form in KNOWN.of(FORM) if form.styles.get(style) == 1.0]
    assert own
    for form in own:
        assert choose.playable(KNOWN, samples.brief_of(styles={style: 1.0}), form) == 1.0, form.id
        mixes = [m for m in KNOWN.of(MIX) if m.fit(style) and PRODUCTION in m.tags]
        assert max(together.mixes(m, form.roles()) for m in mixes) == 1.0, form.id


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.req("REQ-ASM-21")
@pytest.mark.parametrize("style", STYLES)
def test_two_lines_make_a_whole_track_with_nothing_missing(style: str) -> None:
    for seed in SEEDS:
        whole(two_lines(seed, **{style: 1.0}), seed)


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.req("REQ-BRF-03")
@pytest.mark.parametrize("style", STYLES)
def test_a_blend_of_two_styles_misses_nothing_either(style: str) -> None:
    """The one that comes first is the heavier. The brief's check says the same."""
    for other in (s for s in STYLES if s != style):
        blend = {style: 0.6, other: 0.4}
        asked = samples.brief_of(styles=blend)
        found = check.check(asked, KNOWN, has_sound=None, installed=lambda engine: True)
        assert [gap.what for gap in found.gaps] == [], other
        for seed in (1, 2):
            whole(two_lines(seed, **blend), seed)


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.req("REQ-ASM-09")
def test_jersey_garage_swings_as_it_should() -> None:
    """Inside the 58 to 63% its makers give (docs/research/forms-and-lines.md)."""
    assert {two_lines(seed, **{"jersey-garage": 1.0}).swing for seed in SEEDS} == {0.62}


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.req("REQ-PRT-03")
def test_breakbeat_is_not_made_of_the_chop_that_lost_its_stars() -> None:
    """Dean, 2027-01-01, of BM-DRUM-09's first takes, at 2 stars where they had 5: "I think
    we can do better with current capabilities"."""
    tracks = [two_lines(seed, breakbeat=1.0) for seed in SEEDS]
    chops = {v.pattern.part.id for made in tracks for v in made.voices if v.role == "break"}
    assert len(chops) > 1
    assert "pattern/break/bm-drum-09" not in chops


@pytest.mark.req("REQ-PRT-06")
@pytest.mark.parametrize("style", STYLES)
def test_a_style_has_more_than_one_track_in_it(style: str) -> None:
    """Another seed is another track, not the same one with another hat."""
    heard = set()
    for seed in SEEDS:
        made = two_lines(seed, **{style: 1.0})
        low = next(v for v in made.voices if v.role in ("bass", "sub", "acid"))
        assert low.sound is not None
        heard.add((low.pattern.part.id, low.sound.part.id))
    assert len(heard) > 1
