"""The roles a score says its voices play, and what each then gives
(spec/components/briefs.md: REQ-PRT-01, REQ-PRT-03)."""

from __future__ import annotations

import re
import sqlite3
from dataclasses import replace
from pathlib import Path

import pytest

from mph.bench import projects, score
from mph.parts import backfill, registry, scores, write
from mph.parts.registry import Follows, Part
from tests.brief.samples import FOUR, line
from tests.parts.takes import PINNED, render

Rated = tuple[Path, sqlite3.Connection]

# A track as a sampler's pads play it: a kick of two layers, a hook of two words and then
# another, a reese and a bleep on the bassline, and a recorded chord that comes in later.
PADS = f"""id = "BM-PAD-00"
title = "Pads"
bpm = 160
bars = 16
styles = {{ jungle = 1.0 }}

[roles]
four = "kick"
weight = "kick"
word_one = "hook"
word_two = "hook"
night = "hook"
mid = "reese"
sub_long = "roots"

[voices.four]
grid = "{FOUR}"
sound = {{ synth = "mph_kick909" }}
mix = {{ level = -2 }}
[voices.weight]
grid = "{FOUR}"
sound = {{ synth = "mph_kick" }}
mix = {{ level = -9 }}
[voices.word_one]
grid = "x . . . . . . . . . . . . . . ."
sound = {{ synth = "mph_shout" }}
mix = {{ highpass = 200 }}
[voices.word_two]
grid = ". . . . . . . . x . . . . . . ."
sound = {{ synth = "mph_shout" }}
[voices.night]
grid = ". . . . x . . . . . . . . . . ."
sound = {{ synth = "mph_shout" }}
mix = {{ highpass = 300 }}
[voices.sub]
notes = "F1 - - - - - G#1 - - - C2 - - - - - | F1 - - - - - D#1 - - - - - - - - -"
gate = "x - - . . . X - - . x - . . . . | x - . . . . x - - - - - . . . ."
sound = {{ synth = "mph_sub" }}
[voices.mid]
notes = "F2 - - - - - G#2 - - - C3 - - - - - | F2 - - - - - D#2 - - - - - - - - -"
gate = "x - . . . . x . . . x - . . . . | x - . . . . x - - . . . . . . ."
sound = {{ synth = "mph_reese" }}
[voices.bleep]
notes = "F4 - - - - - G#4 - - - C5 - - - - - | F4 - - - - - D#4 - - - - - - - - -"
gate = "x . . . . . X . . . x . . . . . | x . . . . . x . . . . . . . . ."
sound = {{ synth = "mph_bleep" }}
[voices.sub_long]
notes = "F1 - - - - - - - - - - - - - - - | D#1 - - - - - - - - - - - - - - -"
gate = "x - - - - - - - - - - - - - - - | x - - - - - - - - - - - - - - ."
sound = {{ synth = "mph_sub" }}
[voices.pad]
notes = "F3 - - - - - - - - - - - - - - - | D#3 - - - - - - - - - - - - - - -"
gate = "x - - - - - - - - - - - - - - - | x - - - - - - - - - - - - - - ."
sound = {{ synth = "mph_strings" }}
[voices.stab]
notes = "F3 - - - - - - - - - - - - - - - | F3 - - - - - - - - - - - - - - - | C3 - - - - - - - - - - - - - - - | D#3 - - - - - - - - - - - - - - -"
gate = "x - . . . . . . . . . . . . . . | x - . . . . . . . . . . . . . . | x - . . . . . . . . . . . . . . | x - . . . . . . . . . . . . . ."
[voices.stab.sound]
role = "stab"
hash = "{PINNED}"
from = "freesound 7"
root = "F3"
chord = [0, 4, 7]
why = "a major chord"

[[sections]]
name = "Words"
bars = [1, 2]
play = ["weight", "four", "word_one", "word_two", "sub", "mid", "bleep"]
[[sections]]
name = "Night"
bars = [3, 16]
play = ["four", "weight", "night", "sub", "mid", "bleep", "sub_long", "pad", "stab"]
"""  # noqa: E501


def pads(tmp_path: Path, rated: Rated, text: str = PADS) -> dict[str, Part]:
    """The parts that a take of this score gives, which all load into scores."""
    renders, conn = rated
    folder = tmp_path / "mine" / "pads"
    folder.mkdir(parents=True)
    (folder / projects.PROJECT_FILE).write_text('name = "Pads"\n')
    (folder / "BM-PAD-00.toml").write_text(text)
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    stab = {"voice": "stab", "sound": "it", "hash": PINNED}
    render(renders, conn, "BM-PAD-00", "supercollider", 5, stab)
    backfill.backfill(backfill.passed_takes(renders, conn), tmp_path / "parts")
    found = registry.discover(root=tmp_path / "parts")
    assert found.problems == ()
    for part in found.parts.values():
        scores.score_of(part)
    return dict(found.parts)


