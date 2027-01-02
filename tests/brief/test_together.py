"""Whether a track's parts go together: a form and a mix the parts can fill, lines
that don't clash, chords with their own bass, and no more of one take than makes the
track its own (spec/components/briefs.md: REQ-ASM-12, REQ-ASM-17, REQ-ASM-18)."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import replace
from typing import Any

import pytest

from mph.brief import choose, forms, together
from mph.brief.assembly import Assembly, closest
from mph.parts.registry import PRODUCTION, Part, Source
from tests.brief import samples
from tests.brief.samples import grid, line, part, registry_of, sound

HELD = "x" + " -" * 15
ONCE = "x" + " ." * 15
SEEDS = range(1, 21)


def form(name: str, *roles: str, **fields: Any) -> Part:
    sections = [{"name": "A", "bars": [1, 16], "play": list(roles)}]
    return part("form", "house", name, {"sections": sections}, **fields)


def mix(name: str, *roles: str, **fields: Any) -> Part:
    strips = {role: {"level": -1} for role in roles}
    return part("mix", "house", name, {"voices": strips}, **{"tags": (PRODUCTION,), **fields})


def held(role: str, note: str, name: str = "", /, **fields: Any) -> Part:
    """A line that holds one note, in C minor unless it says another key."""
    chord = fields.pop("chord", None)
    body = {"notes": " ".join([note] * 16), "gate": fields.pop("gate", HELD)}
    body |= {"chord": list(chord)} if chord else {}
    called = name or note.lower().replace("#", "s")
    return part("pattern", role, called, body, **{"key": "C minor", **fields})


def played(found: Assembly, role: str) -> set[str]:
    """The names of the patterns a role plays, one for each voice it has."""
    return {v.pattern.part.name for v in found.voices if v.role == role}


# --- a form and a mix the parts can fill (REQ-ASM-17) ------------------------------------


@pytest.mark.req("REQ-ASM-17")
def test_a_form_that_the_parts_can_play_comes_before_one_they_cant() -> None:
    whole, more = form("whole", "kick", "clap"), form("more", "kick", "clap", "vox")
    for seed in SEEDS:
        track = samples.assembled(registry_of(*samples.groove(), whole, more), seed=seed)
        assert track.form is not None and track.form.part is whole
    alone = samples.assembled(registry_of(*samples.groove(), more))
    assert alone.form is not None and alone.form.part is more  # there is no other
    assert [(g.what, g.fill) for g in alone.gaps] == [
        ("no vox pattern among the parts", "vox is left out")
    ]


@pytest.mark.req("REQ-ASM-17")
def test_a_role_is_covered_by_a_pattern_and_a_sound_that_fit() -> None:
    """The styles, the sounds the brief allows and the parts it pins all count."""
    asks = form("asks", "kick", "clap", "bell")
    ring, struck = grid("bell", "ring"), sound("bell", "bronze", "mph_bell")

    def share(*parts: Part, **fields: Any) -> float:
        known = registry_of(*samples.groove(), *parts)
        return round(choose.playable(known, samples.brief_of(**fields), asks), 3)

    some = round((2 / 3) ** 2 * choose.UNPLAYED, 3)
    assert share(ring, struck) == 1
    assert share(ring) == share(struck) == some
    assert share(ring, sound("bell", "bronze", "mph_bell", styles=samples.JERSEY)) == some
    recorded = sound("bell", "temple")
    assert share(ring, recorded) == some  # synths alone, unless the brief says so
    assert share(ring, recorded, sounds="library") == round((1 / 3) ** 2 * choose.UNPLAYED, 3)
    assert share(ring, parts={"bell": "pattern/bell/ring"}) == 1


@pytest.mark.req("REQ-ASM-17")
def test_a_mix_counts_by_the_voices_it_has_a_strip_for() -> None:
    roles = {"kick", "clap", "chh", "bass"}
    assert together.mixes(mix("all", *roles, "vox"), roles) == 1
    assert together.mixes(mix("half", "kick", "bass", "vox"), roles) == 0.5
    assert together.mixes(mix("none"), roles) == 0
    parts = [p for p in samples.groove() if p.kind != "mix"]
    whole, bare = mix("whole", *roles, stars=3), mix("bare", stars=5)
    for seed in SEEDS:
        track = samples.assembled(registry_of(*parts, whole, bare), form=["a 16"], seed=seed)
        assert track.mix is not None and track.mix.part is whole


# --- lines that go together (REQ-ASM-18) -------------------------------------------------


@pytest.mark.req("REQ-ASM-18")
@pytest.mark.parametrize(
    ("ours", "theirs", "share"),
    [
        ("C3", "C#3", 1.0),
        ("C#5", "C3", 1.0),  # whatever the octave, and whichever of them is above
        ("C3", "B2", 1.0),
        ("C3", "B3", 0.0),  # the same two notes the other way up: a major seventh
        ("C3", "C4", 0.0),
        ("C3", "F#3", 0.0),
    ],
)
def test_a_note_clashes_with_one_a_semitone_below_it(ours: str, theirs: str, share: float) -> None:
    assert together.clash(held("stabs", ours), [held("bass", theirs)], None) == share


@pytest.mark.req("REQ-ASM-18")
def test_a_minor_chords_third_sits_over_its_ninth() -> None:
    third = held("strings", "D#4")
    ninth, root = held("stabs", "D4"), held("bass", "C2")
    assert together.clash(third, [ninth], None) == 1
    assert together.clash(third, [held("stabs", "C3", chord=(0, 14))], None) == 0
    assert together.clash(third, [held("stabs", "D4", chord=(0, 10))], None) == 1  # C is above
    # the root counts from the two lines that meet, as an ear in the breakdown hears them
    assert together.clash(third, [root, ninth], None) == 1


@pytest.mark.req("REQ-ASM-18")
def test_only_the_time_that_lines_sound_together_counts() -> None:
    high = held("strings", "C#4")
    halves = f"{'C3 ' * 8}{'G3 ' * 7}G3"
    turns = "x - - - - - - - x - - - - - - -"
    both = line("bass", "both", halves, turns, key="C minor")
    assert together.clash(both, [high], None) == 0.5
    rests = line("bass", "rests", halves, "x - - - - - - - . . . . . . . .", key="C minor")
    assert together.clash(rests, [high], None) == 1
    late = held("strings", "C#4", gate=". . . . . . . . x - - - - - - -")
    assert together.clash(rests, [late], None) == 0  # they never meet
    # over as many bars as it takes them all to come round, here six
    two = line("stabs", "two", f"{'C3 ' * 16}| {'G3 ' * 16}", f"{HELD} | {HELD}", key="C minor")
    rows = " | ".join(["C#3 " * 16] * 3), f"{HELD} | {HELD} | {ONCE}"
    three = line("bass", "three", *rows, key="C minor")
    assert together.clash(two, [three], None) == (16 + 1 + 16) / (4 * 16 + 2)


@pytest.mark.req("REQ-ASM-18")
def test_lines_are_heard_in_one_key_with_their_chords() -> None:
    c, a = held("bass", "C2"), held("stabs", "A#3", key="A minor")
    assert together.clash(a, [c], None) == 1  # C sharp, once it has moved to C minor
    assert together.clash(held("stabs", "A#3"), [c], None) == 0
    e = held("strings", "E4")
    assert together.clash(e, [held("stabs", "C3", chord=(0, 3, 7))], None) == 1
    assert together.clash(e, [held("stabs", "C3", chord=(0, 7))], None) == 0
    assert together.clash(e, [held("pad", "C3")], None) == 1  # mph's pad synth adds the third
    assert together.clash(e, [held("pad", "C3", chord=(0, 7))], None) == 0


def counts(part: Part, *others: Part) -> float:
    """What a line counts for in a track where these play with it."""
    work = samples.work(registry_of(*samples.groove()))
    work.sections = forms.written([f"groove 16: {part.role} {' '.join(p.role for p in others)}"])
    work.lines += others
    return together.line(work, part)


@pytest.mark.req("REQ-ASM-18")
def test_a_line_counts_for_less_by_twice_the_time_it_clashes() -> None:
    high = held("strings", "C#4")

    def low(sixteenths: int) -> Part:
        notes = " ".join(["C3"] * sixteenths + ["G3"] * (16 - sixteenths))
        return line("bass", "low", notes, " ".join(["x"] * 16), key="C minor")

    assert [counts(low(n), high) for n in (0, 4, 8, 16)] == [1, 0.5, 0, 0]
    assert counts(low(16)) == 1  # the first line has nothing to clash with
    assert counts(grid("kick", "four"), high) == 1  # nor has a drum


@pytest.mark.req("REQ-ASM-18")
def test_a_clash_counts_by_the_line_it_bothers_most() -> None:
    """A pad under a bass that goes with it, and two stabs that don't."""
    pad, bass = held("pad", "C3", chord=(0, 7)), held("bass", "C2")
    stabs = held("stabs", "G#3", gate="x . . . . . . . x . . . . . . .")
    assert together.clash(pad, [bass], None) == 0
    assert together.clash(pad, [bass, stabs], None) == 1  # not two of its sixteen steps
    assert together.clash(stabs, [bass, pad], None) == 1
    assert counts(pad, bass, stabs) == 0


