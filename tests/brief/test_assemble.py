"""Assembling a project from a brief (spec/components/briefs.md: REQ-ASM-01,
REQ-ASM-04, REQ-ASM-05, REQ-ASM-09)."""

from __future__ import annotations

import tomllib
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from mph.bench import projects, score
from mph.brief import assemble, explain, project, written
from mph.brief.brief import BriefError
from mph.parts import registry
from mph.parts.registry import Part
from tests.brief import samples
from tests.brief.samples import (
    BOTH,
    DETROIT,
    EIGHTHS,
    FOUR,
    JERSEY,
    grid,
    line,
    registry_of,
    sound,
)

BLEND = {"detroit-techno": 0.6, "jersey-garage": 0.4}
TRACK, BLOCK = "BM-DEMOG-05", "BM-DEMOG-01"
SPARSE = "X . . . . . . . X . . . . . . ."


# --- the project it writes (REQ-ASM-01) --------------------------------------------------


@pytest.mark.req("REQ-ASM-01")
def test_a_brief_becomes_a_project_with_its_track_and_first_block(tmp_path: Path) -> None:
    folder = tmp_path / "night-drive"
    folder.mkdir()
    (folder / projects.BRIEF_FILE).write_text("level = 1\nstyles = { detroit-techno = 1 }\n")
    form = ["intro 8: kick chh", "groove 24: kick clap chh ohh bass", "outro 8: kick"]
    found = samples.assembled(registry_of(*samples.groove()), form=form, name="Night drive")
    project.write(folder, found)
    projects.use(projects.Settings(examples=False, folders=(tmp_path,)))
    made = projects.current().find("night-drive")
    assert (made.name, made.problem) == ("Night drive", "")
    track, block = score.load(TRACK), score.load(BLOCK)
    assert (track.bars, track.bpm, track.project) == (40, 120, "Night drive")
    assert [(s.name, s.first, s.last) for s in track.sections] == [
        ("intro", 1, 8),
        ("groove", 9, 32),
        ("outro", 33, 40),
    ]
    raw = tomllib.loads((folder / f"{TRACK}.toml").read_text("utf-8"))
    assert raw["styles"] == {"detroit-techno": 1.0}  # so its takes can become parts
    assert block.excerpt == score.Excerpt(TRACK, 9, 32)  # the groove
    assert {v.name for v in block.voices} == {"kick", "clap", "chh", "ohh", "bass"}


@pytest.mark.req("REQ-ASM-01")
def test_each_voice_says_which_parts_it_plays_and_how_they_were_fitted(tmp_path: Path) -> None:
    lent = grid("shaker", "played", EIGHTHS, **samples.PLAYED)
    found = samples.assembled(registry_of(*samples.groove(), lent), form=["groove 16"])
    folder = tmp_path / "x"
    folder.mkdir()
    (folder / projects.BRIEF_FILE).write_text("")
    project.write(folder, found)
    text = (folder / f"{TRACK}.toml").read_text("utf-8")
    said = " ".join(text.replace("#", " ").split())
    kick, hat = (next(v for v in found.voices if v.name == n) for n in ("kick", "chh"))
    part = kick.pattern.part
    assert f"{part.id} ({part.digest}, 5 stars, from BM-KICKFOUR-00's" in said
    assert kick.sound is not None and f"its sound is {kick.sound.part.id}" in said
    turns = "leaves the end of every fourth bar open"
    lent_by = "played with the feel of pattern/shaker/played"
    assert f"fitted: as loud as any closed hat, {turns}, {lent_by}" in said
    assert hat.feel is not None
    assert all(len(row) <= 88 for row in text.splitlines() if row.startswith("#"))


@pytest.mark.req("REQ-ASM-01")
def test_a_section_that_asks_for_its_own_part_has_a_voice_of_its_own() -> None:
    parts = [
        *samples.groove(),
        grid("kick", "sparse", SPARSE, styles={"detroit-techno": 0.4}, tags=("sparse",)),
    ]
    pinned = samples.assembled(
        registry_of(*parts),
        form=["intro 8: kick", "groove 16"],
        parts={"kick": "pattern/kick/four", "intro": {"kick": "pattern/kick/sparse"}},
    )
    tagged = samples.assembled(
        registry_of(*parts),
        form=["Intro 8: kick", "groove 16"],
        tags={"intro": {"kick": ["sparse"]}},
    )
    for found in (pinned, tagged):
        intro = next(v for v in found.voices if v.sections == (0,))
        assert intro.pattern.part.id == "pattern/kick/sparse"
    assert [s["play"][0] for s in pinned.track["sections"]] == ["kick", "kick_groove"]
    whole = samples.assembled(registry_of(*parts), form=["intro 8: kick", "groove 16"])
    assert [v.name for v in whole.voices if v.role == "kick"] == ["kick"]  # one voice a role