@pytest.mark.req("REQ-PRT-03")
def test_a_voice_gives_parts_under_the_role_its_score_says_it_plays(
    tmp_path: Path, rated: Rated
) -> None:
    """A layer gives its sound and no second pattern, and a piece of a phrase neither."""
    found = pads(tmp_path, rated)
    assert sorted(i for i in found if "/bm-pad-00" in i) == sorted(found)
    assert [i for i in found if re.search("/(kick|hook)/", i)] == [
        "pattern/hook/bm-pad-00-night",
        "pattern/kick/bm-pad-00-four",
        "sound/hook/bm-pad-00-night",
        "sound/kick/bm-pad-00-four",
        "sound/kick/bm-pad-00-weight",
    ]
    assert {p.role for p in found.values() if p.role} == {
        *("kick", "hook", "sub", "reese", "bleep", "roots", "pad", "stab")
    }
    assert found["pattern/sub/bm-pad-00"].sources[0].voice == "sub"
    assert found["pattern/reese/bm-pad-00-mid"].sources[0].voice == "mid"


@pytest.mark.req("REQ-PRT-03")
def test_a_layer_is_as_loud_alone_as_all_of_them_were(tmp_path: Path, rated: Rated) -> None:
    """A kick at -20 dB and one at -27 under it, by their names and strips, are one of
    -19.2, which a voice called kick reaches 5.2 dB under its target and 2 down its strip."""
    found = pads(tmp_path, rated)
    for name in ("four", "weight"):
        assert found[f"sound/kick/bm-pad-00-{name}"].body["gain_db"] == -5.2
    assert found["mix/jungle/bm-pad-00"].body["voices"]["kick"]["mix"] == {"level": -2}
    assert all(
        "gain_db" not in found[f"sound/{role}/bm-pad-00{voice}"].body
        for role, voice in (("sub", ""), ("reese", "-mid"), ("roots", "-sub-long"))
    )


@pytest.mark.req("REQ-PRT-03")
def test_a_voice_that_takes_over_a_role_is_as_much_louder_in_its_mix(
    tmp_path: Path, rated: Rated
) -> None:
    """A bass for the words at -19 dB and one for the night at -23, by their names and
    gains, are two sounds at one level, and the mix takes either down 4 dB for the night."""
    text = (
        PADS.replace('sub_long = "roots"', 'sub_long = "sub"')
        .replace("[voices.sub]", "[voices.sub]\ngain_db = -3")
        .replace("[voices.sub_long]", "[voices.sub_long]\ngain_db = -5")
        .replace('"night", "sub", ', '"night", ')
    )
    found = pads(tmp_path, rated, text)
    for name in ("", "-sub-long"):
        assert found[f"sound/sub/bm-pad-00{name}"].body["gain_db"] == -3
    sub = found["mix/jungle/bm-pad-00"].body["voices"]["sub"]
    assert sub == {"automate": {"level": [[1, 0], [3, 0], [3, -4], [17, -4]]}}


@pytest.mark.req("REQ-PRT-03")
def test_a_form_and_a_mix_speak_of_the_roles(tmp_path: Path, rated: Rated) -> None:
    """A role's strip is that of the first of its voices that plays in each section."""
    found = pads(tmp_path, rated)
    form = found["form/jungle/bm-pad-00"]
    assert [s["play"] for s in form.body["sections"]] == [
        ["kick", "hook", "sub", "reese", "bleep"],
        ["kick", "hook", "sub", "reese", "bleep", "roots", "pad", "stab"],
    ]
    strips = found["mix/jungle/bm-pad-00"].body["voices"]
    assert strips["kick"] == {"mix": {"level": -2}}
    assert strips["hook"]["automate"]["highpass"] == [[1, 200], [3, 200], [3, 300], [17, 300]]


@pytest.mark.req("REQ-PRT-03")
def test_a_pattern_starts_where_its_first_section_does_and_says_its_chord(
    tmp_path: Path, rated: Rated
) -> None:
    """A take's second section starts it on bar 3 of 4, and so does a track of its own."""
    body = pads(tmp_path, rated)["pattern/stab/bm-pad-00"].body
    assert re.findall(r"[A-G]#?\d", body["notes"]) == ["C3", "D#3", "F3", "F3"]
    assert body["chord"] == [0, 4, 7]


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.req("REQ-PRT-03")
@pytest.mark.req("REQ-ASM-19")
def test_a_line_on_anothers_notes_says_whose_it_is(tmp_path: Path, rated: Rated) -> None:
    """Two octaves and more over the sub and one over it, whatever each one holds; but not
    a chord's roots, a note to a bar, which any two parts of a chord share."""
    found = pads(tmp_path, rated)
    said = {i: p.follows for i, p in found.items() if p.kind == "pattern" and p.follows}
    assert said == {
        "pattern/bleep/bm-pad-00": Follows("sub", 3),
        "pattern/reese/bm-pad-00-mid": Follows("sub", 1),
    }


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.parametrize("wrong", ['forty = "kick"', 'pad = "Long Notes"', "pad = 3"])
def test_a_role_for_no_voice_or_that_is_none_is_refused(
    tmp_path: Path, rated: Rated, wrong: str
) -> None:
    text = PADS.replace("[roles]", f"[roles]\n{wrong}")
    with pytest.raises(score.ScoreError, match="BM-PAD-00: roles says"):
        pads(tmp_path, rated, text)