@pytest.mark.req("REQ-ASM-18")
def test_lines_of_one_role_or_of_one_take_dont_count_against_each_other() -> None:
    low, high = held("bass", "C3"), held("strings", "C#4")
    assert counts(low, high) == 0
    assert counts(low, held("bass", "C#3")) == 1  # they take turns, and never meet
    assert counts(held("bass", "C3", take="one"), held("strings", "C#4", take="one")) == 1


@pytest.mark.req("REQ-ASM-18")
def test_a_line_that_clashes_plays_only_when_no_other_fits() -> None:
    clear, wrong = held("stabs", "G3", "clear"), held("stabs", "C#3", "wrong")
    parts = [*samples.groove(), held("pad", "C3", "c"), sound("stabs", "x", "mph_stab")]
    plays = ["groove 16: kick pad stabs"]
    drawn = [
        played(samples.assembled(registry_of(*parts, clear, wrong), form=plays, seed=s), "stabs")
        for s in SEEDS
    ]
    assert drawn == [{"clear"}] * len(SEEDS)
    assert played(samples.assembled(registry_of(*parts, wrong), form=plays), "stabs") == {"wrong"}


@pytest.mark.req("REQ-ASM-18")
def test_the_line_that_plays_first_is_drawn_first_and_once() -> None:
    """The stabs open the track, so the bass goes by them; and they stay the same
    where both play, though the bass is there by then."""
    parts = [p for p in samples.groove() if p.id != "pattern/bass/rolling"]
    parts += [held("bass", "C2", "on-c"), held("bass", "B1", "on-b")]
    parts += [held("stabs", "C3", "over-c"), held("stabs", "C#3", "over-b")]
    plays = ["intro 8: stabs", "groove 16: kick bass stabs"]
    pairs = set()
    for seed in SEEDS:
        found = samples.assembled(registry_of(*parts), form=plays, seed=seed, key="C minor")
        (stabs,), (bass,) = played(found, "stabs"), played(found, "bass")
        pairs.add((stabs, bass))
    assert pairs == {("over-c", "on-c"), ("over-b", "on-b")}