@pytest.mark.req("REQ-ASM-01")
def test_a_phrase_is_cued_again_until_its_section_ends() -> None:
    held = "x" + " -" * 15
    notes = " | ".join(" ".join([note] * 16) for note in ("A2", "C3"))
    call = {"phrases": {"call": {"notes": notes, "gate": f"{held} | {held}"}}}
    parts = [*samples.groove(), samples.part("pattern", "horn", "call", call)]
    found = samples.assembled(registry_of(*parts), form=["groove 8: kick horn"])
    assert found.track["sections"][0]["play"] == ["kick", "horn:call"]
    assert found.track["voices"]["horn"]["cues"] == [[3, "call"], [5, "call"], [7, "call"]]


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-TRK-08")
def test_a_parts_phrases_are_cued_in_turn() -> None:
    """A question and then its answer, round and round, each as long as it is."""
    held, rest = "x" + " -" * 15, " ".join("." * 16)
    phrases = {
        "asks": {"notes": " | ".join([" ".join(["A2"] * 16)] * 2), "gate": f"{held} | {rest}"},
        "answers": {"notes": " ".join(["C3"] * 16), "gate": held},
    }
    parts = [*samples.groove(), samples.part("pattern", "horn", "talk", {"phrases": phrases})]
    found = samples.assembled(
        registry_of(*parts), form=["intro 4: kick", "a 8: kick horn", "b 2: kick horn"]
    )
    assert [s["play"] for s in found.track["sections"][1:]] == [["kick", "horn:asks"]] * 2
    assert found.track["voices"]["horn"]["cues"] == [
        [7, "answers"],
        [8, "asks"],
        [10, "answers"],
        [11, "asks"],
    ]  # and the last section starts with the question again, with no bar left for an answer


@pytest.mark.req("REQ-ASM-01")
def test_a_role_may_pin_its_pattern_and_its_sound() -> None:
    parts = [
        *samples.groove(),
        grid("kick", "sparse", SPARSE, styles={"detroit-techno": 0.4}),
        sound("kick", "808", "mph_kick", styles={"detroit-techno": 0.4}),
        grid("rim", "offs", samples.OFFBEATS),
        line("bass", "low", " ".join(["A0"] * 16), "x " * 15 + "x"),
    ]
    found = samples.assembled(
        registry_of(*parts),
        form=["intro 8: kick", "groove 16"],
        parts={
            "kick": ["sound/kick/808", "pattern/kick/sparse"],
            "bass": ["pattern/bass/low", "pattern/rim/offs"],  # its notes, in the rim's rhythm
            "intro": {"kick": "pattern/kick/four"},
        },
    )
    voices = {v.name: v for v in found.voices}
    assert set(voices) == {"kick", "kick_groove", "clap", "chh", "ohh", "bass"}
    intro, groove, bass = voices["kick"], voices["kick_groove"], voices["bass"]
    assert intro.pattern.part.id == "pattern/kick/four" and intro.sound is not None
    assert not intro.sound.pinned  # a section's own pins are all there is to pin there
    assert (groove.pattern.part.id, groove.pattern.pinned) == ("pattern/kick/sparse", True)
    assert groove.sound is not None
    assert (groove.sound.part.id, groove.sound.pinned) == ("sound/kick/808", True)
    assert bass.pattern.part.id == "pattern/bass/low" and bass.rhythm is not None
    assert bass.rhythm.part.id == "pattern/rim/offs" and found.gaps == ()


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-PRJ-05")
def test_a_free_recording_says_who_made_it() -> None:
    pinned = {"hash": "ab" * 32, "role": "vocal", "why": "a word", "from": "freesound 7"}
    credit = "A word by somebody, https://freesound.org/s/7/"
    word = samples.part("sound", "vocal", "word", {"sound": pinned}, licence="cc-by", credit=credit)
    parts = registry_of(*samples.groove(), grid("vocal", "one", SPARSE), word)
    form = ["groove 16: kick vocal"]
    found = samples.assembled(parts, form=form, sounds="free")
    assert found.track["voices"]["vocal"]["sound"] == pinned and found.gaps == ()
    text = written.track_text(found)
    said = " ".join(text.replace("#", " ").split())
    assert f"the recording is {credit} (cc-by)" in said
    synth = samples.assembled(parts, form=form)  # which can't have it
    assert [g.what for g in synth.gaps] == ["no synthesised vocal sound among the parts"]
    none = samples.assembled(
        registry_of(*samples.groove(), grid("vocal", "one", SPARSE)), form=form, sounds="free"
    )
    assert [g.what for g in none.gaps] == ["no synthesised or free vocal sound among the parts"]


