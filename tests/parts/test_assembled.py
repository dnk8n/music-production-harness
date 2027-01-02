"""A brief's track gives its parts back (spec/components/briefs.md: REQ-PRT-05), and
what a track's own strips say of its form (REQ-PRT-03)."""

from __future__ import annotations

import shutil
import sqlite3
import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mph.bench import projects
from mph.brief import assemble, brief, follow, harmony, project
from mph.brief.assembly import Assembly
from mph.parts import assembled, backfill, registry, scores, write
from mph.parts.registry import PRODUCTION, Part, Registry, Source
from tests.brief import samples
from tests.brief.samples import AUDIO, FOUR, OFFBEATS, TARGETS, grid, registry_of
from tests.parts.takes import ids, render

Rated = tuple[Path, sqlite3.Connection]
TRACK, BLOCK = "BM-DEMOG-05", "BM-DEMOG-01"
SON = "x . . x . . x . . . x . x . . ."
STRIP = {"level": -2, "send": {"hall": -12}}
MIX = {
    "voices": {"bass": {"mix": {"lowpass": 900, **STRIP}}, "kick": {"mix": {"highpass": 30}}},
    "sends": {"hall": {"kind": "reverb", "decay_s": 3}},
    "sidechain": {"trigger": "kick", "targets": ["bass"], "depth_db": 6.0},
}


# --- a track of Dean's -------------------------------------------------------------------


@pytest.fixture
def loved(tmp_path: Path, rated: Rated) -> tuple[Path, list[backfill.Take]]:
    """Mph's own parts in a folder of their own, and Acid clave's take at five stars."""
    renders, conn = rated
    folder = tmp_path / "parts"
    shutil.copytree(registry.ROOT, folder)
    render(renders, conn, "BM-ACL-05", "supercollider", 5)
    return folder, backfill.passed_takes(renders, conn, ["acid-clave"])


@pytest.mark.req("REQ-PRT-05")
def test_a_loved_track_gives_each_of_its_parts_the_take_and_copies_none(
    loved: tuple[Path, list[backfill.Take]],
) -> None:
    folder, takes = loved
    before = registry.discover(root=folder).parts
    done = backfill.backfill(takes, folder)
    after = registry.discover(root=folder)
    assert after.problems == ()  # in the first trial 22 of them no longer loaded
    own = {i for i in after.parts if i.endswith("/bm-acl-05")}  # its form, mix and 303's line
    assert set(ids(done, "wrote")) <= own | before.keys()
    listed = {p["id"]: p["plays"] for p in project.record(projects.EXAMPLES / "acid-clave")["part"]}
    only_lent = {i for i, plays in listed.items() if all("'s " in name for name in plays)}
    assert only_lent and set(ids(done, "added the take to")) <= set(listed) - only_lent | own
    for part_id in ids(done, "added the take to"):
        part = after.parts[part_id]
        assert part.sources[-1].stars == part.stars == 5
        assert (
            part.sources[:-1] == before[part_id].sources or part.sources == before[part_id].sources
        )
        assert (part.made, part.body) == (before[part_id].made, before[part_id].body)
        assert part.styles.keys() >= {"electro", "afro-house", "acid-house"}
        scores.score_of(part)
    assert not ids(backfill.backfill(takes, folder), "wrote")
    assert set(ids(backfill.backfill(takes, folder), "already had")) == {d.part for d in done}


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-16")
def test_a_loved_track_is_the_same_once_its_parts_have_its_take(
    loved: tuple[Path, list[backfill.Take]],
) -> None:
    folder, takes = loved
    backfill.backfill(takes, folder)
    example = projects.EXAMPLES / "acid-clave"
    asked = brief.load(example)
    had = project.had(example, asked)
    found = assemble.assemble(asked, registry.discover(root=folder), TARGETS, AUDIO, had=had)
    assert found.gaps == ()
    assert found.track == tomllib.loads((example / "BM-ACL-05.toml").read_text("utf-8"))


# --- one made for the test ---------------------------------------------------------------


def parts(*more: Part) -> Registry:
    """A groove's, with a bass in A minor and a mix that has a strip for it."""
    own = [p for p in samples.groove() if p.kind != "mix"]
    mix = samples.part("mix", "house", "plain", MIX, tags=(PRODUCTION,))
    return registry_of(*own, mix, *more)