@pytest.mark.req("REQ-ASM-18")
def test_a_line_that_cant_give_way_counts_before_it_plays() -> None:
    """The brief's own bass, and a role's only pad, come in after the stabs do."""
    over = [held("stabs", "C3", "over-c"), held("stabs", "C#3", "over-b")]
    bass = [held("bass", "C2", "on-c"), held("bass", "B1", "on-b")]
    known = [p for p in samples.groove() if p.id != "pattern/bass/rolling"]
    plays = ["intro 8: stabs", "groove 16: kick bass stabs"]
    asked = {"form": plays, "key": "C minor", "parts": {"bass": "pattern/bass/on-b"}}
    for seed in SEEDS:
        found = samples.assembled(registry_of(*known, *over, *bass), seed=seed, **asked)
        assert played(found, "stabs") == {"over-b"}

    plays = ["intro 8: stabs", "groove 16: kick pad stabs"]
    pads = [held("pad", "C3", "ours", chord=(0, 7)), held("pad", "C#3", "theirs", chord=(0, 7))]
    pads[1] = replace(pads[1], styles=samples.JERSEY)  # nobody would draw it here
    for seed in SEEDS:
        found = samples.assembled(
            registry_of(*samples.groove(), *over, *pads), form=plays, key="C minor", seed=seed
        )
        assert played(found, "stabs") == {"over-c"} and played(found, "pad") == {"ours"}