@pytest.mark.req("REQ-ASM-05")
def test_a_track_says_which_of_its_parts_are_new() -> None:
    made = [
        replace(p, sources=(), made="by hand")
        for role in ("bell", "keys_a", "keys_b")
        for p in (grid(role, "new"), sound(role, "new", "mph_bell"))
    ]
    old = [p for p in samples.groove() if p.role in ("kick", "")]
    form = ["groove 16: kick bell", "drop 16: kick bell keys_a keys_b"]
    hear = str(samples.assembled(registry_of(*old, *made), form=form).track["hear"])
    assert "from parts mph knows: the kick of BM-KICKFOUR-00. New here: the bell and keys." in hear


@pytest.mark.req("REQ-ASM-01")
def test_the_form_is_a_part_that_fits_or_a_groove_when_there_is_none() -> None:
    body = {
        "sections": [
            {"name": "Intro", "bars": [1, 4], "play": ["kick"]},
            {"name": "Groove", "bars": [5, 20], "play": ["kick", "bass"]},
        ]
    }
    form = samples.part("form", "house", "short", body)
    found = samples.assembled(registry_of(*samples.groove(), form))
    assert found.form is not None and found.form.part is form
    assert (found.block, found.track["bars"]) == ((5, 20), 20)
    bare = samples.assembled(registry_of(*samples.groove()))
    assert bare.form is None and bare.track["bars"] == 32
    assert [g.what for g in bare.gaps] == ["there is no form part at all"]


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-TRK-06")
def test_a_track_renders_at_the_delivery_rate_as_the_remixes_do() -> None:
    found = samples.assembled(registry_of(*samples.groove()))
    assert found.track["rate"] == samples.AUDIO.delivery_sample_rate == 48000
    assert found.track["rate"] < samples.AUDIO.production_sample_rate


@pytest.mark.req("REQ-ASM-01")
def test_a_remix_says_it_cant_be_assembled_yet() -> None:
    brief = samples.brief_of(source={"hash": "ab" * 32})
    with pytest.raises(BriefError, match="the `remix` skill makes remixes"):
        assemble.assemble(brief, registry_of(*samples.groove()), samples.TARGETS, samples.AUDIO)
    with pytest.raises(BriefError, match="no part plays any of the roles its form asks for"):
        samples.assembled(registry_of(*samples.groove()), form=["groove 16: siren"])


# --- its tempo (REQ-ASM-09) --------------------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
def test_the_tempo_is_the_briefs_or_its_styles_by_weight() -> None:
    parts = [
        *samples.groove(styles=BOTH, bpm=125.0),
        grid("chh", "d", EIGHTHS, styles=DETROIT, bpm=130.0),
        grid("chh", "j", EIGHTHS, styles=JERSEY, bpm=120.0),
    ]
    found = registry_of(*parts)

    def bpm(**fields: object) -> float:
        return assemble.tempo(samples.work(found, **fields))

    # five patterns fit both styles alike, so each counts for half of what one of its own does
    detroit, jersey = (5 * 0.5 * 125 + 130) / 3.5, (5 * 0.5 * 125 + 120) / 3.5
    assert bpm() == round(detroit)
    assert bpm(styles=BLEND) == round(0.6 * detroit + 0.4 * jersey)
    assert bpm(styles={"dub-techno": 1.0}) == registry.DEFAULT_BPM  # no pattern fits it
    assert bpm(bpm=133) == 133
    assert bpm(bpm=[128, 132]) == 128 and bpm(bpm=[110, 118]) == 118


# --- how loud its hats are (REQ-ASM-09) --------------------------------------------------


