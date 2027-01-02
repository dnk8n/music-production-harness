"""A finished track handed over by ``mph deliver`` (spec/components/mastering.md: REQ-MST-02,
REQ-MST-12, REQ-MST-13)."""

from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
import soundfile

from mph import aiff, cli, config
from mph.bench import commands, delivery, handover, projects
from mph.bench.contents import Choice
from mph.proc import Result
from tests.bench.test_mix import MIXED
from tests.bench.test_render import cfg_for, runner
from tests.bench.test_trials import passes
from tests.fakes import FakeRunner
from tests.test_aiff import by_mutagen, frame_header

ID = "BM-MIX"
MASTER = """
[master]
mono_below = 120
maximizer = { boost = 11, ceiling = -1.2 }
loudness = -9
true_peak = -0.3
settle = true
"""
RELEASE = """
[release]
artist = "The Whole Project"
album = "One for the road"

[release.BM-MIX]
title = "Night bus"
key = "C# minor"
"""
Deliver = Callable[..., int]


@pytest.fixture
def music(tmp_path: Path) -> Path:
    """A folder of the user's own projects, with one mastered track in it."""
    folder = tmp_path / "music" / "night-bus"
    folder.mkdir(parents=True)
    write(folder, RELEASE)
    (folder / f"{ID}.toml").write_text(MIXED.format(master=MASTER))
    projects.use(projects.Settings(examples=False, folders=(folder.parent,)))
    return folder


def write(folder: Path, release: str) -> None:
    (folder / "project.toml").write_text(f'name = "Night bus"\n{release}')


def deliver(
    tmp_path: Path, *argv: str, fake: FakeRunner | None = None, cfg: config.Config | None = None
) -> int:
    args = cli.build_parser().parse_args(["deliver", *argv, "--to", str(tmp_path / "out")])
    return handover.dispatch(args, cfg or cfg_for(tmp_path), fake or runner(), tmp_path)


def saved(tmp_path: Path) -> Path:
    """The one folder that was saved."""
    (found,) = (tmp_path / "out").iterdir()
    return found


@pytest.mark.req("REQ-MST-02")
@pytest.mark.req("REQ-MST-12")
def test_a_track_is_rendered_checked_tagged_and_saved_with_all_that_made_it(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert deliver(tmp_path, ID) == 0
    folder = saved(tmp_path)
    assert folder.name == f"{ID} A mixed test (in SuperCollider)"
    here = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.is_file()}
    file = "Night bus (Club master).aiff"
    assert {file, "README.md", "report.json", "master.wav", "project/project.toml"} <= here
    assert f"{ID}.aiff" not in here  # the finished file is in its place
    assert not (folder / "stems").exists()  # nobody asked for them
    report = json.loads((folder / "report.json").read_text())
    assert report["trial"] and report["passed"]
    found = by_mutagen(folder / file).tags
    said = {name: str(found.getall(name)[0]) for name in ("TIT2", "TPE1", "TALB", "TKEY", "TBPM")}
    assert said == {
        "TIT2": "Night bus (Club master)",
        "TPE1": "The Whole Project",
        "TALB": "One for the road",
        "TKEY": "C#m",
        "TBPM": "120",
    }
    assert str(found.getall("TDRC")[0]) == report["rendered_at"][:4]  # as 2.4 names TYER
    assert report["score_hash"] in str(found.getall("COMM")[0])
    rendered = tmp_path / "data" / "renders" / ID / report["score_hash"] / f"{ID}.aiff"
    assert aiff.sound_hash(folder / file) == aiff.sound_hash(rendered)
    assert aiff.tag_of(rendered) is None  # the render itself is left as it was
    readme = (folder / "README.md").read_text()
    line = "the finished track: Night bus (Club master) by The Whole Project, tagged for a DJ's"
    assert f"| `{file}` | {line} player |" in readme and f"`{ID}.aiff`" not in readme
    checked = "every check passed (those that its master can answer: no part was rendered alone)"
    assert checked in readme and "trial" not in readme
    out = capsys.readouterr().out
    assert "Night bus (Club master)" in out and "([release.BM-MIX] in its project)" in out
    assert "nobody has said its genre, artwork" in out
    assert "✓ every CDJ since the first CDJ-2000 can play it" in out
    assert "the render's own samples, checked from its master alone\n" in out


@pytest.mark.req("REQ-MST-02")
def test_a_new_title_needs_no_render_and_takes_the_old_files_place(
    tmp_path: Path, music: Path
) -> None:
    assert deliver(tmp_path, ID) == 0
    folder = saved(tmp_path)
    (folder / "mine.aiff").write_bytes(b"something else that someone put there")
    write(music, '[release]\ntitle = "Last bus"\nmix = ""\n')
    fake = runner()
    assert deliver(tmp_path, ID, fake=fake) == 0
    assert passes(fake) == 0 and saved(tmp_path) == folder
    files = sorted(p.name for p in folder.glob("*.aiff"))
    assert files == ["Last bus.aiff", "mine.aiff"]
    assert "Last bus" in (folder / "README.md").read_text()
    assert not by_mutagen(folder / "Last bus.aiff").tags.getall("TPE1")  # nobody said, so nor do we


