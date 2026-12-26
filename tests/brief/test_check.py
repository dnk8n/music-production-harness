"""Briefs and their check (spec/components/briefs.md: REQ-BRF-01, REQ-BRF-03)."""

from __future__ import annotations

import argparse
import json
import socket
import tomllib
from pathlib import Path

import pytest

from mph import cli, config
from mph.bench import projects
from mph.brief import brief, check
from mph.brief import commands as brief_commands
from mph.brief.brief import BriefError
from mph.catalogue import db
from mph.components import Context
from mph.parts import registry
from mph.platform_info import Host
from tests.fakes import FakeRunner
from tests.parts.samples import PARTS, write_parts

HASH = "cd" * 32
SC_ON_PATH = {"sclang": "/usr/bin/sclang", "scsynth": "/usr/bin/scsynth"}


def write_brief(root: Path, project_id: str, text: str) -> Path:
    folder = root / project_id
    folder.mkdir(parents=True)
    (folder / projects.PROJECT_FILE).write_text(f'name = "{project_id}"\n')
    (folder / projects.BRIEF_FILE).write_text(text)
    return folder


def checked(
    tmp_path: Path, text: str, *, sounds: set[str] | None = None, engines: set[str] | None = None
) -> check.Checked:
    folder = write_brief(tmp_path / "projects", "night-drive", text)
    parts = registry.discover(root=write_parts(tmp_path / "parts"))
    return check.check(
        brief.load(folder),
        parts,
        has_sound=None if sounds is None else sounds.__contains__,
        installed=({"supercollider"} if engines is None else engines).__contains__,
    )


# --- a brief is a file in its project's folder (REQ-BRF-01) ------------------------------


@pytest.mark.req("REQ-BRF-01")
def test_a_two_line_brief_makes_a_track_with_mphs_defaults(tmp_path: Path) -> None:
    folder = write_brief(
        tmp_path, "love-train-remix", "level = 1\nstyles = { house = 3, techno = 1 }\n"
    )
    found = brief.load(folder)
    assert (found.project, found.level, found.name, found.code) == (
        "love-train-remix",
        1,
        "love-train-remix",
        "LTR",
    )
    assert found.styles == {"house": 0.75, "techno": 0.25}  # scaled to sum to 1
    assert (found.seed, found.sounds, found.engines, found.master, found.played) == (
        1,
        "synth",
        ("supercollider",),
        "club",
        True,
    )
    assert (found.bpm, found.key, found.form, found.length, found.block) == (None,) * 5


@pytest.mark.req("REQ-BRF-01")
def test_a_brief_reads_pins_tags_and_knobs_by_role_and_section(tmp_path: Path) -> None:
    text = """level = 2
styles = { house = 1 }
bpm = [124, 130]
form = "form/house/dj-tool"
[parts]
bass = "pattern/bass/rolling"
drop.lead = ["pattern/lead/riff", "sound/lead/acid"]
[tags]
bass = ["rolling", "dark"]
drop.lead = ["squelchy"]
[knobs]
bass = { cutoff = 400 }
drop.lead = { drive = [0.5, 1], cutoff = [[1, 300], [4.5, 900]] }
"""
    found = brief.load(write_brief(tmp_path, "pins", text))
    assert found.bpm == (124.0, 130.0) and found.form_part == "form/house/dj-tool"
    assert found.parts == {
        "bass": ("pattern/bass/rolling",),
        "drop.lead": ("pattern/lead/riff", "sound/lead/acid"),
    }
    assert found.tags == {"bass": ("rolling", "dark"), "drop.lead": ("squelchy",)}
    assert found.knobs == {
        "bass": {"cutoff": 400.0},
        "drop.lead": {"drive": (0.5, 1.0), "cutoff": ((1.0, 300.0), (4.5, 900.0))},
    }


@pytest.mark.req("REQ-BRF-01")
def test_a_brief_that_breaks_the_schema_says_where(tmp_path: Path) -> None:
    folder = write_brief(tmp_path, "bad", "level = 9\n")
    with pytest.raises(BriefError, match=r"brief\.toml: level: must be one of 1, 2, 3"):
        brief.load(folder)
    with pytest.raises(BriefError, match="has no brief"):
        brief.load(tmp_path)


