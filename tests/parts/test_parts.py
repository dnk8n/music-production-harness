"""Parts: files of patterns, sounds, mixes and forms (spec/components/briefs.md:
REQ-PRT-01, REQ-PRT-02)."""

from __future__ import annotations

import re
import tomllib
from collections import defaultdict
from dataclasses import replace
from pathlib import Path

import pytest

from mph.bench import score
from mph.brief.backgrounds import BACKGROUNDS
from mph.catalogue.licences import CLEAR
from mph.parts import registry, scores, write
from mph.parts.registry import PartError
from tests.parts.samples import PARTS, write_parts


@pytest.mark.req("REQ-PRT-01")
def test_a_part_is_a_file_named_by_its_path(tmp_path: Path) -> None:
    found = registry.discover(root=write_parts(tmp_path / "parts"))
    assert found.problems == ()
    assert list(found.parts) == sorted(PARTS)
    kick = found.parts["pattern/kick/four-floor"]
    assert (kick.kind, kick.role, kick.bpm, kick.bars, kick.meter) == (
        "pattern",
        "kick",
        130.0,
        1,
        "4/4",
    )
    assert kick.styles == {"detroit-techno": 1.0, "house": 0.8}
    assert kick.tags == ("four-to-the-floor", "mechanical")
    assert kick.sources == (
        registry.Source("BM-GRV-00", "supercollider", "0123456789abcdef", "kick", 5),
    )
    assert kick.stars == 5
    assert found.parts["sound/kick/909"].made and found.parts["sound/kick/909"].stars is None
    assert found.styles() == {"detroit-techno", "house"}
    assert [p.id for p in found.of("pattern", "bass")] == ["pattern/bass/rolling"]
    assert found.parts["mix/detroit-techno/ducked"].roles() == ["bass", "kick"]
    assert found.parts["form/detroit-techno/short"].roles() == ["bass", "kick"]


@pytest.mark.req("REQ-PRT-01")
def test_a_parts_file_says_whether_a_take_made_it(tmp_path: Path) -> None:
    found = registry.discover(root=write_parts(tmp_path)).parts
    by_take, by_hand = found["pattern/kick/four-floor"], found["sound/kick/909"]
    first = "# A part (spec/components/briefs.md, REQ-PRT-01)"
    assert write.text(by_take).startswith(f"{first}, made by `mph parts backfill`.\n")
    assert write.text(by_hand).startswith(f"{first}.\n")
    # as it does for one an agent made that has been played in a take since
    played = replace(by_hand, sources=by_take.sources)
    assert write.text(played).startswith(f"{first}.\n")


@pytest.mark.req("REQ-PRT-01")
def test_a_users_part_is_used_instead_of_deans(tmp_path: Path) -> None:
    deans = write_parts(tmp_path / "deans")
    mine = PARTS["pattern/kick/four-floor"].replace("an even pulse", "my own pulse")
    own = write_parts(tmp_path / "own", {"pattern/kick/four-floor": mine})
    found = registry.discover([own], root=deans)
    kick = found.parts["pattern/kick/four-floor"]
    assert (kick.why, kick.own) == ("my own pulse", True)
    assert not found.parts["pattern/bass/rolling"].own
    missing = registry.discover([tmp_path / "nowhere"], root=deans)
    assert "isn't a folder" in missing.problems[0]


@pytest.mark.req("REQ-PRT-01")
def test_a_part_with_the_same_body_has_the_same_digest(tmp_path: Path) -> None:
    found = registry.discover(root=write_parts(tmp_path))
    kick = found.parts["pattern/kick/four-floor"]
    same = registry.parse("pattern/kick/other", {**_raw(kick), "why": "said otherwise"})
    assert same.digest == kick.digest
    assert registry.body_digest("pattern", "kick", {"grid": "x"}) != kick.digest


def _raw(part: registry.Part) -> dict[str, object]:
    return {
        "kind": part.kind,
        "role": part.role,
        "made": "a test",
        "body": dict(part.body),
    }