@pytest.mark.req("REQ-MST-02")
@pytest.mark.req("REQ-BEN-26")
def test_a_take_renders_again_only_for_what_isnt_there(tmp_path: Path, music: Path) -> None:
    def passes_for(*argv: str) -> int:
        """How often SuperCollider ran for one more delivery."""
        fake = runner()
        assert deliver(tmp_path, ID, *argv, fake=fake) == 0
        return passes(fake)

    cfg = cfg_for(tmp_path)
    args = cli.build_parser().parse_args(["bench", "render", ID])
    assert commands.dispatch(args, cfg, runner(), tmp_path) == 0  # a trial,
    assert passes_for() == 0  # which will do,
    assert passes_for("--stems") > 3  # but for its stems
    done = delivery.last_delivery(cfg.data_dir, ID)
    assert done is not None and done.sound.endswith(", the render's own samples")
    assert (Path(done.path).parent / "stems" / "kick.wav").is_file()
    assert (passes_for(), passes_for("--stems")) == (0, 0)
    (render,) = (cfg.data_dir / "renders" / ID).iterdir()
    (render / "stems" / "kick.wav").unlink()  # as `mph prune` might leave it
    assert passes_for() == 0 and passes_for("--stems") > 3
    (render / f"{ID}.aiff").unlink()
    assert passes_for() > 0 and not (render / "stems").exists()