def track(
    tmp_path: Path, found: Registry, rated: Rated, *, take: str = TRACK, **fields: Any
) -> tuple[Path, Assembly, list[backfill.Take]]:
    """A track assembled from these parts, rated 4 stars; the folder they are in; and
    the take."""
    folder = tmp_path / "mine" / "night-drive"
    folder.mkdir(parents=True)
    (folder / projects.BRIEF_FILE).write_text("level = 1\nstyles = { detroit-techno = 1 }\n")
    made = samples.assembled(found, **fields)
    project.write(folder, made)
    kept = tmp_path / "parts"
    for part in found.parts.values():
        path = kept / f"{part.id}.toml"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(write.text(part), "utf-8")
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    renders, conn = rated
    render(renders, conn, take, "supercollider", 4)
    return kept, made, backfill.passed_takes(renders, conn)


def given(kept: Path, takes: list[backfill.Take]) -> tuple[list[backfill.Done], dict[str, Part]]:
    done = backfill.backfill(takes, kept)
    found = registry.discover(root=kept)
    assert found.problems == ()
    for part in found.parts.values():
        scores.score_of(part)
    return done, dict(found.parts)


@pytest.mark.req("REQ-PRT-05")
def test_a_form_written_out_in_a_brief_becomes_a_part_and_nothing_else_does(
    tmp_path: Path, rated: Rated
) -> None:
    form = ["intro 8: kick chh", "groove 16"]
    kept, _, takes = track(tmp_path, parts(), rated, form=form)
    done, found = given(kept, takes)
    assert ids(done, "wrote") == ["form/detroit-techno/bm-demog-05"]
    assert len(ids(done, "added the take to")) == len(parts().parts)
    assert found["form/detroit-techno/bm-demog-05"].body["sections"] == [
        {"name": "intro", "bars": [1, 8], "play": ["kick", "chh"]},
        {"name": "groove", "bars": [9, 24], "play": ["kick", "clap", "chh", "ohh", "bass"]},
    ]


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-09")
def test_a_part_that_was_moved_to_the_tracks_key_says_so(tmp_path: Path, rated: Rated) -> None:
    """Those a take played as they are written go together; one it moved doesn't."""
    pad = samples.line("pad", "held", " ".join(["C3"] * 16), "x - - - - - - - - - - - - - - -")
    pad = replace(pad, key="C minor")
    form = ["groove 16: kick bass pad"]
    kept, made, takes = track(tmp_path, parts(pad), rated, form=form, key="A minor")
    assert made.moved == {pad.id}
    _, found = given(kept, takes)
    assert [s.moved for s in found[pad.id].sources] == [False, True]
    assert [s.moved for s in found["pattern/kick/four"].sources] == [False, False]
    families = harmony.families([found[i] for i in ("pattern/bass/rolling", pad.id)])
    assert len(families) == 2


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-12")
def test_a_line_in_a_drums_rhythm_becomes_a_pattern_in_the_tracks_key(
    tmp_path: Path, rated: Rated
) -> None:
    clave = grid("clave", "son", SON)
    kept, made, takes = track(
        tmp_path, parts(clave), rated, form=["intro 5: kick bass", "drop 16"], key="D minor"
    )
    assert [v.name for v in made.voices if v.role == "bass"] == ["bass", "bass_drop"]
    done, found = given(kept, takes)
    line = found["pattern/bass/bm-demog-05"]
    assert (line.role, line.key, line.stars) == ("bass", "D minor", 4)
    assert line.body == {k: made.track["voices"]["bass"][k] for k in ("notes", "gate")}
    added = ids(done, "added the take to")
    assert not {"pattern/bass/rolling", clave.id} & set(added)  # they lent notes and rhythm
    assert "sound/bass/sub" in added


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-13")
def test_a_mix_its_brief_turned_becomes_a_part_in_roles(tmp_path: Path, rated: Rated) -> None:
    other = samples.sound("bass", "acid", "mph_acid", pitched=True)
    knobs = {
        "drop.bass": {"level": [0.0, 4.0], "cutoff": [300.0, 1200.0]},
        "kick": {"level": 1.0},
        "hall": {"decay_s": [2.0, 6.0]},
    }
    kept, made, takes = track(
        tmp_path,
        parts(other),
        rated,
        form=["groove 16", "drop 16", "out 8"],
        parts={"bass": "sound/bass/sub", "drop": {"bass": "sound/bass/acid"}},
        knobs=knobs,
    )
    assert {v.name for v in made.voices} >= {"bass", "bass_drop"}
    done, found = given(kept, takes)
    mix = found["mix/detroit-techno/bm-demog-05"]
    assert mix.tags == (PRODUCTION,) and mix.stars == 4
    assert mix.body["voices"]["bass"] == {
        "mix": {"lowpass": 900, "send": {"hall": -12}},
        "automate": {"level": [[1, -2], [17, -2], [17, 0], [33, 4], [33, -2], [41, -2]]},
        "knobs": {"cutoff": [[17, 300], [33, 1200]]},
        "synth": "mph_acid",
    }
    assert mix.body["voices"]["kick"] == {"mix": {"highpass": 30, "level": 1}}
    assert mix.body["sends"]["hall"]["automate"]["decay_s"][-1] == [41, 6]
    assert mix.body["sidechain"]["targets"] == ["bass"]
    form = found["form/detroit-techno/bm-demog-05"]  # which its bars are counted in
    assert follow.form_of(mix, Registry(found)) == form
    assert "mix/house/plain" in ids(done, "added the take to")