BROKEN = [
    ("pattern/kick/x", {"kind": "loop", "body": {}}, "kind must be one of"),
    ("Pattern/kick/x", {"kind": "pattern"}, "must be <kind>/<group>/<name>"),
    ("sound/kick/x", {"kind": "pattern", "role": "kick"}, "a pattern part lives under pattern/"),
    ("pattern/kick/x", {"kind": "pattern", "made": "me", "body": {"grid": "x"}}, "needs its role"),
    (
        "pattern/bass/x",
        {"kind": "pattern", "role": "kick", "made": "me"},
        "lives under pattern/kick/",
    ),
    ("mix/house/x", {"kind": "mix", "role": "kick", "made": "me"}, "it takes no role"),
    ("pattern/kick/x", {"kind": "pattern", "role": "kick", "made": "me"}, "needs its body"),
    (
        "pattern/kick/x",
        {"kind": "pattern", "role": "kick", "made": "me", "body": {"sound": {}}},
        "body holds",
    ),
    (
        "sound/kick/x",
        {"kind": "sound", "role": "kick", "made": "me", "body": {"params": {}}},
        "needs sound",
    ),
    (
        "mix/house/x",
        {"kind": "mix", "made": "me", "body": {"voices": {"bass": {"grid": "x"}}}},
        "only each role's mix and automate",
    ),
    (
        "mix/house/x",
        {"kind": "mix", "made": "me", "body": {"voices": {"acid": {"knobs": {}}}}},
        "names the synth",
    ),
    (
        "sound/kick/x",
        {
            "kind": "sound",
            "role": "kick",
            "made": "me",
            "form": "form/house/x",
            "body": {"sound": {}},
        },
        "form is the id of the form part",
    ),
    (
        "mix/house/x",
        {"kind": "mix", "made": "me", "form": "mix/house/y", "body": {"voices": {}, "master": {}}},
        "form is the id of the form part",
    ),
    (
        "form/house/x",
        {"kind": "form", "made": "me", "body": {"sections": [{"play": ["vox:hook"]}]}},
        "with no cues",
    ),
    ("pattern/kick/x", {"kind": "pattern", "role": "kick", "body": {"grid": "x"}}, "[[source]]"),
    (
        "pattern/kick/x",
        {
            "kind": "pattern",
            "role": "kick",
            "made": "me",
            "styles": {"house": 2},
            "body": {"grid": "x"},
        },
        "from 0 to 1",
    ),
    (
        "pattern/kick/x",
        {"kind": "pattern", "role": "kick", "made": "me", "meter": "7/8", "body": {"grid": "x"}},
        "meter is 4/4",
    ),
    (
        "pattern/bass/x",
        {"kind": "pattern", "role": "bass", "made": "me", "key": "Cm", "body": {"grid": "x"}},
        'key is one such as "A minor"',
    ),
    ("pattern/kick/x", {"kind": "pattern", "colour": "red"}, "unknown keys ['colour']"),
    (
        "sound/vocal/x",
        {
            "kind": "sound",
            "role": "vocal",
            "made": "me",
            "licence": "cc0",
            "body": {"sound": {"hash": "ab" * 32, "why": "a word", "from": "freesound 7"}},
        },
        "needs its licence (such as cc0) and its credit",
    ),
    (
        "sound/place/x",
        {
            "kind": "sound",
            "role": "place",
            "made": "me",
            "lasts": 90,
            "body": {"sound": {"synth": "mph_weather"}},
        },
        "lasts is how many seconds long a sound's recording is, and this has none",
    ),
    (
        "sound/place/x",
        {
            "kind": "sound",
            "role": "place",
            "made": "me",
            "lasts": 0,
            "body": {"sound": {"hash": "ab" * 32, "why": "rain"}},
        },
        "lasts must be above 0",
    ),
    (
        "pattern/kick/x",
        {
            "kind": "pattern",
            "role": "kick",
            "source": [{"benchmark": "B", "variant": "v", "score": "s", "stars": 9}],
            "body": {"grid": "x"},
        },
        "stars are a whole number from 0 to 5",
    ),
]


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.parametrize(("part_id", "raw", "said"), BROKEN)
def test_a_broken_part_says_what_is_wrong(part_id: str, raw: dict[str, object], said: str) -> None:
    with pytest.raises(PartError, match=re.escape(said)):
        registry.parse(part_id, raw)