@pytest.mark.req("REQ-ASM-09")
@pytest.mark.req("REQ-BEN-09")
def test_a_synth_hat_is_as_loud_as_any_other_hat() -> None:
    def sounds(*other: Part, **fields: Any) -> dict[str, dict[str, Any]]:
        parts = [p for p in samples.groove() if not other or p.id != "sound/chh/909"]
        made = samples.assembled(
            registry_of(*parts, *other), form=["groove 16: kick chh ohh"], **fields
        )
        return {name: voice["sound"] for name, voice in made.track["voices"].items()}

    # its part's sound names no role, and mph's levels know the hats by these
    found = sounds()
    assert found["chh"] == {"synth": "mph_hat", "role": "hat"}
    assert found["ohh"] == {"synth": "mph_hat", "role": "hat_open"}
    assert "role" not in found["kick"]  # it is levelled by its voice's name
    # one that says how loud it is, and a recording, stay as they are
    soft = {"synth": "mph_hat", "role": "shaker"}
    assert sounds(sound("chh", "soft", body={"sound": soft}))["chh"] == soft
    tape = {"role": "chh", "words": ["909"]}
    assert sounds(sound("chh", "tape"), sounds="library")["chh"] == tape
    # with no sound at all, mph's own hat stands in, and not a rimshot
    assert sounds(sound("chh", "tape"))["chh"] == {"role": "hat", "synth": "auto"}


# --- why, and what is missing (REQ-ASM-04, REQ-ASM-05) -----------------------------------


@pytest.mark.req("REQ-ASM-04")
def test_explain_says_why_each_part_was_chosen() -> None:
    parts = [
        *samples.groove(styles=BOTH),
        grid("kick", "other", FOUR, styles=DETROIT, stars=4),
        grid("shaker", "played", EIGHTHS, styles=JERSEY, **samples.PLAYED),
        samples.part("mix", "house", "trial", {}, styles=BOTH),
    ]
    found = samples.assembled(
        registry_of(*parts), styles=BLEND, form=["intro 8: kick", "groove 16"], key="C minor"
    )
    text = "\n".join(explain.lines(found))
    kick = found.voices[0]
    assert "night-drive: level 1, seed 1, detroit-techno 60%, jersey-garage 40%" in text
    assert "written out in the brief: intro 1-8, groove 9-24" in text
    assert "kick: in intro, groove" in text
    assert f"pattern  {kick.pattern.part.id}  ({kick.pattern.score:.2f}, " in text
    take = kick.pattern.part.sources[0]
    assert f"5 stars, {take.benchmark} {take.variant})" in text  # the take it came from
    other = kick.pattern.others[0]
    assert f"others: {other.part.id} {other.score:.2f}" in text
    assert "played with the feel of pattern/shaker/played (drop 0.1, nudge_ms 3)" in text
    assert "moved by +3 semitones, to fit C minor" in text
    # the mix has a strip for none of the five voices (REQ-ASM-17), and there is no other
    assert "mix      mix/house/plain  (0.00, 5 stars, BM-HOUSEPLAIN-00 house-plain)" in text
    assert "24 bars, 0:48" in text  # at 120 bpm


@pytest.mark.req("REQ-ASM-05")
def test_a_gap_gets_the_nearest_part_and_says_so() -> None:
    """A style nothing fits still makes a track, and each stand-in is named."""
    found = samples.assembled(
        registry_of(*samples.groove(styles=JERSEY)), styles={"dub-techno": 1}, form=["groove 16"]
    )
    assert {v.role for v in found.voices} == {"kick", "clap", "chh", "ohh", "bass"}
    assert all(v.pattern.stand_in for v in found.voices)
    said = {g.what: g.fill for g in found.gaps}
    assert said["no kick pattern fits dub-techno 100%"] == "pattern/kick/four stands in"
    assert said["no bass sound fits dub-techno 100%"] == "sound/bass/sub stands in"
    lines = "\n".join(explain.lines(found))
    assert "a stand-in: no part for it fits the brief's styles" in lines
    assert "! no kick pattern fits dub-techno 100%: pattern/kick/four stands in" in lines
    assert all(u.stand_in for u in found.used())


@pytest.mark.req("REQ-ASM-05")
def test_a_role_with_no_sound_plays_mphs_own_and_one_with_no_pattern_is_left_out() -> None:
    parts = [p for p in samples.groove() if p.id not in ("sound/clap/909", "sound/bass/sub")] + [
        sound("clap", "sampled")
    ]
    found = samples.assembled(registry_of(*parts), form=["groove 16: kick clap bass vox"])
    voices = found.track["voices"]
    assert set(voices) == {"kick", "clap", "bass"}
    assert voices["clap"]["sound"] == {"role": "clap", "synth": "auto"}
    assert "synth" in voices["bass"]["sound"]
    said = {g.what: g.fill for g in found.gaps}
    assert said == {
        "no synthesised clap sound among the parts": "mph's own synth stands in",
        "no synthesised bass sound among the parts": "mph's own synth stands in",
        "no vox pattern among the parts": "vox is left out",
    }