def long_form() -> Part:
    sections = [
        {"name": "Intro", "bars": [1, 8], "play": ["kick", "chh"]},
        {"name": "Groove", "bars": [9, 40], "play": ["kick", "clap", "chh", "bass"]},
    ]
    return samples.part("form", "house", "long", {"sections": sections})


OPENS = {"bass": {"lowpass": [300.0, 3000.0]}}


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-15")
def test_a_turned_mix_names_the_form_part_its_track_was_given(tmp_path: Path, rated: Rated) -> None:
    """The form may be one of mph's own when the parts go into a folder of the user's."""
    _, _, takes = track(tmp_path, parts(long_form()), rated, knobs=OPENS)
    done, found = given(tmp_path / "mine-too", takes)
    assert ids(done, "wrote") == ["mix/detroit-techno/bm-demog-05"]
    assert found["mix/detroit-techno/bm-demog-05"].form == long_form().id


@pytest.mark.req("REQ-PRT-05")
@pytest.mark.req("REQ-ASM-15")
def test_a_turned_mix_over_a_form_of_another_length_brings_that_form(
    tmp_path: Path, rated: Rated
) -> None:
    kept, made, takes = track(tmp_path, parts(long_form()), rated, knobs=OPENS, length=24)
    assert made.moved == {long_form().id}
    _, found = given(kept, takes)
    mix, form = (found[f"{kind}/detroit-techno/bm-demog-05"] for kind in ("mix", "form"))
    assert follow.form_of(mix, Registry(found)) == form
    assert form.body["sections"][-1]["bars"] == [9, 24]
    assert [s.moved for s in found[long_form().id].sources] == [False, True]


@pytest.mark.req("REQ-PRT-05")
def test_a_block_gives_the_take_only_to_what_it_plays(tmp_path: Path, rated: Rated) -> None:
    form = ["intro 16: kick chh", "groove 32", "out 16: kick ohh"]
    turned = {"bass": {"lowpass": [300.0, 3000.0]}}
    kept, _, takes = track(
        tmp_path, parts(), rated, take=BLOCK, form=form, knobs=turned, block=[1, 16]
    )
    done, _ = given(kept, takes)
    assert ids(done, "wrote") == []  # nobody heard the whole form or mix
    assert set(ids(done, "added the take to")) == {
        "mix/house/plain",
        *(
            f"{kind}/{role}"
            for kind, role in (
                ("pattern", "kick/four"),
                ("pattern", "chh/eighths"),
                ("sound", "kick/909"),
                ("sound", "chh/909"),
            )
        ),
    }


@pytest.mark.req("REQ-PRT-05")
def test_a_mix_that_only_lent_a_strip_gains_nothing(tmp_path: Path, rated: Rated) -> None:
    hat = {"voices": {"chh": {"mix": {"pan": 0.3}}}}
    lender = samples.part("mix", "house", "lender", hat, tags=(PRODUCTION,))
    pinned = {"mix": "mix/house/plain"}
    kept, made, takes = track(tmp_path, parts(lender), rated, form=["groove 16"], parts=pinned)
    assert made.track["voices"]["chh"]["mix"] == {"pan": 0.3}
    done, _ = given(kept, takes)
    added = ids(done, "added the take to")
    assert pinned["mix"] in added and lender.id not in added
    assert "mix/night-drive" not in " ".join(ids(done, "wrote"))


