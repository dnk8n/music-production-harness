"""A track keeps its parts, though others have come since (spec/components/briefs.md,
REQ-ASM-16)."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mph.bench import projects
from mph.brief import brief, explain, project
from mph.brief.assembly import Assembly, Drawn
from mph.parts import registry
from mph.parts.registry import Part, Registry, Source
from tests.brief import samples
from tests.brief.samples import EIGHTHS, FOUR, JERSEY, SIXTEENTHS, grid, registry_of

SON = "x . . x . . x . . . x . x . . ."
FORM = ["intro 8: kick chh", "groove 16"]


def rated_down(parts: list[Part]) -> list[Part]:
    """The same parts at one star each: any other is a better choice now."""
    return [replace(p, sources=tuple(replace(s, stars=1) for s in p.sources)) for p in parts]


def newer() -> list[Part]:
    """What a pull may bring: loved parts for every slot, faster and mostly in triplets."""
    rows = {"kick": FOUR, "clap": FOUR, "chh": SIXTEENTHS, "ohh": FOUR}
    more = [grid(role, f"new-{n}", row, bpm=140.0) for role, row in rows.items() for n in range(4)]
    more += [grid("shaker", f"t{n}", samples.TRIPLETS, bpm=140.0) for n in range(40)]
    more += [samples.sound(role, "new", "mph_rim") for role in rows]
    more += [samples.sound("bass", "new", "mph_acid", pitched=True)]
    more += [samples.line("bass", "new", " ".join(["C2"] * 16), EIGHTHS), grid("clave", "son", SON)]
    more += [grid("chh", "played", EIGHTHS, **samples.PLAYED)]
    return [*more, samples.part("mix", "house", "new", {}, tags=(registry.PRODUCTION,))]


def voices(found: Assembly) -> dict[str, Any]:
    return dict(found.track["voices"])


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-02")
def test_new_parts_and_stars_leave_a_track_as_it_is() -> None:
    first = samples.assembled(registry_of(*samples.groove()), form=FORM)
    later = registry_of(*rated_down(samples.groove()), *newer())
    kept = samples.again(later, first.drawn, form=FORM)
    assert (kept.track, kept.drawn) == (first.track, first.drawn)
    fresh = samples.assembled(later, form=FORM)
    assert fresh.bpm > 130 and first.bpm == 120
    assert voices(fresh).keys() == voices(first).keys()
    assert all(table != voices(first)[name] for name, table in voices(fresh).items())


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-04")
def test_the_explanation_says_which_parts_are_kept() -> None:
    first = samples.assembled(registry_of(*samples.groove()), form=FORM)
    assert explain.kept(first) == 0
    same = samples.again(registry_of(*samples.groove()), first.drawn, form=FORM)
    assert explain.kept(same) == 0  # the seed would draw them all again
    parts = registry_of(*rated_down(samples.groove()), *newer())
    later = samples.again(parts, first.drawn, form=FORM)
    assert explain.kept(later) == 11
    said = "\n".join(explain.lines(later))
    assert "pattern/kick/four  (0.20, kept, 1 stars, BM-KICKFOUR-00 kick-four)" in said
    assert "a kept one is what it had: the seed would draw another now, as --fresh does" in said


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-11")
def test_a_track_keeps_the_strip_it_borrowed() -> None:
    def lender(name: str, pan: float, stars: int) -> Part:
        body = {"voices": {"bass": {"mix": {"pan": pan}}}}
        return samples.part("mix", "house", name, body, stars=stars, tags=(registry.PRODUCTION,))

    asked: dict[str, Any] = {"form": FORM, "parts": {"mix": "mix/house/plain"}}
    parts = [*samples.groove(), lender("first", 0.1, 1)]
    first = samples.assembled(registry_of(*parts), **asked)
    assert voices(first)["bass"]["mix"] == {"pan": 0.1}
    later = registry_of(*parts, lender("second", 0.2, 5))
    kept = samples.again(later, first.drawn, **asked)
    assert (kept.track, explain.kept(kept)) == (first.track, 1)
    assert voices(samples.assembled(later, **asked))["bass"]["mix"] == {"pan": 0.2}


@pytest.mark.req("REQ-ASM-16")
def test_a_change_to_the_brief_changes_only_what_it_is_about() -> None:
    first = samples.assembled(registry_of(*samples.groove()), form=FORM)
    tagged = grid("clap", "dry", EIGHTHS, tags=("dry",))
    later = registry_of(*rated_down(samples.groove()), *newer(), tagged)
    found = samples.again(later, first.drawn, form=FORM, tags={"clap": ["dry"]})
    changed = [name for name, table in voices(found).items() if table != voices(first)[name]]
    assert changed == ["clap"] and found.bpm == first.bpm
    pinned = samples.again(later, first.drawn, form=FORM, parts={"kick": "pattern/kick/new-2"})
    assert voices(pinned)["kick"]["grid"] == FOUR
    undone = samples.again(later, pinned.drawn, form=FORM)
    assert undone.track == first.track  # with the pin gone, what the seed drew is back
    held = samples.again(later, first.drawn, form=FORM, bpm=[124, 130])
    assert held.bpm == 124 and voices(held)["kick"] == voices(first)["kick"]


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-05")
def test_a_stand_in_gives_way_once_a_part_fits() -> None:
    parts = [p for p in samples.groove() if p.id != "pattern/kick/four"]
    other = grid("kick", "jersey", FOUR, styles=JERSEY)
    first = samples.assembled(registry_of(*parts, other), form=FORM)
    assert first.voices[0].pattern.stand_in
    same = samples.again(
        registry_of(*parts, other, *(grid("kick", f"j{n}", styles=JERSEY) for n in range(9))),
        first.drawn,
        form=FORM,
    )
    assert same.voices[0].pattern.part is other  # one that fits no better takes nothing over
    fits = grid("kick", "four", FOUR, stars=3)
    found = samples.again(registry_of(*parts, other, fits), first.drawn, form=FORM)
    assert found.voices[0].pattern.part is fits and found.gaps == ()


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-10")
def test_a_borrowed_feel_is_kept_whatever_it_was_played_in() -> None:
    """A feel stands in for nothing, so one from another style stays too."""
    lent = grid("shaker", "loose", EIGHTHS, styles=JERSEY, **samples.PLAYED)
    first = samples.assembled(registry_of(*samples.groove(), lent), form=FORM)
    hat = next(v for v in first.voices if v.name == "chh")
    assert hat.feel is not None and hat.feel.part is lent
    own = grid("chh", "played", SIXTEENTHS, drop=0.4)
    found = samples.again(registry_of(*samples.groove(), lent, own), first.drawn, form=FORM)
    kept = next(v for v in found.voices if v.name == "chh")
    assert kept.feel is not None and kept.feel.part is lent


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-12")
def test_a_line_that_played_as_it_was_written_still_does_once_another_track_has_it() -> None:
    parts = [p for p in samples.groove() if p.id != "pattern/bass/rolling"]
    rolling = next(p for p in samples.groove() if p.id == "pattern/bass/rolling")
    new = samples.made(rolling)
    first = samples.assembled(registry_of(*parts, new, grid("clave", "son", SON)), form=FORM)
    assert first.drawn.parts["rhythm bass pattern/bass/rolling"] == ""
    heard = registry_of(*parts, rolling, grid("clave", "son", SON))  # another project's take
    found = samples.again(heard, first.drawn, form=FORM)
    assert voices(found)["bass"] == voices(first)["bass"]
    assert voices(samples.assembled(heard, form=FORM))["bass"] != voices(first)["bass"]


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-09")
def test_a_hat_a_track_already_had_stays_as_loud_as_it_was() -> None:
    known = registry_of(*samples.groove())
    first = samples.assembled(known, form=FORM)
    assert voices(first)["chh"]["sound"]["role"] == "hat"
    # a record from before mph levelled synth hats says nothing of how loud they were
    before = {k: v for k, v in first.drawn.parts.items() if not k.startswith("level ")}
    had = Drawn(before, first.drawn.bpm, first.drawn.triplets, frozenset({"sound/chh/909"}))
    kept = samples.again(known, had, form=FORM)
    assert "role" not in voices(kept)["chh"]["sound"]
    assert voices(kept)["ohh"]["sound"]["role"] == "hat_open"  # this one is new to it
    assert samples.again(known, kept.drawn, form=FORM).track == kept.track


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-09")
def test_a_track_goes_on_swinging_as_it_did() -> None:
    hat = grid("chh", "swung", SIXTEENTHS, swing=0.56)
    parts = [p for p in samples.groove() if p.id != "pattern/chh/eighths"]
    asked: dict[str, Any] = {"form": ["groove 16: kick chh"]}
    first = samples.assembled(registry_of(*parts, hat), **asked)
    later = registry_of(*parts, hat, *(replace(hat, id=f"{hat.id}-{n}", swing=0.64) for n in "ab"))
    assert samples.again(later, first.drawn, **asked).track == first.track
    assert samples.assembled(later, **asked).swing > first.swing


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-12")
def test_a_loved_take_of_its_own_changes_nothing_about_a_track() -> None:
    """Its parts gain the take (REQ-PRT-05): it isn't what they are from, nor another
    track that this one sounds like."""
    written = [samples.made(p) if p.role in {"bass", "clap"} else p for p in samples.groove()]
    more = [grid(role, "own", SON) for role in ("rim", "clave", "conga")]
    form = ["groove 16: kick clap chh ohh bass rim clave conga"]
    first = samples.assembled(registry_of(*written, *more), form=form)
    take = Source("BM-DEMOG-05", "supercollider", "ab" * 8, "", 5)
    loved = [replace(p, sources=(*p.sources, take)) for p in (*written, *more)]
    found = samples.again(registry_of(*loved), first.drawn, form=form)
    assert (found.track, found.gaps) == (first.track, first.gaps)
    other = samples.assembled(registry_of(*loved), form=form, code="DEMOH")  # another project,
    said = "7 of its 8 parts play together in BM-DEMOG-05 already"  # all but its bass line,
    assert said in {g.what for g in other.gaps}  # which plays in a drum's rhythm there


# --- in its record -----------------------------------------------------------------------


def written(tmp_path: Path, found: Registry, **fields: Any) -> tuple[Path, brief.Brief]:
    folder = tmp_path / "night-drive"
    folder.mkdir()
    (folder / projects.BRIEF_FILE).write_text("level = 1\nstyles = { detroit-techno = 1 }\n")
    project.write(folder, samples.assembled(found, **fields))
    return folder, samples.brief_of(**fields)


@pytest.mark.req("REQ-ASM-16")
def test_the_record_holds_what_the_seed_drew(tmp_path: Path) -> None:
    made = [p if p.role != "bass" else samples.made(p) for p in samples.groove()]
    folder, asked = written(tmp_path, registry_of(*made), form=FORM)
    had = project.had(folder, asked)
    assert had == samples.assembled(registry_of(*made), form=FORM).drawn
    assert (had.bpm, had.swing, had.triplets) == (120, 0.5, False)
    assert had.parts["pattern kick"] == "pattern/kick/four" and had.parts["mix production"]
    assert had.parts["rhythm bass pattern/bass/rolling"] == ""
    text = (folder / projects.ASSEMBLED_FILE).read_text("utf-8")
    hats = '"level chh" = "hat"\n"level ohh" = "hat_open"\n'
    said = f'[drawn.parts]\n"feel chh" = ""\n{hats}"mix production" = "mix/house/plain"\n'
    assert said in text


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.parametrize(
    "fields", [{"seed": 2}, {"styles": {"house": 1.0}}, {"sounds": "synth"}], ids=str
)
def test_another_seed_blend_or_kind_of_sound_draws_every_part_again(
    tmp_path: Path, fields: dict[str, Any]
) -> None:
    folder, _ = written(tmp_path, registry_of(*samples.groove()), form=FORM, sounds="free")
    asked = samples.brief_of(form=FORM, sounds="free", key="A minor", swing=0.55)
    assert project.had(folder, asked).parts  # what the draws are made from is the same
    asked = samples.brief_of(**{"form": FORM, "sounds": "free", **fields})
    assert project.had(folder, asked) == Drawn()


@pytest.mark.req("REQ-ASM-16")
@pytest.mark.req("REQ-ASM-09")
def test_a_record_from_before_a_track_swung_as_its_styles_keeps_its_swing(tmp_path: Path) -> None:
    """Acid clave's: its swing was worked out from the patterns it plays."""
    folder, asked = written(tmp_path, registry_of(*samples.groove()), form=FORM, swing=0.56)
    path = folder / projects.ASSEMBLED_FILE
    text = path.read_text("utf-8")
    assert "swing = 0.56" in text and "swing = 0.5\n" in text  # the track's, and its styles'
    assert project.had(folder, asked).swing == 0.5
    path.write_text(text.replace("swing = 0.5\n", ""), "utf-8")
    assert project.had(folder, asked).swing == 0.56


@pytest.mark.req("REQ-ASM-16")
def test_a_record_from_before_mph_kept_what_was_drawn_keeps_nothing(tmp_path: Path) -> None:
    folder, asked = written(tmp_path, registry_of(*samples.groove()))
    path = folder / projects.ASSEMBLED_FILE
    text = path.read_text("utf-8")
    start, end = text.index("# What the seed drew"), text.index("[files]")
    path.write_text(text[:start] + text[end:], "utf-8")
    assert project.had(folder, asked) == Drawn()