@pytest.mark.req("REQ-ASM-05")
def test_a_pin_a_tag_or_a_knob_nothing_takes_is_a_gap() -> None:
    form = samples.part(
        "form", "house", "x", {"sections": [{"name": "A", "bars": [1, 8], "play": ["kick"]}]}
    )
    found = samples.assembled(
        registry_of(*samples.groove(), form),
        parts={"bass": "pattern/bass/rolling", "drop": {"kick": "pattern/kick/four"}},
        tags={"kick": ["dark"]},
        knobs={"a": {"kick": {"gain_db": -1}, "bass": {"cutoff": 300}}},
    )
    assert {(g.what, g.fill) for g in found.gaps} == {
        ("the brief sets bass, but no section plays bass", "unused"),
        ("the brief sets drop.kick, but no section called drop plays kick", "unused"),
        ("the brief sets a.bass, but no section called a plays bass", "unused"),
        ("no kick part carries the tag dark", "chosen without it"),
    }
    sampled = [p for p in samples.groove() if p.id != "sound/kick/909"]
    library = samples.assembled(
        registry_of(*sampled, sound("kick", "sampled")),
        form=["groove 16: kick"],
        sounds="library",
        knobs={"kick": {"wobble": 3}},
    )
    assert [(g.what, g.fill) for g in library.gaps] == [("kick has no knob wobble", "unused")]


# --- Dean's parts ------------------------------------------------------------------------


@pytest.mark.req("REQ-ASM-01")
@pytest.mark.req("REQ-ASM-05")
def test_every_style_deans_parts_fit_assembles_into_a_track() -> None:
    """A brief of two lines, for each style and a blend: a score mph can play."""
    found = registry.discover()
    for style in sorted(found.styles()):
        made = samples.assembled(found, styles={style: 1}, length=16)
        assert made.track["bars"] == 16, style
    for seed in range(1, 11):
        made = samples.assembled(found, styles=BLEND, seed=seed, form=["groove 32"])
        # mph has few grooves of these styles, so a seed may draw most of one (REQ-ASM-12)
        assert all("parts play together in BM-" in gap.what for gap in made.gaps), seed
        assert made.block == (1, 32)
        assert {v.role for v in made.voices} == {"kick", "clap", "chh", "ohh", "bass"}


@pytest.mark.req("REQ-ASM-09")
def test_the_remixs_own_parts_stay_in_tune_together() -> None:
    """The bass, stabs and strings of one take play in its key, whoever else plays, the
    bass in a rhythm of its own (REQ-ASM-12)."""
    taken = ("BM-LTDJ-", "BM-DRUM-")  # the remix's own parts, and drums with a rhythm to lend
    every = registry.discover().parts.values()
    found = registry_of(
        *(p for p in every if any(s.benchmark.startswith(taken) for s in p.sources))
    )
    made = samples.assembled(found, styles=BLEND, length="4:00")
    tunes = [v for v in made.voices if "notes" in v.table]
    takes = [v.pattern.part.takes for v in tunes]
    assert len(tunes) > 2 and frozenset.intersection(*takes)  # all from the remix
    assert made.key is None
    for voice in tunes:
        written = str(voice.pattern.part.body["notes"])
        assert set(voice.table["notes"].split()) <= {*written.split(), "-"}, voice.name
        assert (voice.table["notes"] == written) == (voice.rhythm is None), voice.name


@pytest.mark.req("REQ-ASM-09")
def test_a_line_from_another_take_moves_to_the_basss_key() -> None:
    gate = "x x x x x x x x x x x x x x x x"
    bass = line("bass", "a", "A1 A1 C2 E2 A1 A1 C2 E2 A1 A1 D2 E2 F2 E2 C2 A1", gate)
    lead = line("lead", "c", "C3 C3 D#3 G3 C3 C3 D#3 G3 C3 C3 F3 G3 G#3 G3 D#3 C3", gate)
    found = samples.assembled(registry_of(bass, lead), form=["groove 8: bass lead"])
    assert found.key == "A minor"
    assert found.track["voices"]["lead"]["notes"].startswith("A2 A2 C3 E3")
    assert found.track["voices"]["bass"]["notes"] == bass.body["notes"]