@pytest.mark.req("REQ-PRT-01")
def test_a_broken_part_is_reported_and_the_rest_still_load(tmp_path: Path) -> None:
    root = write_parts(tmp_path, {**PARTS, "pattern/kick/broken": 'kind = "pattern"\n'})
    found = registry.discover(root=root)
    assert list(found.parts) == sorted(PARTS)
    assert "broken.toml" in found.problems[0]


@pytest.mark.req("REQ-PRT-02")
@pytest.mark.parametrize("part_id", sorted(PARTS))
def test_each_kind_of_part_loads_into_a_score(tmp_path: Path, part_id: str) -> None:
    part = registry.discover(root=write_parts(tmp_path)).parts[part_id]
    loaded = scores.score_of(part)
    assert loaded.bpm == part.bpm
    assert {v.name for v in loaded.voices} == set(part.roles())
    assert score.events(loaded, chance=False)  # it plays


@pytest.mark.req("REQ-PRT-02")
def test_a_part_plays_its_body_as_written(tmp_path: Path) -> None:
    found = registry.discover(root=write_parts(tmp_path)).parts
    bass = scores.score_of(found["pattern/bass/rolling"]).voice("bass")
    assert bass.melodic and bass.notes[0] == "C2" and bass.length == 32
    kick = scores.score_of(found["sound/kick/909"]).voice("kick")
    assert (kick.sound.synth, dict(kick.params)) == ("mph_kick909", {"decay": 0.4})
    acid = scores.score_of(found["sound/bass/acid"]).voice("bass")
    assert acid.melodic  # a pitched sound gets notes to play
    mixed = scores.score_of(found["mix/detroit-techno/ducked"])
    assert mixed.sidechain is not None and mixed.sidechain.targets == ("bass",)
    assert mixed.voice("bass").strip is not None and mixed.master is not None
    form = scores.score_of(found["form/detroit-techno/short"])
    assert form.bars == 12 and [s.name for s in form.sections] == ["Intro", "Groove"]


@pytest.mark.req("REQ-PRT-02")
@pytest.mark.req("REQ-MIX-07")
def test_a_pattern_that_throws_has_an_effect_to_throw_to(tmp_path: Path) -> None:
    text = PARTS["pattern/kick/four-floor"]
    thrown = f'{text}throws = {{ echo = ". . . . . . . . X . . . . . . ." }}\n'
    found = registry.discover(root=write_parts(tmp_path, {"pattern/kick/four-floor": thrown}))
    played = scores.score_of(found.parts["pattern/kick/four-floor"])
    assert [s.name for s in played.sends] == ["echo"]
    strip = played.voice("kick").strip
    assert strip is not None and [lane.target for lane in strip.lanes] == ["echo"]


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.req("REQ-PRT-02")
def test_a_recordings_part_says_whose_it_is_and_plays_as_it_can(tmp_path: Path) -> None:
    text = """kind = "sound"
role = "break"
made = "written by hand for the tests"
licence = "cc-by"
credit = "A break by somebody, https://freesound.org/s/7/"
lasts = 10.6

[body.sound]
role = "break"
hash = "{}"
from = "freesound 7"
bpm = 90.02
why = "a live kit"
"""
    root = write_parts(tmp_path, {"sound/break/live": text.format("ab" * 32)})
    part = registry.discover(root=root).parts["sound/break/live"]
    assert (part.licence, part.credit) == (
        "cc-by",
        "A break by somebody, https://freesound.org/s/7/",
    )
    assert write.text(part).count("credit = ") == 1
    again = registry.parse(part.id, tomllib.loads(write.text(part)))
    assert (again.licence, again.credit, again.body) == (part.licence, part.credit, part.body)
    assert again.lasts == part.lasts == 10.6
    # A break that says its own tempo is one a score chops.
    assert scores.score_of(part).voice("break").slices == (1, 2, 3, 4, 5, 6, 7, 8)