def halves(name: str, take: str, *, sides: Sequence[str] = "ab", note: str = "C4") -> list[Part]:
    return [held(f"strings_{side}", note, name, take=take or f"{name}{side}") for side in sides]


@pytest.mark.req("REQ-ASM-18")
def test_two_halves_of_one_part_go_together() -> None:
    """One take played both, or both have one name."""
    taken = [
        *(held(f"strings_{side}", "C4", f"{side}-one", take="one") for side in "ab"),
        *(held(f"strings_{side}", "G4", f"{side}-two", take="two") for side in "ab"),
    ]
    named = [*halves("rise", ""), *halves("fall", "", note="G4")]
    plays = ["groove 16: kick strings_a strings_b"]
    for parts in (taken, named):
        seen = set()
        for seed in SEEDS:
            track = samples.assembled(registry_of(*samples.groove(), *parts), form=plays, seed=seed)
            a, b = (next(iter(played(track, f"strings_{side}"))) for side in "ab")
            assert a.removeprefix("a-") == b.removeprefix("b-")
            seen.add(a)
        assert len(seen) == 2  # each pair gets its turn
    odd = [*halves("rise", "", sides="a"), *halves("fall", "", sides="b")]
    found = samples.assembled(registry_of(*samples.groove(), *odd), form=plays)
    assert played(found, "strings_b") == {"fall"}  # its other half isn't there


@pytest.mark.req("REQ-ASM-18")
def test_four_halves_of_one_part_go_together() -> None:
    """A pianist's hands, a chord each: the one that plays first says whose the others are."""
    both = [
        held(f"piano_{side}", note, name, take=f"{name}{side}")
        for name, note in (("rise", "C4"), ("fall", "G4"))
        for side in "abcd"
    ]
    plays = ["in 8: kick piano_c", "groove 8: kick piano_a piano_b piano_c piano_d"]
    seen = set()
    for seed in SEEDS:
        track = samples.assembled(registry_of(*samples.groove(), *both), form=plays, seed=seed)
        names = {n for side in "abcd" for n in played(track, f"piano_{side}")}
        assert len(names) == 1
        seen |= names
    assert seen == {"rise", "fall"}


@pytest.mark.req("REQ-ASM-18")
def test_the_first_half_counts_as_the_two_of_them_do() -> None:
    """The half that clashes comes with the one that doesn't, so neither is drawn while
    another pair goes with the track."""
    clean = halves("clean", "", note="G4")
    first, second = halves("sour", "", sides="a", note="G4"), halves("sour", "", sides="b")
    second = [held("strings_b", "C#4", "sour", take="sourb")]
    parts = [*samples.groove(), held("pad", "C3", "c"), *clean, *first, *second]
    plays = ["groove 16: kick pad strings_a strings_b"]
    for seed in SEEDS:
        track = samples.assembled(registry_of(*parts), form=plays, seed=seed, key="C minor")
        assert played(track, "strings_a") == played(track, "strings_b") == {"clean"}
    work = samples.work(registry_of(*parts), key="C minor")
    work.sections = forms.written(plays)
    work.lines.append(held("pad", "C3", "c"))
    assert together.line(work, first[0]) == together.line(work, second[0]) == 0
    assert together.line(work, clean[0]) == 1
    # with two answers to it, it counts as the better one does
    third = held("strings_b", "G4", "sour-too", take="soura")
    work = samples.work(registry_of(*parts, third), key="C minor")
    work.sections = forms.written(plays)
    work.lines.append(held("pad", "C3", "c"))
    assert together.line(work, first[0]) == 1


@pytest.mark.req("REQ-ASM-18")
def test_lines_that_never_play_together_dont_clash() -> None:
    """A piano with no bass under it, and a bass with no piano over it."""
    work = samples.work(registry_of(*samples.groove()), key="C minor")
    low, high = held("bass", "C2"), held("piano", "C#4")
    work.lines.append(low)
    for plays, worth in (
        (["a 8: kick bass", "b 8: piano"], 1),
        (["a 8: kick bass", "b 8: bass piano"], 0),
    ):
        work.sections = forms.written(plays)
        assert together.line(work, high) == worth