@pytest.mark.req("REQ-MST-02")
def test_stems_go_with_what_made_a_track(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = runner()
    (tmp_path / "mine.wav").write_bytes(b"a version of my own")
    for rest in (["--audio-only"], ["--own", str(tmp_path / "mine.wav")]):
        assert deliver(tmp_path, ID, "--stems", *rest, fake=fake) == 2
        assert "not --audio-only or --own" in capsys.readouterr().err
    assert passes(fake) == 0


@pytest.mark.req("REQ-MST-02")
def test_a_take_that_fails_a_check_stays_here(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    loud = MASTER.replace("loudness = -9", "loudness = -1").replace("settle = true\n", "")
    (music / f"{ID}.toml").write_text(MIXED.format(master=loud))
    assert deliver(tmp_path, ID) == 1
    said = capsys.readouterr().err
    assert "not delivered: it fails 1 of its checks: integrated loudness as delivered" in said
    assert not (tmp_path / "out").exists()


@pytest.mark.req("REQ-MST-02")
def test_a_take_that_doesnt_render_says_why_in_the_same_breath(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """Booth shows what the command says last of the release, and no more (REQ-APP-26)."""
    assert deliver(tmp_path, ID, fake=FakeRunner()) == 1  # with no SuperCollider here
    said = capsys.readouterr().err
    why = "SuperCollider isn't installed: run `mph install supercollider`"
    assert f"not delivered: {ID} [supercollider] didn't render: {why}" in said


@pytest.mark.req("REQ-MST-02")
def test_only_a_mastered_track_is_handed_over(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    plain = MIXED.format(master="").replace("BM-MIX", "BM-PLAIN")
    (music / "BM-PLAIN.toml").write_text(plain)
    block = f'id = "BM-BLOCK"\nexcerpt = {{ of = "{ID}", bars = [1, 2] }}\n'
    (music / "BM-BLOCK.toml").write_text(block)
    kick = '[voices.kick]\ngrid = "X . . . X . . . X . . . X . . ."\nsound = { role = "kick" }\n'
    plain_master = MASTER.replace("mono_below = 120\n", "").replace("settle = true\n", "")
    whole = 'bars = 1\nsections = [{ name = "All", bars = [1, 1], play = ["kick"] }]\n'
    beat = f'id = "BM-BEAT"\ntitle = "Just a beat"\nbpm = 120\n{whole}{kick}{plain_master}'
    (music / "BM-BEAT.toml").write_text(beat)
    fake = runner()
    for asked, said in (
        (["BM-PLAIN"], "BM-PLAIN isn't mastered"),
        (["BM-BLOCK"], "BM-BLOCK is a block of BM-MIX: deliver the whole track"),
        (["BM-NOPE"], "no such benchmark: BM-NOPE"),
        ([ID, "--variant", "nope"], "has no variant 'nope'"),
        (["BM-BEAT", "--variant", "renoise"], "Renoise can't render yet"),
    ):
        assert deliver(tmp_path, *asked, fake=fake) == 2, asked
        assert said in capsys.readouterr().err
    held = config.Source("lib", "local", str(tmp_path / "out"), "private")
    cfg = replace(cfg_for(tmp_path), sources=(held,))
    assert deliver(tmp_path, ID, fake=fake, cfg=cfg) == 2
    assert "which mph never writes to" in capsys.readouterr().err
    assert passes(fake) == 0


@pytest.mark.req("REQ-MST-02")
def test_the_file_alone_goes_beside_whatever_has_its_name(tmp_path: Path, music: Path) -> None:
    (tmp_path / "out").mkdir()
    (tmp_path / "out" / "Night bus (Club master).aiff").write_bytes(b"another take")
    for _ in range(2):  # the second time over its own
        assert deliver(tmp_path, ID, "--audio-only") == 0
    names = sorted(p.name for p in (tmp_path / "out").iterdir())
    assert names == ["Night bus (Club master) 2.aiff", "Night bus (Club master).aiff"]


@pytest.mark.req("REQ-MST-12")
def test_artwork_comes_from_the_project_and_the_rest_from_the_users_config(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    write(music, '[release]\nartwork = "cover.png"\n')
    cfg = replace(cfg_for(tmp_path), release={"artist": "Someone", "artwork": "/no/such.png"})
    fake = runner(ffmpeg=Result(0, data=frame_header()))
    fake.on_path["ffmpeg"] = "/bin/ffmpeg"
    assert deliver(tmp_path, ID, fake=fake, cfg=cfg) == 2 and passes(fake) == 0
    assert f"there's no artwork at {music / 'cover.png'}" in capsys.readouterr().err
    (music / "cover.png").write_bytes(b"an image")
    assert deliver(tmp_path, ID, fake=fake, cfg=cfg) == 0
    (file,) = saved(tmp_path).glob("*.aiff")
    assert file.name == "A mixed test (Club master).aiff"  # the score's own title
    tag = by_mutagen(file).tags
    assert str(tag.getall("TPE1")[0]) == "Someone"
    assert tag.getall("APIC")[0].data == frame_header()
    assert "([release] in your config)" in capsys.readouterr().out


@pytest.mark.req("REQ-MST-13")
def test_a_file_that_old_players_refuse_is_saved_and_said(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path, 96000)
    cfg = replace(cfg, audio=replace(cfg.audio, delivery_sample_rate=96000))
    assert deliver(tmp_path, ID, "--audio-only", cfg=cfg) == delivery.UNSAFE
    assert "✗ it is at 96000 Hz, and they play 44.1 and 48 kHz" in capsys.readouterr().out
    (file,) = (tmp_path / "out").iterdir()
    assert soundfile.info(file).samplerate == 96000


@pytest.mark.req("REQ-MST-12")
def test_a_wav_goes_out_as_it_is(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    cfg = replace(cfg, audio=replace(cfg.audio, delivery_format="wav"))
    assert deliver(tmp_path, ID, "--audio-only", cfg=cfg) == 0
    assert "not tagged: only an AIFF is" in capsys.readouterr().out
    assert [p.name for p in (tmp_path / "out").iterdir()] == ["Night bus (Club master).wav"]
    done = delivery.last_delivery(cfg.data_dir, ID)
    assert done is not None and not done.tagged  # so a page promises nothing of a player


@pytest.mark.req("REQ-MST-13")
def test_any_file_can_be_asked_about(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    assert deliver(tmp_path, ID, "--audio-only") == 0
    (file,) = (tmp_path / "out").iterdir()
    capsys.readouterr()

    def check(path: Path) -> int:
        args = cli.build_parser().parse_args(["deliver", "--check", str(path)])
        return handover.dispatch(args, cfg_for(tmp_path), runner(), tmp_path)

    assert check(file) == 0
    out = capsys.readouterr().out
    assert "48 kHz, 24-bit AIFF, 0:" in out and "no artwork" in out
    assert "title           Night bus (Club master)" in out and "✓ every CDJ" in out
    older = b"ID3" + bytes([2, 0, 0, 0, 0, 0, 0])
    assert check(aiff.tagged(file, tmp_path / "older.aiff", older)) == 0
    assert "a tag in an older form (ID3v2.2)" in capsys.readouterr().out
    assert check(tmp_path / "gone.aiff") == 2
    file.write_bytes(b"RIFF----WAVE")
    assert check(file) == 1 and "isn't a plain AIFF" in capsys.readouterr().out


@pytest.mark.req("REQ-MST-02")
@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-APP-26")
@pytest.mark.parametrize(
    "asked",
    [
        delivery.Asked(ID, "supercollider", Path("/some where")),
        delivery.Asked(
            *(ID, "renoise", Path("/there")),
            zipped=True,
            choice=Choice(True, ("stems/a, b.wav", "samples/a/My loop.wav"), ("--odd name",)),
            agreed="0123456789",
            playlist=True,
        ),
        delivery.Asked(
            ID, "a", Path("/b"), zipped=True, own=Path("/my mix.wav"), project_file=Path("/m.xrns")
        ),
        delivery.Asked(ID, "a", Path("/b"), audio_only=True),
    ],
)
def test_what_is_asked_for_can_be_written_as_a_command(asked: delivery.Asked) -> None:
    args = cli.build_parser().parse_args(delivery.words(asked))
    assert (args.command, args.id) == ("deliver", ID)
    assert delivery.asked_for(args) == asked