TURNING = """kind = "mix"
styles = { acid-house = 1 }
made = "written by hand for the tests"
form = "form/acid-house/long"

[[source]]
benchmark = "BM-DEMO-00"
variant = "supercollider"
score = "0123456789abcdef"
stars = 5

[body.voices.acid]
synth = "mph_acid"

[body.voices.acid.mix]
highpass = 60

[body.voices.acid.knobs]
cutoff = [[1, 300], [5, 1800]]

[body.voices.shaker]
synth = "mph_shaker"
knobs = { decay = [[1, 0.03], [5, 0.08]] }
"""


@pytest.mark.req("REQ-PRT-01")
@pytest.mark.req("REQ-PRT-02")
def test_a_mix_may_turn_a_synths_knobs_over_a_form_it_names(tmp_path: Path) -> None:
    root = write_parts(tmp_path, {"mix/acid-house/moving": TURNING})
    found = registry.discover(root=root)
    assert found.problems == ()
    part = found.parts["mix/acid-house/moving"]
    assert part.form == "form/acid-house/long"
    assert part.made and part.stars == 5  # made, and then played in a take that passed
    again = registry.parse(part.id, tomllib.loads(write.text(part)))
    assert (again.form, again.made, again.sources, again.body) == (
        part.form,
        part.made,
        part.sources,
        part.body,
    )
    played = scores.score_of(part)
    acid, shaker = played.voice("acid"), played.voice("shaker")
    assert (acid.sound.synth, acid.melodic) == ("mph_acid", True)
    assert (shaker.sound.synth, shaker.melodic) == ("mph_shaker", False)
    assert [lane.target for lane in (*acid.knobs, *shaker.knobs)] == ["cutoff", "decay"]


@pytest.mark.req("REQ-PRT-01")
def test_every_recording_among_the_repos_parts_is_free_and_credited() -> None:
    """The repo is public, and so is what is made of its parts (REQ-CAT-07)."""
    found = [p for p in registry.discover().of("sound") if p.licence]
    assert len(found) >= 6
    for part in found:
        source, remote_id = str(part.body["sound"]["from"]).split(" ")
        assert part.licence in CLEAR and source == "freesound", part.id
        page = part.credit.rpartition(" ")[2]  # /s/ID/, or /people/NAME/sounds/ID/
        assert page.startswith("https://freesound.org/") and page.endswith(f"/{remote_id}/"), page


@pytest.mark.req("REQ-ASM-22")
def test_every_recording_of_a_background_says_how_long_it_is() -> None:
    """So that a pattern can go on in it from stroke to stroke."""
    found = [p for p in registry.discover().of("sound") if p.role in BACKGROUNDS]
    recorded = [p for p in found if "hash" in p.body["sound"]]
    assert len(recorded) >= 5
    for part in recorded:
        assert part.lasts > part.body["sound"]["start"] + part.body["seconds"], part.id


@pytest.mark.req("REQ-PRT-02")
def test_a_part_that_wont_play_is_refused(tmp_path: Path) -> None:
    bad = PARTS["pattern/kick/four-floor"].replace('grid = "X . . .', 'grid = "Q . . .')
    part = registry.discover(root=write_parts(tmp_path, {"pattern/kick/four-floor": bad}))
    with pytest.raises(PartError, match="doesn't load into a score"):
        scores.score_of(part.parts["pattern/kick/four-floor"])


@pytest.mark.req("REQ-PRT-02")
def test_every_part_in_the_repo_loads_into_a_score() -> None:
    found = registry.discover()
    assert found.problems == ()
    for part in found.parts.values():
        scores.score_of(part)


@pytest.mark.req("REQ-PRT-03")
def test_no_two_parts_in_the_repo_are_one() -> None:
    """A take would be given to either, and a seed would draw one of them twice as often."""
    same = defaultdict(list)
    for part in registry.discover().parts.values():
        same[part.digest].append(part.id)
    assert [ids for ids in same.values() if len(ids) > 1] == []