CHORDS = ("piano_a", "strings_a", "strings_b", "cello", "pad", "roots")


def chords(name: str, note: str, *roles: str, **fields: Any) -> list[Part]:
    """One set of chords: a line for each of these roles, all by one name."""
    return [held(role, note, name, **fields) for role in roles or CHORDS]


@pytest.mark.req("REQ-ASM-18")
def test_a_tracks_chords_come_with_the_bass_under_them() -> None:
    sets = [*chords("climb", "C4"), *chords("fall", "G4")]
    everyone = f"groove 16: kick {' '.join(CHORDS)}"
    seen = set()
    for seed in SEEDS:
        track = samples.assembled(registry_of(*samples.groove(), *sets), form=[everyone], seed=seed)
        names = {name for role in CHORDS for name in played(track, role)}
        assert len(names) == 1, seed
        seen |= names
    assert seen == {"climb", "fall"}
    # without a bass under them, a pad and strings are two lines as any others are
    above = f"groove 16: kick {' '.join(CHORDS[:-1])}"
    mixed = [
        samples.assembled(registry_of(*samples.groove(), *sets), form=[above], seed=seed)
        for seed in SEEDS
    ]
    assert any(played(track, "pad") != played(track, "cello") for track in mixed)
    for track in mixed:
        assert played(track, "strings_a") == played(track, "strings_b")


@pytest.mark.req("REQ-ASM-18")
def test_a_chord_that_isnt_all_there_counts_for_less() -> None:
    """Two of five have a part of it: they would play over the others' chords."""
    whole, some = chords("whole", "C4"), chords("some", "G4", "strings_a", "strings_b", "cello")
    work = samples.work(registry_of(*samples.groove(), *whole, *some))
    work.sections = forms.written([f"groove 16: {' '.join(CHORDS)}"])
    assert [together.line(work, p) for p in whole] == [1.0] * 6
    assert [together.line(work, p) for p in some] == [pytest.approx((2 / 5) ** 3)] * 3
    work.sections = forms.written([f"groove 16: {' '.join(CHORDS[:-1])}"])
    assert together.line(work, some[0]) == 1  # nobody's bass is under them


@pytest.mark.req("REQ-ASM-18")
def test_one_pair_of_hands_plays_the_congas() -> None:
    strokes = ("conga_low", "conga_open", "conga_slap")
    hands = [grid(role, name) for name in ("rolling", "sparse") for role in strokes]
    sounds = [sound(role, "skin", "mph_conga") for role in strokes]
    known = registry_of(*samples.groove(), *hands, *sounds)
    plays = [f"groove 16: {' '.join(strokes)}"]
    drawn = [
        {n for role in strokes for n in played(samples.assembled(known, form=plays, seed=s), role)}
        for s in SEEDS
    ]
    assert all(len(names) == 1 for names in drawn)
    assert {name for names in drawn for name in names} == {"rolling", "sparse"}


@pytest.mark.req("REQ-ASM-18")
def test_a_line_gets_the_sound_that_its_take_made_for_notes_as_long() -> None:
    """A bass that holds its notes is set lower than one that plays short, so one take has
    a sound for each."""

    def voice(name: str, gate: str) -> tuple[Part, Part]:
        source = Source("BM-X-01", "supercollider", f"{1:016}", name, 5)
        bass = sound("roots", name, "mph_sub", pitched=True)
        found = (held("roots", "C1", name, gate=gate), bass)
        return replace(found[0], sources=(source,)), replace(found[1], sources=(source,))

    (long, deep), (short, hit) = voice("long", HELD), voice("short", ONCE)
    other = sound("roots", "other", "mph_sub", pitched=True)
    work = samples.work(registry_of(long, deep, short, hit, other))

    def given(line: Part) -> list[str]:
        return [s.name for s in together.as_long(work, line, [deep, hit, other])]

    assert given(long) == given(held("roots", "G1", "new")) == ["long", "other"]
    assert given(short) == given(held("roots", "G1", "new", gate=ONCE)) == ["short", "other"]
    assert given(grid("roots", "drum")) == ["long", "short", "other"]  # it holds no note


