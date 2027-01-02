"""Choosing the parts for a brief (spec/components/briefs.md: REQ-ASM-03, REQ-ASM-05)."""

from __future__ import annotations

from collections import Counter
from dataclasses import replace

import pytest

from mph.brief import choose, voices
from mph.brief.forms import Section
from mph.parts import registry
from tests.brief import samples
from tests.brief.samples import (
    BOTH,
    DETROIT,
    FOUR,
    JERSEY,
    OFFBEATS,
    SIXTEENTHS,
    grid,
    groove,
    registry_of,
    sound,
)

BLEND = {"detroit-techno": 0.6, "jersey-garage": 0.4}
NOT_FREE = "sound/kick/borrowed"  # its licence lets nobody sell a track with it


def drawn(candidates: list[registry.Part], seed: int = 1, **asked: object) -> choose.Choice:
    styles = asked.pop("styles", DETROIT)
    found = choose.choose(candidates, styles=styles, draw=choose.seeded(seed, "x"), **asked)  # type: ignore[arg-type]
    assert found is not None
    return found


# --- how a part scores -------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-03")
@pytest.mark.parametrize(
    ("styles", "score"),
    [
        (BOTH, 1.0),  # it fits every style of the blend
        (DETROIT, 0.6),  # Detroit's share, and no more
        (JERSEY, 0.4),
        (BLEND, 0.52),  # it comes from a take in the same blend
        ({"acid-house": 1.0, "jersey-garage": 0.4}, 0.16),  # it only borrows from Jersey
    ],
)
def test_a_part_scores_by_how_well_it_fits_each_style_of_the_blend(
    styles: dict[str, float], score: float
) -> None:
    assert drawn([grid("kick", "a", styles=styles)], styles=BLEND).score == pytest.approx(score)


@pytest.mark.req("REQ-ASM-03")
def test_a_part_scores_by_its_stars_and_an_unrated_one_counts_as_a_pass() -> None:
    scores = {stars: drawn([grid("kick", "a", stars=stars)]).score for stars in (5, 4, 3, None)}
    assert scores == {5: 1.0, 4: 0.8, 3: 0.6, None: 0.6}
    # the catalogue's stars count before the ones the part recorded
    rated = drawn([grid("kick", "a", stars=5)], stars_of=lambda _: 4)
    assert (rated.score, rated.stars) == (0.8, 4)


@pytest.mark.req("REQ-ASM-03")
def test_a_part_scores_by_the_tags_asked_for_that_it_carries() -> None:
    both = grid("kick", "both", tags=("dark", "rolling"))
    one = grid("kick", "one", tags=("dark",))
    none = grid("kick", "none")
    found = drawn([both, one, none], tags=("dark", "rolling"))
    scores = {found.part.id: found.score, **{o.part.id: o.score for o in found.others}}
    # a part that carries none of them isn't a candidate
    assert scores == {"pattern/kick/both": 1.0, "pattern/kick/one": 0.75}


@pytest.mark.req("REQ-ASM-12")
def test_what_else_matters_in_a_slot_counts_towards_the_score() -> None:
    parts = [grid("rim", "a", stars=5), grid("rim", "b", stars=5), grid("rim", "c", stars=5)]
    worth = {"pattern/rim/a": 1.0, "pattern/rim/b": 0.5, "pattern/rim/c": 0.4}
    choices = [drawn(parts, seed, worth=lambda p: worth[p.id]) for seed in range(40)]
    assert {c.part.id for c in choices} == {"pattern/rim/a", "pattern/rim/b"}
    for found in choices:
        scores = {found.part.id: found.score, **{o.part.id: o.score for o in found.others}}
        assert scores == worth