@pytest.mark.req("REQ-BRF-01")
@pytest.mark.parametrize(
    ("project_id", "code"), [("drums", "DRUMS"), ("a-b-c-d-e-f-g", "ABCDEF"), ("x", "BRX")]
)
def test_a_briefs_code_is_made_from_its_projects_id(project_id: str, code: str) -> None:
    assert brief.code_of(project_id) == code


def cfg_with(tmp_path: Path, **extra: object) -> config.Config:
    raw = config.deep_merge(
        config.defaults(), {"paths": {"data_dir": str(tmp_path / "data")}, **extra}
    )
    return config.parse(raw)


def args(*argv: str) -> argparse.Namespace:
    return cli.build_parser().parse_args(["brief", *argv])


def context(tmp_path: Path, on_path: dict[str, str] | None = None) -> Context:
    home = tmp_path / "home"
    home.mkdir(exist_ok=True)
    return Context(
        FakeRunner(on_path=dict(SC_ON_PATH if on_path is None else on_path)),
        Host("Linux", "x86_64", home, ()),
    )


@pytest.mark.req("REQ-BRF-01")
def test_brief_new_makes_a_folder_for_its_project(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    mine = tmp_path / "mine"
    (mine / "night-drive").mkdir(parents=True)  # an empty folder may be there already
    cfg = cfg_with(tmp_path, projects={"folders": [str(mine)]})
    ctx = context(tmp_path)
    made = args(
        "new", "night-drive", "--style", "detroit-techno=0.6", "--style", "jersey-garage=0.4"
    )
    assert brief_commands.dispatch(made, cfg, ctx) == 0
    found = brief.load(mine / "night-drive")
    assert found.styles == {"detroit-techno": 0.6, "jersey-garage": 0.4} and found.level == 1
    assert projects.read(mine / "night-drive", example=False).problem == ""
    assert "mph brief check night-drive" in capsys.readouterr().out
    assert brief_commands.dispatch(made, cfg, ctx) == 2  # now it has something in it
    assert "already there" in capsys.readouterr().err
    assert brief_commands.dispatch(args("new", "Night Drive", "--style", "house"), cfg, ctx) == 2
    assert brief_commands.dispatch(args("new", "no-style"), cfg, ctx) == 2
    assert "needs styles or a source" in capsys.readouterr().err
    nowhere = cfg_with(tmp_path)
    assert brief_commands.dispatch(args("new", "x-y", "--style", "house"), nowhere, ctx) == 2
    assert "[projects].folders" in capsys.readouterr().err


# --- check a brief (REQ-BRF-03) ----------------------------------------------------------


@pytest.mark.req("REQ-BRF-03")
def test_a_brief_the_parts_can_supply_has_no_gaps(tmp_path: Path) -> None:
    found = checked(tmp_path, "level = 1\nstyles = { detroit-techno = 1 }\n")
    assert found.gaps == ()
    assert found.forms == ("form/detroit-techno/short",)
    assert found.roles == ("bass", "kick")
    assert not found.blocked


@pytest.mark.req("REQ-BRF-03")
def test_each_gap_says_what_would_fill_it(tmp_path: Path) -> None:
    text = """level = 1
styles = { detroit-techno = 1, jersey-garage = 1 }
engines = ["supercollider", "renoise"]
[parts]
clap = "pattern/clap/two-and-four"
"""
    found = checked(tmp_path, text)
    said = {g.what: g for g in found.gaps}
    assert set(said) == {
        "the part pinned for clap, pattern/clap/two-and-four, doesn't exist",
        "no part fits the style jersey-garage",
        "no pattern for clap in 4/4",
        "no sound for clap synthesised",
        "renoise isn't installed",
    }
    assert all(g.fill for g in found.gaps)
    assert "mph parts backfill" in said["no part fits the style jersey-garage"].fill
    # at level 1 nobody makes a part, so each says what happens instead
    assert {what: g.fill.rpartition("at level 1 ")[2] for what, g in said.items()} == {
        **{what: g.fill for what, g in said.items()},
        "no part fits the style jersey-garage": "the nearest part it has stands in",
        "no pattern for clap in 4/4": "clap is left out",
        "no sound for clap synthesised": "clap is left out",
    }
    assert [g.what for g in found.gaps if g.blocking] == [
        "the part pinned for clap, pattern/clap/two-and-four, doesn't exist"
    ]
    assert found.blocked


@pytest.mark.req("REQ-BRF-03")
def test_the_brief_says_who_makes_a_missing_part_at_its_level(tmp_path: Path) -> None:
    found = checked(tmp_path, "level = 3\nstyles = { jersey-garage = 1 }\n")
    assert [g.what for g in found.gaps] == [
        "no part fits the style jersey-garage",
        "no form fits jersey-garage",
        "no mix fits jersey-garage",
    ]
    assert all("Claude makes it" in g.fill for g in found.gaps)
    assert not found.blocked  # a stand-in plays, or a form is written out


@pytest.mark.req("REQ-BRF-03")
def test_a_pin_for_another_role_or_kind_blocks(tmp_path: Path) -> None:
    text = """level = 1
styles = { detroit-techno = 1 }
form = "form/detroit-techno/short"
[parts]
kick = "pattern/bass/rolling"
mix = "mix/detroit-techno/ducked"
bass = "mix/detroit-techno/ducked"
"""
    found = checked(tmp_path, text)
    assert [g.what for g in found.gaps if g.blocking] == [
        "the part pinned for bass, mix/detroit-techno/ducked, is a mix, so it is pinned as mix",
        "the part pinned for kick, pattern/bass/rolling, is a pattern for bass, not kick",
    ]


@pytest.mark.req("REQ-BRF-03")
@pytest.mark.req("REQ-ASM-12")
def test_a_drums_pattern_may_be_pinned_to_a_bass_line(tmp_path: Path) -> None:
    """As the rhythm it plays in: its notes, and its sound, still come from its own."""
    text = "level = 1\nstyles = { detroit-techno = 1 }\n[parts]\n"
    found = checked(tmp_path, f'{text}bass = "pattern/kick/four-floor"\n')
    assert found.gaps == ()
    sound = checked(tmp_path / "sound", f'{text}bass = "sound/kick/909"\n')
    assert [g.what for g in sound.gaps if g.blocking] == [
        "the part pinned for bass, sound/kick/909, is a sound for kick, not bass"
    ]


@pytest.mark.req("REQ-BRF-03")
def test_a_role_may_pin_its_pattern_and_its_sound_but_one_of_each(tmp_path: Path) -> None:
    text = "level = 1\nstyles = { detroit-techno = 1 }\n[parts]\n"
    both = '["pattern/bass/rolling", "sound/bass/acid"]'
    assert checked(tmp_path / "both", f"{text}bass = {both}\n").gaps == ()
    rhythm = '["pattern/bass/rolling", "pattern/kick/four-floor", "sound/bass/acid"]'
    assert checked(tmp_path / "rhythm", f"{text}bass = {rhythm}\n").gaps == ()
    twice = '["pattern/kick/four-floor", "pattern/kick/four-floor", "sound/kick/808"]'
    found = checked(tmp_path / "twice", f"{text}groove.kick = {twice}\n")
    assert [(g.what, g.fill) for g in found.gaps if g.blocking][:1] == [
        ("the brief pins more than one pattern for groove.kick", "one pattern for groove.kick")
    ]
    assert "sound/kick/808, doesn't exist" in found.gaps[1].what and found.blocked


@pytest.mark.req("REQ-BRF-03")
def test_the_brief_sounds_rule_which_sounds_count(tmp_path: Path) -> None:
    found = checked(tmp_path, 'level = 1\nstyles = { detroit-techno = 1 }\nsounds = "library"\n')
    assert [g.what for g in found.gaps] == [
        "no sound for bass from the catalogue (it has 1 the brief's sounds rule out)",
        "no sound for kick from the catalogue (it has 1 the brief's sounds rule out)",
    ]
    assert all(g.fill.endswith("at level 1 mph's own synth stands in") for g in found.gaps)


@pytest.mark.req("REQ-BRF-03")
def test_a_written_out_form_asks_for_its_roles_and_no_form_part(tmp_path: Path) -> None:
    text = 'level = 1\nstyles = {{ jersey-garage = 1 }}\nform = ["intro 16: kick", "{}"]\n'
    found = checked(tmp_path / "a", text.format("groove 32: kick bass"))
    assert [g.what for g in found.gaps] == [
        "no part fits the style jersey-garage",
        "no mix fits jersey-garage",
        "no bass pattern and no sound fits jersey-garage",
        "no kick pattern and no sound fits jersey-garage",
    ]
    assert found.roles == ("bass", "kick")
    # a section that names no roles plays a drum and bass groove
    groove = checked(tmp_path / "b", text.format("groove 32"))
    assert groove.roles == ("bass", "chh", "clap", "kick", "ohh")
    assert "no pattern for ohh in 4/4" in [g.what for g in groove.gaps]


@pytest.mark.req("REQ-BRF-03")
@pytest.mark.req("REQ-ASM-17")
def test_only_a_form_that_a_seed_would_draw_asks_for_its_roles(tmp_path: Path) -> None:
    sections = '[body]\nsections = [{ name = "A", bars = [1, 32], play = ["kick", "sax", "vox"] }]'
    longer = PARTS["form/detroit-techno/short"].partition("[body]")[0] + sections
    short, parts = "form/detroit-techno/short", {**PARTS, "form/detroit-techno/cast": longer}
    known = registry.discover(root=write_parts(tmp_path / "parts", parts))

    def found(text: str, *, without: str = "") -> check.Checked:
        left = registry.Registry({i: p for i, p in known.parts.items() if i != without})
        asked = brief.parse(
            "x", tomllib.loads(f"level = 1\nstyles = {{ detroit-techno = 1 }}{text}")
        )
        return check.check(asked, left, has_sound=None, installed=lambda _: True)

    assert (found("").forms, found("").gaps) == ((short,), ())
    for asks in (found('\nform = "form/detroit-techno/cast"'), found("", without=short)):
        assert asks.forms == ("form/detroit-techno/cast",)
        assert [g.what for g in asks.gaps if g.what.startswith("no pattern")] == [
            "no pattern for sax in 4/4",
            "no pattern for vox in 4/4",
        ]


@pytest.mark.req("REQ-BRF-03")
def test_a_role_whose_parts_are_all_for_other_styles_is_a_gap(tmp_path: Path) -> None:
    """For a genre mph doesn't know, the check lists all there is to make."""
    text = 'level = 3\nstyles = { house = 1 }\nform = ["groove 32: kick bass"]\n'
    found = checked(tmp_path / "a", text)
    assert [(g.what, g.fill.partition(":")[0]) for g in found.gaps if "bass" in g.what] == [
        ("no bass pattern and no sound fits house", "a pattern and a sound part for bass")
    ]
    assert not [g for g in found.gaps if "kick" in g.what and "pattern" in g.what]
    pinned = checked(tmp_path / "b", f'{text}[parts]\nbass = "pattern/bass/rolling"\n')
    assert [g.what for g in pinned.gaps if "bass" in g.what] == ["no bass sound fits house"]
    both = "styles = { house = 0.9, detroit-techno = 0.1 }"
    some = checked(tmp_path / "c", text.replace("styles = { house = 1 }", both))
    assert not [g for g in some.gaps if "bass" in g.what]  # they fit a tenth of it


@pytest.mark.req("REQ-BRF-03")
def test_a_tag_no_part_of_its_role_carries_is_a_gap(tmp_path: Path) -> None:
    text = """level = 2
styles = { detroit-techno = 1 }
[tags]
kick = ["mechanical", "sloppy"]
bass = ["four-to-the-floor"]
mix = ["gentle"]
"""
    found = checked(tmp_path, text)
    assert [g.what for g in found.gaps] == [
        "no bass part carries the tag four-to-the-floor",  # a kick's
        "no kick part carries the tag sloppy",
        "no mix part carries the tag gentle",
    ]
    assert "a kick part tagged sloppy" in found.gaps[1].fill and not found.blocked
    alone = checked(tmp_path / "alone", text.replace("level = 2", "level = 1"))
    assert alone.gaps[1].fill.endswith("at level 1 the part is chosen without it")


@pytest.mark.req("REQ-BRF-03")
def test_a_source_the_catalogue_hasnt_got_blocks(tmp_path: Path) -> None:
    text = f'level = 3\nsource = {{ hash = "{HASH}" }}\nform = ["intro 16: kick bass"]\n'
    assert checked(tmp_path / "a", text, sounds={HASH}).gaps == ()
    missing = checked(tmp_path / "b", text, sounds=set())
    assert [g.what for g in missing.gaps] == [f"the catalogue hasn't got the song {HASH[:12]}"]
    assert missing.blocked
    no_catalogue = checked(tmp_path / "c", text, sounds=None)
    assert "no catalogue yet" in no_catalogue.gaps[0].what and no_catalogue.blocked


@pytest.mark.req("REQ-BRF-03")
def test_no_engine_installed_or_no_parts_at_all_blocks(tmp_path: Path) -> None:
    found = checked(tmp_path / "a", "level = 1\nstyles = { detroit-techno = 1 }\n", engines=set())
    assert [(g.what, g.blocking) for g in found.gaps] == [("supercollider isn't installed", True)]
    folder = write_brief(tmp_path / "b", "empty", "level = 1\nstyles = { house = 1 }\n")
    bare = check.check(
        brief.load(folder), registry.Registry({}), has_sound=None, installed=lambda _: True
    )
    assert bare.gaps[0].what == "there isn't a single pattern to play" and bare.blocked


@pytest.mark.req("REQ-BRF-03")
def test_check_calls_no_network_and_writes_nothing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mine = tmp_path / "mine"
    write_brief(mine, "night-drive", "level = 1\nstyles = { detroit-techno = 1, house = 1 }\n")
    parts = write_parts(tmp_path / "parts")
    cfg = cfg_with(tmp_path, projects={"examples": False, "folders": [str(mine)]})

    def no_network(*_: object, **__: object) -> None:
        raise AssertionError("brief check reached for the network")

    monkeypatch.setattr(socket, "socket", no_network)
    monkeypatch.setattr(socket, "create_connection", no_network)
    monkeypatch.setattr(registry, "ROOT", parts)
    ctx = context(tmp_path)
    before = sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*"))
    assert brief_commands.dispatch(args("check"), cfg, ctx) == 0
    out = capsys.readouterr().out
    assert "night-drive: level 1, detroit-techno 50%, house 50%" in out
    assert "✓ the parts can supply everything" in out
    assert sorted((p, p.stat().st_mtime_ns) for p in tmp_path.rglob("*")) == before


@pytest.mark.req("REQ-BRF-03")
@pytest.mark.req("REQ-CLI-03")
def test_check_exits_1_only_when_a_brief_cant_be_assembled(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    mine = tmp_path / "mine"
    write_brief(mine, "gaps", "level = 1\nstyles = { jersey-garage = 1 }\n")
    write_brief(
        mine, "blocked", 'level = 1\nstyles = { house = 1 }\n[parts]\nkick = "pattern/kick/none"\n'
    )
    write_brief(mine, "broken", "level = 0\n")
    monkeypatch.setattr(registry, "ROOT", write_parts(tmp_path / "parts"))
    cfg = cfg_with(tmp_path, projects={"examples": False, "folders": [str(mine)]})
    ctx = context(tmp_path)
    assert brief_commands.dispatch(args("check", "gaps"), cfg, ctx) == 0
    assert "! no part fits the style jersey-garage" in capsys.readouterr().out
    assert brief_commands.dispatch(args("check", "blocked", "--json"), cfg, ctx) == 1
    shown = json.loads(capsys.readouterr().out)
    assert shown["briefs"][0]["blocked"] is True
    assert brief_commands.dispatch(args("check", "broken"), cfg, ctx) == 2
    assert "level: must be one of" in capsys.readouterr().err
    assert brief_commands.dispatch(args("check", "nowhere"), cfg, ctx) == 2
    no_sc = context(tmp_path, on_path={})
    assert brief_commands.dispatch(args("check", "gaps"), cfg, no_sc) == 1
    assert "✗ supercollider isn't installed" in capsys.readouterr().out


@pytest.mark.req("REQ-BRF-03")
def test_check_reads_the_catalogue_only_to_find_a_source(tmp_path: Path) -> None:
    cfg = cfg_with(tmp_path)
    assert brief_commands._catalogue(cfg) is None
    cfg.data_dir.mkdir(parents=True)
    conn = db.connect(cfg.data_dir / db.FILENAME)
    conn.execute("INSERT INTO asset (hash, bytes, origin) VALUES (?, 1, 'source')", (HASH,))
    conn.commit()
    conn.close()
    has = brief_commands._catalogue(cfg)
    assert has is not None and has(HASH) and not has("ef" * 32)