@pytest.mark.req("REQ-ASM-18")
def test_an_ear_hears_the_root_of_a_chord_that_several_play() -> None:
    """Strings on a minor third over somebody's ninth, with the cello under them on the
    root: one chord, whoever plays it."""
    third, root = held("strings_a", "D#4", "drift"), held("cello", "C2", "drift")
    ninth, other = held("stabs", "D4"), held("cello", "C2", "another")
    roles = {"strings_a", "cello", "roots", "stabs"}
    assert together.clash(ninth, [third, root], None, roles=roles) == 0
    assert together.clash(third, [ninth, root], None, roles=roles) == 0
    assert together.clash(ninth, [third, other], None, roles=roles) == 1  # not one chord
    assert together.clash(ninth, [third, root], None) == 1  # nor in a track without its bass
    assert together.clash(third, [root], None, roles=roles) == 0


# --- no more of one take than makes the track its own (REQ-ASM-12) ------------------------

DRUMS = ("kick", "clap", "chh", "ohh", "rim", "shaker", "ride", "tom")


@pytest.mark.req("REQ-ASM-12")
def test_one_take_gives_a_track_at_most_half_of_what_it_plays() -> None:
    """Its parts have five stars and the others none, so without a rule it gave most of
    them; and where there is nothing else, it gives what it has."""
    loved = [grid(role, "loved", take="hit") for role in DRUMS]
    others = [grid(role, f"other-{role}", stars=None) for role in DRUMS]
    sounds = [sound(role, "x", "mph_kick") for role in DRUMS]
    plays = [f"groove 16: {' '.join(DRUMS)}"]
    counted = []
    for seed in SEEDS:
        track = samples.assembled(registry_of(*loved, *others, *sounds), form=plays, seed=seed)
        counted.append(sum(played(track, role) == {"loved"} for role in DRUMS))
        assert not any("play together in" in gap.what for gap in track.gaps)
    assert max(counted) == 4
    only = samples.assembled(registry_of(*loved, *others[:2], *sounds), form=plays)
    assert "6 of its 8 parts play together in BM-HIT-00 already" in [g.what for g in only.gaps]


@pytest.mark.req("REQ-ASM-12")
def test_the_versions_of_a_track_count_as_one() -> None:
    """The free remix is remix 1 without its recordings. Counted apart, the two gave a
    Detroit track most of its patterns, and nothing said so."""
    first = [grid(role, "first", take="hit") for role in DRUMS[:4]]
    again = [
        replace(p, sources=(replace(p.sources[0], version_of="BM-HIT-00"),))
        for p in (grid(role, "again", take="remix") for role in DRUMS[4:])
    ]
    others = [grid(role, f"other-{role}", stars=None) for role in DRUMS]
    sounds = [sound(role, "x", "mph_kick") for role in DRUMS]
    plays = [f"groove 16: {' '.join(DRUMS)}"]
    for seed in SEEDS:
        track = samples.assembled(
            registry_of(*first, *again, *others, *sounds), form=plays, seed=seed
        )
        theirs = [role for role in DRUMS if played(track, role) <= {"first", "again"}]
        assert len(theirs) <= 4
        assert not any("play together in" in gap.what for gap in track.gaps)
    only = samples.assembled(registry_of(*first, *again, *sounds), form=plays)
    assert closest(only.brief, only.voices) == ("BM-HIT-00", DRUMS)
    assert "8 of its 8 parts play together in BM-HIT-00 already" in [g.what for g in only.gaps]


@pytest.mark.req("REQ-ASM-12")
def test_those_who_come_together_count_together() -> None:
    """A chord of five from one take would be most of a track of eight, so the whole of
    it gives way before the first of them is drawn."""
    loved, others = chords("loved", "C4", take="hit"), chords("other", "G4", stars=3)
    plays = [f"groove 16: kick clap {' '.join(CHORDS)}"]
    for seed in SEEDS:
        known = registry_of(*samples.groove(), *loved, *others)
        track = samples.assembled(known, form=plays, seed=seed)
        assert {name for role in CHORDS for name in played(track, role)} == {"other"}