# --- the draw ----------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-03")
def test_the_seed_draws_from_the_best_few_the_better_the_likelier() -> None:
    parts = [
        grid("kick", "best", styles=BOTH, stars=5),
        grid("kick", "good", styles=BOTH, stars=4),
        grid("kick", "half", styles=DETROIT, stars=5),  # 0.6 of the blend: over half the best
        grid("kick", "poor", styles=JERSEY, stars=5),  # 0.4 of it: under half
    ]
    picks = Counter(drawn(parts, seed, styles=BLEND).part.id for seed in range(400))
    assert set(picks) == {"pattern/kick/best", "pattern/kick/good", "pattern/kick/half"}
    assert picks["pattern/kick/best"] > picks["pattern/kick/half"] > 40
    many = [grid("kick", f"k{n}") for n in range(9)]
    assert len({drawn(many, seed).part.id for seed in range(400)}) == choose.BEST_FEW


@pytest.mark.req("REQ-ASM-03")
def test_the_same_seed_draws_the_same_part_and_names_the_best_of_the_rest() -> None:
    parts = [grid("kick", f"k{n}", stars=5 - n % 3) for n in range(6)]
    first, again = drawn(parts, 7), drawn(list(reversed(parts)), 7)
    assert first == again  # whatever order the parts came in
    assert len(first.others) == choose.OTHERS and first.part not in [o.part for o in first.others]
    assert [o.score for o in first.others] == sorted((o.score for o in first.others), reverse=True)
    assert len({drawn(parts, seed).part.id for seed in range(20)}) > 1  # another seed, another one


@pytest.mark.req("REQ-ASM-03")
def test_changing_one_slot_leaves_the_others_alone() -> None:
    kicks = [grid("kick", f"k{n}") for n in range(4)]
    claps = [grid("clap", f"c{n}") for n in range(4)]
    sounds = [sound("kick", "s", "mph_kick"), sound("clap", "s", "mph_clap")]
    section = (Section("groove", 1, 8, ("kick", "clap")),)

    def claps_of(seed: int, *more: registry.Part) -> str:
        work = samples.work(registry_of(*kicks, *claps, *sounds, *more), seed=seed)
        return next(s for s in voices.slots(work, section) if s.role == "clap").pattern.part.id

    for seed in range(1, 9):
        assert claps_of(seed) == claps_of(seed, grid("kick", "k9", stars=5))


@pytest.mark.req("REQ-ASM-03")
def test_a_pinned_part_is_taken_as_it_is() -> None:
    parts = [
        *samples.groove(),
        grid("kick", "unlikely", samples.BACKBEAT, styles={"dub-techno": 1.0}, stars=None),
    ]
    found = samples.assembled(
        registry_of(*parts), form=["groove 16"], parts={"kick": "pattern/kick/unlikely"}
    )
    kick = next(v for v in found.voices if v.role == "kick")
    assert kick.pattern.pinned and kick.pattern.part.id == "pattern/kick/unlikely"
    assert not kick.pattern.stand_in and found.gaps == ()
    assert kick.sound is not None and not kick.sound.pinned  # its sound is still chosen


# --- what may be chosen ------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-03")
def test_a_track_plays_on_one_grid() -> None:
    """A shaker in triplets isn't drawn for a groove in sixteenths, nor the other way."""
    straight = grid("shaker", "straight", samples.EIGHTHS, styles={"west-african": 0.5})
    triplet = grid("shaker", "triplet", samples.TRIPLETS, styles={"west-african": 1.0})
    bells = [
        grid("bell", f"b{n}", samples.TRIPLETS, styles={"west-african": 1.0}) for n in range(3)
    ]
    sixteenths = [grid(r, "a", styles={"west-african": 1.0}) for r in ("kick", "clap", "chh")]
    section = (Section("groove", 1, 8, ("shaker",)),)

    def shaker(*parts: registry.Part) -> set[str]:
        ids = set()
        for seed in range(1, 21):
            work = samples.work(registry_of(*parts), styles={"west-african": 1}, seed=seed)
            ids |= {s.pattern.part.id for s in voices.slots(work, section)}
        return ids

    assert shaker(straight, triplet, *sixteenths) == {"pattern/shaker/straight"}
    assert shaker(straight, triplet, *bells) == {"pattern/shaker/triplet"}
    assert shaker(triplet, *sixteenths) == {"pattern/shaker/triplet"}  # there is no other


