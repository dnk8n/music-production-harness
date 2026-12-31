"""A track of its own: its bass line's rhythm, and the take it is closest to
(spec/components/briefs.md, REQ-ASM-12)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import pytest

from mph.bench.score import bars_of
from mph.brief import explain, figures, lines
from mph.brief.assembly import Assembly, Voice, closest
from mph.parts import registry
from mph.parts.registry import Part, Source
from tests.brief import samples
from tests.brief.samples import (
    BACKBEAT,
    EIGHTHS,
    FOUR,
    JERSEY,
    OFFBEATS,
    SIXTEENTHS,
    grid,
    registry_of,
)

SON = "x . . x . . x . . . x . x . . ."  # a clave
BROKEN = "X . . x . . x . . . X . . x . ."  # an electro kick
BLEND = {"detroit-techno": 0.6, "jersey-garage": 0.4}
FIVE = {  # a note to each of the clave's, the second and the last accented
    "notes": "A1 - C2 - E2 - G2 - D2 - - - - - - -",
    "gate": "x - x . x . x . x - - - . . . .",
    "accent": ". . X . . . . . X . . . . . . .",
}
TWO_OFF = ". . x . . x . . x . . . x . x ."  # the clave an eighth later
LINE = samples.line("bass", "five", FIVE["notes"], FIVE["gate"])


def bar(body: Mapping[str, Any], row: str, number: int) -> str:
    return " ".join(bars_of(body[row])[number - 1])


def cells(row: str) -> list[str]:
    return [symbol for symbols in bars_of(row) for symbol in symbols]


def son(**fields: Any) -> Part:
    return grid("clave", "son", SON, **fields)


def played(body: dict[str, Any], *others: Part, seed: int = 1) -> dict[str, Any]:
    """A line's body in the rhythm drawn for it among these patterns."""
    found = lines.rhythm(samples.work(registry_of(*others), seed=seed), LINE, others)
    assert found is not None
    return lines.played(body, found)


def bass_of(found: Assembly, name: str = "bass") -> Voice:
    return next(v for v in found.voices if v.name == name)


# --- the figures of drums ----------------------------------------------------------------


@pytest.mark.req("REQ-ASM-12")
def test_a_figure_is_the_steps_a_drum_is_sure_to_play_in_each_bar() -> None:
    body = {"grid": f"{SON} | X . g ? . . o . . d . . f . . ."}
    assert [sorted(steps) for steps in figures.of(body)] == [[0, 3, 6, 10, 12], [0, 6, 9, 12]]
    assert figures.of({"grid": samples.TRIPLETS}) == figures.of({"pulse": 3}) == ()


@pytest.mark.req("REQ-ASM-12")
def test_a_line_plays_in_the_figure_of_a_drum_that_has_one() -> None:
    kept = [son(), grid("rim", "two-bars", f"{SON} | {FOUR}")]
    left = [
        grid("kick", "broken", BROKEN),  # what the line answers
        grid("shaker", "broken", BROKEN),  # no drum of the clave's family
        grid("conga", "busy", SIXTEENTHS),
        grid("tom", "sparse", f"{SON} | {BACKBEAT}"),  # two notes in its second bar
        grid("bell", "triplets", samples.TRIPLETS),
    ]
    assert figures.known(registry_of(*left, *kept)) == kept


@pytest.mark.req("REQ-ASM-12")
def test_a_figure_answers_the_kick_where_it_leaves_it_alone() -> None:
    kick = figures.of({"grid": FOUR})
    assert figures.answers(figures.of({"grid": FOUR}), [kick]) == 0.0
    assert figures.answers(figures.of({"grid": OFFBEATS}), [kick]) == 1.0
    just_after = figures.of({"grid": ". x . . . x . . . x . . . x . ."})
    assert figures.answers(just_after, [kick]) == 0.5
    # over as many bars as it takes both to come round, with the last leading to the first
    late = figures.of({"grid": f"{'. ' * 15}. | {'. ' * 15}X"})
    assert figures.answers(figures.of({"grid": FOUR}), [late]) == (0.5 + 7) / 8
    assert figures.answers(figures.of({"grid": FOUR}), []) == 1.0