@pytest.mark.req("REQ-PRT-03")
def test_a_score_says_its_key_for_the_patterns_that_play_notes(
    tmp_path: Path, rated: Rated
) -> None:
    said = PADS.replace("bpm = 160\n", 'bpm = 160\nkey = "F minor"\n')
    found = pads(tmp_path, rated, said)
    keys = {part.role: part.key for part in found.values() if part.kind == "pattern"}
    assert {role for role, key in keys.items() if key} == {
        *("sub", "reese", "bleep", "roots", "pad", "stab")
    }
    assert set(keys.values()) == {"F minor", ""}
    assert score.load_text(said).digest() == score.load_text(PADS).digest()  # for parts alone


@pytest.mark.req("REQ-PRT-03")
def test_a_score_whose_key_is_none_is_refused(tmp_path: Path, rated: Rated) -> None:
    with pytest.raises(score.ScoreError, match="BM-PAD-00: key is one such as"):
        pads(tmp_path, rated, PADS.replace("bpm = 160\n", 'bpm = 160\nkey = "F"\n'))


@pytest.mark.req("REQ-PRT-03")
def test_a_score_says_which_track_it_is_another_version_of(tmp_path: Path, rated: Rated) -> None:
    said = PADS.replace("bpm = 160\n", 'bpm = 160\nversion_of = "BM-HIT-00"\n')
    sources = [s for part in pads(tmp_path, rated, said).values() for s in part.sources]
    assert {(s.benchmark, s.track) for s in sources} == {("BM-PAD-00", "BM-HIT-00")}
    assert score.load_text(said).digest() == score.load_text(PADS).digest()  # for parts alone


@pytest.mark.req("REQ-PRT-03")
@pytest.mark.parametrize("wrong", ['"BM-PAD-00"', '"the first one"', "5"])
def test_a_score_that_is_a_version_of_no_other_track_is_refused(
    tmp_path: Path, rated: Rated, wrong: str
) -> None:
    with pytest.raises(score.ScoreError, match="BM-PAD-00: version_of is the id of the track"):
        pads(tmp_path, rated, PADS.replace("bpm = 160\n", f"bpm = 160\nversion_of = {wrong}\n"))


@pytest.mark.req("REQ-PRT-03")
def test_a_variants_own_styles_are_its_parts(tmp_path: Path, rated: Rated) -> None:
    """The jungle take of a breakbeat score is jungle, and its others are as they were."""
    renders, conn = rated
    render(renders, conn, "BM-DRUM-09", "jungle-supercollider", 4)
    render(renders, conn, "BM-DRUM-09", "supercollider", 4)
    takes = backfill.passed_takes(renders, conn, ["drum-patterns"])
    fits = {t.variant: backfill.parts_of(t)[0].styles for t in takes}
    assert fits == {"supercollider": {"breakbeat": 1.0}, "jungle-supercollider": {"jungle": 1.0}}


FOLLOWER = line("bleep", "a", "F4 - - -", "x . . .", follows=Follows("sub", 4))


@pytest.mark.req("REQ-PRT-01")
def test_a_part_that_follows_a_role_reads_back_the_same(tmp_path: Path) -> None:
    path = tmp_path / f"{FOLLOWER.id}.toml"
    path.parent.mkdir(parents=True)
    path.write_text(write.text(FOLLOWER), "utf-8")
    assert registry.read(path, tmp_path) == replace(FOLLOWER, path=path)


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.parametrize(
    "said",
    [
        'follows = "sub"',
        'follows = { role = "sub" }',
        'follows = { role = "sub", octaves = 1.5 }',
        'follows = { role = "Sub Bass", octaves = 1 }',
        'follows = { role = "bleep", octaves = 1 }',
    ],
)
def test_a_part_that_follows_wrongly_is_refused(tmp_path: Path, said: str) -> None:
    path = tmp_path / f"{FOLLOWER.id}.toml"
    path.parent.mkdir(parents=True)
    text = write.text(FOLLOWER)
    path.write_text(re.sub("^follows = .*$", said, text, flags=re.MULTILINE), "utf-8")
    with pytest.raises(registry.PartError, match="follows says whose line"):
        registry.read(path, tmp_path)