@pytest.mark.req("REQ-ASM-03")
def test_a_blend_s_weights_decide_its_grid_not_how_many_patterns_each_style_has() -> None:
    bells = [
        grid("bell", f"b{n}", samples.TRIPLETS, styles={"west-african": 1.0}) for n in range(2)
    ]
    breaks = [grid("chh", f"c{n}", styles={"breakbeat": 1.0}) for n in range(9)]
    anybody = [grid("kick", f"k{n}", styles={"west-african": 1, **BLEND}) for n in range(3)]
    known = registry_of(*bells, *breaks, *anybody)

    def triplets(**styles: float) -> bool:
        blend = {name.replace("_", "-"): weight for name, weight in styles.items()}
        return choose.mostly_triplets(known, blend)

    assert triplets(west_african=0.6, breakbeat=0.4)
    assert not triplets(west_african=0.4, breakbeat=0.6)
    assert triplets(west_african=0.1, unheard_of=0.9)  # a style with no pattern has no say
    assert not triplets(unheard_of=1.0)


# --- how a track swings ------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_a_track_swings_as_its_styles_do_whatever_its_seed_draws() -> None:
    """Dean, of a Jersey garage shuffle at 2 stars: "Not enough swing"."""
    hats = [grid("chh", f"h{n}", SIXTEENTHS, styles=JERSEY, swing=0.6 + n / 50) for n in range(3)]
    known = registry_of(*groove(), grid("kick", "jersey", FOUR, styles=JERSEY), *hats)
    asked = {"styles": JERSEY, "form": ["groove 16: kick chh"]}
    made = [samples.assembled(known, **asked, seed=seed) for seed in range(1, 9)]
    assert len({v.pattern.part.id for m in made for v in m.voices if v.role == "chh"}) == 3
    assert {m.swing for m in made} == {0.62}  # the mean of the three, and no more than that
    assert samples.assembled(known, **asked, swing=0.55).track["swing"] == 0.55


@pytest.mark.req("REQ-ASM-09")
def test_a_style_swings_as_what_is_its_own_does_by_the_notes_that_swing_moves() -> None:
    hat = grid("chh", "swung", SIXTEENTHS, styles=JERSEY, swing=0.62)
    eighths = grid("ohh", "off", OFFBEATS, styles=JERSEY)  # swing moves none of its notes

    def swing(*more: registry.Part, **styles: float) -> float:
        blend = {name.replace("_", "-"): weight for name, weight in styles.items()} or JERSEY
        known = registry_of(hat, grid("kick", "four", FOUR, styles=JERSEY), eighths, *more)
        return choose.styled_swing(known, blend)

    assert swing() == 0.62  # a straight kick says nothing of how the style swings
    half = grid("shaker", "straight", ". x . . . x . . . x . . . x . .", styles=JERSEY)
    assert swing(half) == 0.58  # its take was straight, with half the hat's notes there
    written = replace(half, sources=(), made="by hand")
    assert swing(written) == 0.62  # nobody played it, and it doesn't say
    assert swing(replace(written, swing=0.5)) == 0.58  # it says it is straight
    lent = {"detroit-techno": 1.0, "jersey-garage": 0.4}
    assert swing(replace(half, styles=lent)) == 0.62  # it only borrows from the style
    straight = grid("chh", "detroit", SIXTEENTHS)
    assert swing(straight, detroit_techno=0.5, jersey_garage=0.5) == 0.56
    assert swing(straight, detroit_techno=0.9, jersey_garage=0.1) == 0.51
    assert swing(unheard_of=0.9, jersey_garage=0.1) == 0.62  # a style with no pattern has no say
    assert swing(unheard_of=1.0) == 0.5


# --- what sounds it may use --------------------------------------------------------------