@pytest.mark.req("REQ-PRT-05")
def test_a_sound_another_stood_in_for_gains_nothing(tmp_path: Path, rated: Rated) -> None:
    """The recording wasn't on this computer, so Dean heard mph's own synth."""
    digest = "ab" * 32
    clap = samples.sound(
        "clap", "recorded", body={"sound": {"role": "clap", "hash": digest, "why": "a clap"}}
    )
    others = [p for p in parts().parts.values() if p.id != "sound/clap/909"]
    fields: dict[str, Any] = {"form": ["groove 16"], "sounds": "library"}
    synths = {
        f"{r}": f"sound/{r}/{n}"
        for r, n in (("kick", "909"), ("chh", "909"), ("ohh", "909"), ("bass", "sub"))
    }
    kept, _, takes = track(tmp_path, registry_of(*others, clap), rated, parts=synths, **fields)
    heard = {"voice": "clap", "sound": "mph_clap", "why": "the recording isn't here"}
    takes = [replace(t, report={**t.report, "kit": [heard]}) for t in takes]
    done, _ = given(kept, [*map(as_played, takes)])
    added = ids(done, "added the take to")
    assert clap.id not in added and "pattern/clap/backbeat" in added


def as_played(take: backfill.Take) -> backfill.Take:
    raw = tomllib.loads(projects.current().score(take.benchmark).text)
    return replace(take, raw=backfill.applied_variant(raw, take.variant, take.report))


@pytest.mark.req("REQ-PRT-05")
def test_a_sound_that_stayed_under_its_level_gains_nothing(tmp_path: Path, rated: Rated) -> None:
    kept, _, takes = track(tmp_path, parts(), rated, form=["groove 16"])
    done, _ = given(kept, [replace(take, faint=frozenset({"clap"})) for take in takes])
    added = set(ids(done, "added the take to"))
    assert "sound/clap/909" not in added
    assert {"pattern/clap/backbeat", "sound/kick/909"} <= added


@pytest.mark.req("REQ-PRT-05")
def test_a_score_someone_changed_gives_parts_as_any_other_under_their_roles(
    tmp_path: Path, rated: Rated
) -> None:
    found = parts(grid("clave", "son", SON), samples.sound("ohh", "long", "mph_hat", stars=1))
    pins = {"ohh": "sound/ohh/909", "drop": {"ohh": "sound/ohh/long"}}
    form = ["intro 5: kick chh ohh bass", "drop 16"]
    kept, made, _ = track(tmp_path, found, rated, form=form, parts=pins)
    assert made.track["voices"]["chh"]["chokes"] == ["ohh", "ohh_drop"]
    path = tmp_path / "mine" / "night-drive" / f"{TRACK}.toml"
    kick = " | ".join([FOUR] * 3 + [f"{FOUR[:-3]}g ."])  # it turns its phrases (REQ-ASM-21)
    assert made.track["voices"]["kick"]["grid"] == kick
    path.write_text(path.read_text("utf-8").replace(kick, OFFBEATS), "utf-8")
    renders, conn = rated
    takes = backfill.passed_takes(renders, conn)
    done, every = given(kept, takes)
    wrote = ids(done, "wrote")
    assert every["pattern/kick/bm-demog-05"].body["grid"] == OFFBEATS  # the changed one
    assert {every[i].role for i in wrote if every[i].kind == "pattern"} == {"kick", "bass"}
    hats = [every[i].body["sound"] for i in wrote if every[i].kind == "sound"]
    assert {hat["role"] for hat in hats} == {"hat", "hat_open"}  # as loud as the track had them
    # it is one bar again, and chokes a role
    assert "pattern/chh/eighths" in ids(done, "added the take to")
    mix = next(every[i] for i in wrote if i.startswith("mix/"))
    assert mix.roles() == ["bass", "kick"]  # and no bass_drop