# --- the rhythm --------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-12")
def test_the_figure_turns_to_answer_the_kick_and_again_every_fourth_bar() -> None:
    kick = grid("kick", "broken", BROKEN)
    for seed in range(1, 6):
        work = samples.work(registry_of(kick, son()), seed=seed)
        found = lines.rhythm(work, LINE, [kick, son()])
        assert found is not None and (found.eighths, found.last) == (1, 6)
        assert found.said == (
            "its notes in the rhythm of pattern/clave/son, an eighth later "
            "(6 eighths later every fourth bar)"
        )
        each = [[hit - 16 * n for hit in found.hits(4) if hit // 16 == n] for n in range(4)]
        assert each == [[2, 5, 8, 12, 14]] * 3 + [[2, 6, 8, 12, 15]]


@pytest.mark.req("REQ-ASM-12")
def test_a_line_leaves_a_drum_of_the_track_its_own_figure() -> None:
    """Without the clave the line may play the figure as it is; with a drum on the turn
    that answers the kick best, it takes the next best."""
    kick, cowbell = grid("kick", "broken", BROKEN), grid("cowbell", "a", TWO_OFF)
    work = samples.work(registry_of(kick, son()))
    found = lines.rhythm(work, LINE, [kick, cowbell])
    assert found is not None and (found.eighths, found.last) == (6, 4)
    free = {
        found.eighths
        for seed in range(1, 31)
        if (found := lines.rhythm(samples.work(registry_of(son()), seed=seed), LINE, []))
    }
    assert free == set(range(8))  # with no kick to answer every turn is as good
    taken = {
        found.eighths
        for seed in range(1, 31)
        if (found := lines.rhythm(samples.work(registry_of(son()), seed=seed), LINE, [son()]))
    }
    assert taken == set(range(1, 8))


@pytest.mark.req("REQ-ASM-12")
def test_a_figure_scores_by_how_well_it_answers_the_kick() -> None:
    """Two fit the styles alike, and one can keep off every kick: it is the likelier."""
    kick = grid("kick", "four", FOUR)
    on = grid("rim", "on", ". x . . . x . . . x . . . x . .")
    work = samples.work(registry_of(kick, on, son()))
    found = lines.rhythm(work, LINE, [kick])
    assert found is not None
    scores = {found.figure.part.id: found.figure.score}
    scores |= {other.part.id: other.score for other in found.figure.others}
    assert scores == {"pattern/rim/on": 1.0, "pattern/clave/son": 0.6}


# --- the notes in it ---------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-12")
def test_a_line_keeps_its_notes_in_order_each_with_its_accent() -> None:
    body = played({**FIVE, "gain_db": -2}, grid("kick", "broken", BROKEN), son())
    assert bar(body, "gate", 1) == "- . x - . x - . x - - . x . x -"  # each rings until a
    assert bar(body, "notes", 1) == "- - A1 - - C2 - - E2 - - - G2 - D2 -"  # step before the
    assert bar(body, "accent", 1) == ". . . . . X . . . . . . . . X ."  # next, and the last
    assert bar(body, "gate", 4) == "- . x - - . x . x - - . x - . x"  # into the first bar
    assert bar(body, "notes", 4) == "- - A1 - - - C2 - E2 - - - G2 - - D2"
    assert [len(bars_of(body[row])) for row in ("notes", "gate", "accent")] == [4, 4, 4]
    assert body["gain_db"] == -2 and "slide" not in body


@pytest.mark.req("REQ-ASM-12")
def test_each_bar_of_a_line_keeps_its_own_notes() -> None:
    """The remix's bass moves from C to F in its second bar, and so does its new line."""
    two = {"notes": f"{'C2 ' * 15}C2 | {'F1 ' * 15}F1", "gate": f"{SIXTEENTHS} | {SIXTEENTHS}"}
    body = played(two, grid("kick", "broken", BROKEN), son())
    for number, pitch in ((1, "C2"), (2, "F1"), (3, "C2"), (4, "F1")):
        assert set(bar(body, "notes", number).split()) == {pitch, "-"}
    figure = grid("rim", "eight-bars", " | ".join([SON] * 7 + [FOUR]))
    assert len(bars_of(played(two, figure)["gate"])) == 8  # as long as both take to come round


@pytest.mark.req("REQ-ASM-12")
def test_a_note_that_slides_leads_into_the_next_from_the_step_before_it() -> None:
    acid = {
        "notes": "C2 D#2 C2 G2 - - - - - - - - - - - -",
        "gate": "x x x x . . . . . . . . . . . .",
        "accent": ". . . X . . . . . . . . . . . .",
        "slide": ". S . . . . . . . . . . . . . .",
    }
    body = played(acid, grid("kick", "broken", BROKEN), son())
    # C2, then D#2 sliding into the next C2, then G2 and round again
    assert bar(body, "notes", 1) == "- - C2 - D#2 C2 - - G2 - - - C2 D#2 C2 -"
    assert bar(body, "slide", 1) == ". . . . S . . . . . . . . S . ."
    assert bar(body, "gate", 1) == "- . x . x x - . x - - . x x x -"
    assert bar(body, "accent", 1) == ". . . . . . . . X . . . . . . ."
    slide, gate = cells(body["slide"]), cells(body["gate"])
    into = [gate[(n + 1) % len(gate)] for n, symbol in enumerate(slide) if symbol == "S"]
    assert into and set(into) == {"x"}  # every slide has a note to slide into


@pytest.mark.req("REQ-ASM-12")
def test_notes_that_touch_slide_only_in_a_line_that_slides() -> None:
    pair = grid("rim", "pair", ". . . . . . . x x . . . . x . .")
    four = {"notes": "C2 D2 E2 G2", "gate": "x x x x", "slide": ". . . ."}
    four = {row: f"{cells} {'. ' * 11}." for row, cells in four.items()}
    four["notes"] = four["notes"].replace(".", "-")
    work = samples.work(registry_of(pair))
    found = lines.rhythm(work, LINE, [], pin=pair)
    assert found is not None
    assert "S" not in lines.played(four, found)["slide"]
    slid = lines.played({**four, "slide": f"S {'. ' * 14}."}, found)
    gate, slide = cells(slid["gate"]), cells(slid["slide"])
    touching = [n for n in range(len(gate) - 1) if gate[n] == gate[n + 1] == "x"]
    assert touching and all(slide[n] == "S" for n in touching)


@pytest.mark.req("REQ-ASM-12")
def test_an_accent_slides_only_into_another() -> None:
    """The note it slid into would drop in level."""
    run = grid("rim", "run", "x x x x x x . . . . . . . . . .")
    found = lines.rhythm(samples.work(registry_of(run)), LINE, [], pin=run)
    assert found is not None
    rest = f"{' .' * 12}"
    four = {"notes": f"C2 D2 E2 G2{' -' * 12}", "gate": f"x x x x{rest}", "slide": f"S . . .{rest}"}
    body = lines.played({**four, "accent": f"X X . .{rest}"}, found)
    gate, slide, accent = (cells(body[row]) for row in ("gate", "slide", "accent"))
    pairs = [(accent[n : n + 2], slide[n]) for n in range(63) if gate[n] == gate[n + 1] == "x"]
    assert {" ".join(two) for two, slid in pairs if slid == "S"} == {"X X", ". .", ". X"}
    assert {" ".join(two) for two, slid in pairs if slid != "S"} == {"X ."}


# --- in a track --------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-12")
def test_an_assembled_tracks_bass_plays_in_a_drums_rhythm() -> None:
    found = samples.assembled(registry_of(*samples.groove(), son()), form=["intro 5", "drop 16"])
    names = [v.name for v in found.voices if v.role == "bass"]
    assert names == ["bass", "bass_drop"]  # bar 6 is the second of a phrase, so it turns
    bass, drop = bass_of(found), bass_of(found, "bass_drop")
    assert bar(drop.table, "gate", 2) == bar(bass.table, "gate", 1)  # to start with the drop
    assert bass.rhythm is not None and bass.rhythm.part.id == "pattern/clave/son"
    assert bass.fitted[0].startswith("its notes in the rhythm of pattern/clave/son")
    clave = next(used for used in found.used() if used.part.role == "clave")
    assert clave.plays == ("bass's rhythm", "bass_drop's rhythm")
    said = "the bass of BM-BASSROLLING-00 in the rhythm of the clave of BM-CLAVESON-00"
    assert said in found.track["hear"]
    assert "    rhythm   pattern/clave/son  (" in "\n".join(explain.lines(found))


@pytest.mark.req("REQ-ASM-12")
@pytest.mark.parametrize("take", ["", "BM-DEMOG-05"], ids=["never played", "in its own take"])
def test_a_line_no_other_project_has_played_plays_as_it_was_written(take: str) -> None:
    parts = [p for p in samples.groove() if p.id != "pattern/bass/rolling"]
    theirs = next(p for p in samples.groove() if p.id == "pattern/bass/rolling")
    sources = [Source(take, "supercollider", "ab" * 8, "bass", 5)] if take else []
    ours = samples.made(theirs, *sources)
    found = samples.assembled(registry_of(*parts, ours, son()), form=["groove 16"])
    bass = bass_of(found)
    assert bass.rhythm is None and bass.table["gate"] == ours.body["gate"]
    assert found.track["hear"].endswith("New here: the bass.")
    pinned = {"bass": "pattern/clave/son"}  # a drum's rhythm, asked for
    found = samples.assembled(registry_of(*parts, ours, son()), form=["groove 16"], parts=pinned)
    assert bass_of(found).rhythm is not None


@pytest.mark.req("REQ-ASM-12")
def test_a_line_has_one_rhythm_wherever_the_track_plays_it() -> None:
    """It answers every kick it plays with, in whichever section."""
    kicks = [grid("kick", "broken", BROKEN), grid("kick", "a", FOUR, tags=("plain",))]
    parts = [p for p in samples.groove() if p.id != "pattern/kick/four"]
    for seed in range(1, 6):
        found = samples.assembled(
            registry_of(*parts, *kicks, son(), grid("rim", "x", OFFBEATS)),
            form=["intro 8: kick bass", "groove 8", "drop 8", "air 8: bass"],
            tags={"intro": {"kick": ["plain"]}},
            seed=seed,
        )
        assert [v.name for v in found.voices if v.role == "bass"] == ["bass"]


@pytest.mark.req("REQ-ASM-12")
@pytest.mark.req("REQ-BRF-02")
def test_a_pinned_line_plays_as_written_and_a_pinned_drum_gives_it_its_rhythm() -> None:
    parts = [*samples.groove(), son(), grid("rim", "offs", OFFBEATS, styles=JERSEY)]
    form = ["groove 16", "drop 16"]
    written = samples.assembled(
        registry_of(*parts), form=form, parts={"bass": "pattern/bass/rolling"}
    )
    bass = bass_of(written)
    assert bass.rhythm is None and bass.table["gate"] == bass.pattern.part.body["gate"]
    offs = {"bass": "pattern/rim/offs"}
    for pins, own in ((offs, ["bass"]), ({"drop": offs}, ["bass_drop"])):
        found = samples.assembled(registry_of(*parts), form=form, parts=pins)
        assert found.gaps == ()
        lines_ = [v for v in found.voices if v.role == "bass" and v.rhythm]
        assert [v.name for v in lines_ if v.rhythm and v.rhythm.pinned] == own
        assert all(v.pattern.part.id == "pattern/bass/rolling" for v in lines_)
        pinned = bass_of(found, own[0])
        assert pinned.rhythm is not None and pinned.rhythm.part.id == "pattern/rim/offs"


@pytest.mark.req("REQ-ASM-05")
@pytest.mark.req("REQ-ASM-12")
def test_with_no_figure_that_fits_one_stands_in_or_the_line_stays_as_it_was() -> None:
    alone = samples.assembled(registry_of(*samples.groove()), form=["groove 16"])
    assert bass_of(alone).rhythm is None and alone.gaps == ()
    assert bass_of(alone).table["notes"] == bass_of(alone).pattern.part.body["notes"]
    found = samples.assembled(registry_of(*samples.groove(), son(styles=JERSEY)), form=["g 16"])
    assert [(g.what, g.fill) for g in found.gaps] == [
        ("no drum's figure fits detroit-techno 100%", "the bass plays pattern/clave/son's")
    ]


# --- the take it is closest to -----------------------------------------------------------


def shared_groove(*roles: str) -> list[Part]:
    """A groove whose patterns for these roles come from one take, and a clave."""
    rows = {"kick": FOUR, "clap": BACKBEAT, "chh": EIGHTHS, "ohh": OFFBEATS}
    parts = [p for p in samples.groove() if p.kind != "pattern" or p.role not in roles]
    return [*parts, son(), *(grid(r, "hit", rows[r], take="hit") for r in roles if r in rows)]


@pytest.mark.req("REQ-ASM-12")
@pytest.mark.req("REQ-ASM-04")
def test_a_track_that_is_mostly_one_takes_says_so() -> None:
    form = ["groove 16"]
    four = samples.assembled(registry_of(*shared_groove("kick", "clap", "chh", "ohh")), form=form)
    assert closest(four.brief, four.voices) == ("BM-HIT-00", ("kick", "clap", "chh", "ohh"))
    said = {g.what: g.fill for g in four.gaps}
    assert "another seed" in said.pop("4 of its 5 parts play together in BM-HIT-00 already")
    assert said == {}
    text = "\n".join(explain.lines(four))
    assert "closest  BM-HIT-00, which plays 4 of its 5 parts: kick, clap, chh, ohh" in text
    # a kick, a clap and hats are anybody's, and so are four parts of nine
    three = samples.assembled(registry_of(*shared_groove("kick", "clap", "chh")), form=form)
    assert len(closest(three.brief, three.voices)[1]) == 3 and three.gaps == ()
    more = [grid(role, "own", SON) for role in ("rim", "tom", "conga", "bell")]
    big = samples.assembled(
        registry_of(*shared_groove("kick", "clap", "chh", "ohh"), *more),
        form=["groove 16: kick clap chh ohh bass rim tom conga bell"],
    )
    assert len(closest(big.brief, big.voices)[1]) == 4
    assert not [g.what for g in big.gaps if "play together" in g.what]


@pytest.mark.req("REQ-ASM-12")
def test_deans_parts_give_each_seed_a_bass_line_of_its_own() -> None:
    """The remix's line fits this blend, and no track plays it as it was."""
    known, heard = registry.discover().parts, set()
    lines = {i for i in known if i.startswith("pattern/bass/")} - {"pattern/bass/bm-ltdj-05"}
    found = registry.Registry({i: part for i, part in known.items() if i not in lines})
    for seed in range(1, 11):
        made = samples.assembled(found, styles=BLEND, seed=seed, form=["groove 32"])
        bass, kick = bass_of(made), bass_of(made, "kick")
        written = bass.pattern.part.body
        assert bass.rhythm is not None and bass.table["gate"] != written["gate"]
        assert set(bass.table["notes"].split()) <= {*written["notes"].split(), "-"}
        line, kicks = figures.of({"grid": bass.table["gate"]}), figures.of(kick.table)
        assert figures.answers(line, [kicks]) > 0.5
        heard.add(line)
    assert len(heard) > 3
    acid = samples.assembled(found, styles={"acid-house": 1}, form=["groove 16: kick acid"])
    assert bass_of(acid, "acid").rhythm is not None