@pytest.mark.req("REQ-ASM-03")
@pytest.mark.parametrize(
    ("allowed", "ids"),
    [
        ("synth", {"sound/kick/made", "sound/kick/surge"}),
        ("free", {"sound/kick/made", "sound/kick/surge", "sound/kick/found", "sound/kick/theirs"}),
        ("library", {"sound/kick/sampled", "sound/kick/found", "sound/kick/theirs", NOT_FREE}),
    ],
)
def test_a_sound_is_one_the_brief_allows(allowed: str, ids: set[str]) -> None:
    """Free ones are synthesised, or recordings anyone may publish with (REQ-PRJ-05)."""
    surge = {"sound": {"role": "kick"}, "renoise": {"plugin": "Surge XT"}}
    parts = registry_of(
        sound("kick", "made", "mph_kick"),
        sound("kick", "sampled"),
        samples.part("sound", "kick", "surge", surge),
        sound("kick", "found", licence="cc0"),
        sound("kick", "theirs", licence="cc-by"),
        sound("kick", "borrowed", licence="cc-by-nc"),
    )
    found = choose.sounds(parts, "kick", samples.brief_of(sounds=allowed))
    assert {p.id for p in found} == ids


@pytest.mark.req("REQ-ASM-03")
def test_a_line_s_sound_from_a_pushed_control_stands_back() -> None:
    """A 303 that only a declared variant's take played, its cutoff wide open, isn't
    held to accents that sound brighter; a drum's variant has no such trouble."""

    def allowed(role: str, *parts: registry.Part) -> set[str]:
        found = choose.sounds(registry_of(*parts), role, samples.brief_of())
        return {p.name for p in found}

    def played(name: str, role: str, variant: str) -> registry.Part:
        found = sound(role, name, f"mph_{role}")
        return replace(found, sources=(replace(found.sources[0], variant=variant),))

    line = samples.line("acid", "squelch", "A1 A1 A2 A1", "x . x .")
    scored, opened = played("scored", "acid", "supercollider"), played("open", "acid", "wide-open")
    unheard = samples.made(sound("acid", "unheard", "mph_acid"))

    assert allowed("acid", line, scored, opened, unheard) == {"scored", "unheard"}
    assert allowed("acid", line, opened) == {"open"}  # there is no other

    kicks = [played("scored", "kick", "supercollider"), played("boomy", "kick", "boomy")]
    assert allowed("kick", grid("kick", "four"), *kicks) == {"scored", "boomy"}


# --- stand-ins (REQ-ASM-05) --------------------------------------------------------------


@pytest.mark.req("REQ-ASM-05")
def test_a_stand_in_carries_the_tags_asked_for_whatever_its_styles() -> None:
    dub = grid("bass", "dub", styles={"dub-techno": 1.0}, tags=("deep",))
    acid = grid("bass", "acid", styles={"acid-house": 1.0}, stars=4)
    for seed in range(30):
        nearest = drawn([dub, acid], seed, tags=("deep",))
        assert nearest.part is dub and nearest.stand_in
    # a tag that none of them carries doesn't count
    drawn_without = [drawn([dub, acid], seed, tags=("squelchy",)) for seed in range(30)]
    assert {c.part.id for c in drawn_without} == {"pattern/bass/dub", "pattern/bass/acid"}
    assert not drawn([dub], styles={"dub-techno": 1.0}, tags=("squelchy",)).stand_in
    assert choose.choose([], styles=DETROIT, draw=choose.seeded(1)) is None


@pytest.mark.req("REQ-ASM-03")
@pytest.mark.req("REQ-ASM-05")
def test_a_tag_counts_for_the_kind_of_part_that_carries_it() -> None:
    """A rolling bass is a pattern's word, a dark one a sound's: ask for both."""
    parts = registry_of(
        *samples.groove(),
        samples.line("bass", "busy", "A1 " * 15 + "A1", "x " * 15 + "x", tags=("rolling",)),
        sound("bass", "deep", "mph_bass", tags=("dark",), pitched=True),
    )
    for seed in range(1, 11):
        found = samples.assembled(
            parts, form=["groove 16"], tags={"bass": ["rolling", "dark"]}, seed=seed
        )
        bass = next(v for v in found.voices if v.role == "bass")
        assert bass.pattern.part.id == "pattern/bass/busy"
        assert bass.sound is not None and bass.sound.part.id == "sound/bass/deep"
        assert found.gaps == ()
    odd = samples.assembled(parts, form=["groove 16"], tags={"bass": ["rolling", "purple"]})
    assert [(g.what, g.fill) for g in odd.gaps] == [
        ("no bass part carries the tag purple", "chosen without it")
    ]