@pytest.mark.req("REQ-PRT-05")
def test_a_part_that_has_changed_since_gains_nothing(tmp_path: Path, rated: Rated) -> None:
    kept, _, takes = track(tmp_path, parts(), rated, form=["groove 16"])
    kick = kept / "pattern/kick/four.toml"
    kick.write_text(kick.read_text("utf-8").replace(FOUR, OFFBEATS), "utf-8")
    done, _ = given(kept, takes)
    assert "pattern/kick/four" not in {d.part for d in done}


# --- its strips, and what they say of its form -------------------------------------------


def voice(**fields: Any) -> dict[str, Any]:
    return {"grid": FOUR, "sound": {"synth": "mph_kick"}, **fields}


def raw(voices: dict[str, Any], sections: list[tuple[str, int, int, list[str]]]) -> dict[str, Any]:
    listed = [{"name": n, "bars": [a, b], "play": play} for n, a, b, play in sections]
    return {"voices": voices, "sections": listed, "bars": sections[-1][2]}


@pytest.mark.req("REQ-PRT-05")
def test_a_roles_voices_become_one_strip_that_moves_as_they_did() -> None:
    tom = voice(mix={"level": -3, "lowpass": 800, "send": {"hall": -10}})
    late = voice(mix={"level": -3, "width": 0.5}, automate={"echo": [[9, -90], [17, -6]]})
    late["mix"]["send"] = {"echo": -6}
    found = assembled.mix_body(
        raw({"tom": tom, "tom_out": late}, [("a", 1, 8, ["tom"]), ("b", 9, 16, ["tom_out"])]),
        {"tom": "tom", "tom_out": "tom"},
    )
    assert found["voices"]["tom"] == {
        "mix": {"level": -3, "send": {"hall": -10, "echo": -6}},
        "automate": {
            "lowpass": [[1, 800], [9, 800], [9, 30000], [17, 30000]],
            "width": [[1, 1], [9, 1], [9, 0.5], [17, 0.5]],
            "hall": [[1, -10], [9, -10], [9, -90], [17, -90]],
            "echo": [[1, -90], [9, -90], [17, -6]],
        },
    }


@pytest.mark.req("REQ-PRT-03")
def test_a_form_has_two_sections_where_a_voice_comes_in_or_stops_inside_one() -> None:
    voices = {
        "kick": voice(automate={"level": [[1, 0], [16.5, 0], [16.5, -90], [17, -90]]}),  # a breath
        "tom": voice(automate={"level": [[1, -90], [9, -90], [9, 0]]}),
        "clap": voice(automate={"level": [[1, 0], [13, 0], [13, -90]]}),
        "chh": voice(automate={"level": [[1, 0], [3, -90], [17, -90]]}),  # it never gets going
        "rim": voice(mix={"level": -90}),  # nor is this one ever heard
        "vocal": voice(automate={"level": [[1, -90], [6, -90], [6, 0]]}),  # a bar into a block
    }
    played = ["kick", "tom", "clap", "chh", "rim", "vocal:first"]
    found = assembled.form_body(
        raw(voices, [("drop", 1, 16, played), ("out", 17, 22, ["kick", "tom"])]), {}
    )
    assert [(s["name"], *s["bars"], s["play"]) for s in found["sections"]] == [
        ("drop", 1, 4, ["kick", "clap"]),
        ("drop 2", 5, 8, ["kick", "clap", "vocal"]),
        ("drop 3", 9, 12, ["kick", "tom", "clap", "vocal"]),
        ("drop 4", 13, 16, ["kick", "tom", "vocal"]),
        ("out", 17, 22, ["tom"]),
    ]


@pytest.mark.req("REQ-PRT-01")
def test_a_source_that_was_moved_loads_and_is_written_back(tmp_path: Path) -> None:
    source = Source(TRACK, "supercollider", "ab" * 8, "kick", 4, moved=True)
    part = replace(grid("kick", "four", FOUR), sources=(source,))
    assert part.takes == frozenset() and part.stars == 4
    path = tmp_path / f"{part.id}.toml"
    path.parent.mkdir(parents=True)
    path.write_text(write.text(part), "utf-8")
    assert registry.read(path, tmp_path).sources == (source,)
    path.write_text(write.text(part).replace("moved = true", 'moved = "yes"'), "utf-8")
    with pytest.raises(registry.PartError, match="a source's moved"):
        registry.read(path, tmp_path)
