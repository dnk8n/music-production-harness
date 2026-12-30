"""What a finished track is saved with (spec/components/release.md: REQ-REL-01, REQ-REL-02,
REQ-REL-06, REQ-REL-10)."""

from __future__ import annotations

import errno
import io
import json
import resource
import shutil
import zipfile
from collections.abc import Callable, Iterator
from datetime import UTC, datetime
from pathlib import Path

import pytest
import soundfile

from mph import aiff, cli, jpeg
from mph.bench import commands, delivery, releases
from mph.bench.releases import Release
from mph.config import Config
from mph.proc import Result
from tests.bench.test_handover import ID, deliver, music, saved, write
from tests.bench.test_own import file_of, tone
from tests.bench.test_render import cfg_for, runner
from tests.fake_setart import picture_of
from tests.fakes import FakeRunner
from tests.test_aiff import by_mutagen

__all__ = ["music"]  # a mastered track in a project of the user's own

NAME = "Night bus (Club master)"
SONG = "<RenoiseSong><FileName>{}</FileName></RenoiseSong>"  # as Renoise names a sample's file


def with_ffmpeg() -> FakeRunner:
    """One that makes a small cover of any picture."""
    fake = runner(ffmpeg=Result(0, data=picture_of("small")))
    fake.on_path["ffmpeg"] = "/bin/ffmpeg"
    return fake


def unpacked(tmp_path: Path, name: str = f"{NAME}.zip") -> dict[str, bytes]:
    """The zip's files by their names inside its one folder."""
    with zipfile.ZipFile(tmp_path / "out" / name) as whole:
        assert whole.testzip() is None
        names = [Path(info.filename) for info in whole.infolist()]
        assert {path.parts[0] for path in names} == {NAME}
        return {p.relative_to(NAME).as_posix(): whole.read(p.as_posix()) for p in names}


@pytest.mark.req("REQ-REL-01")
@pytest.mark.req("REQ-REL-02")
@pytest.mark.req("REQ-REL-06")
def test_one_zip_holds_the_track_its_page_its_cover_and_all_that_made_it(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    (tmp_path / "art.jpg").write_bytes(picture_of("mine", side=1500))
    said = {
        "about": "The last bus home.",
        "genre": "Electro",
        "credits": "Mixed\nby nobody",
        "artwork": str(tmp_path / "art.jpg"),
    }
    releases.save(cfg.data_dir, ID, Release(said))
    assert deliver(tmp_path, ID, "--zip", "--stems", fake=with_ffmpeg(), cfg=cfg) == 0
    (only,) = (tmp_path / "out").iterdir()  # and nothing half written is left beside it
    assert only.name == f"{NAME}.zip"
    files = unpacked(tmp_path)
    beside = ["README.md", f"{NAME}.aiff", "Bandcamp.md", "Cover.jpg"]
    assert list(files)[:4] == beside
    assert {"report.json", "master.wav", "stems/kick.wav", "project/project.toml"} <= set(files)
    assert f"{ID}.aiff" not in files  # the finished file is in its place
    text = files["Bandcamp.md"].decode()
    assert text.startswith("The last bus home.\n\nElectro, 120 BPM, C# minor, 0:09\n\n")
    assert files["Cover.jpg"] == picture_of("mine", side=1500)  # as it was given
    (tmp_path / "it.aiff").write_bytes(files[f"{NAME}.aiff"])
    assert by_mutagen(tmp_path / "it.aiff").tags.getall("APIC")[0].data == picture_of("small")
    readme = files["README.md"].decode()
    assert f"| `{NAME}.aiff` | the finished track: {NAME} by The Whole Project, tagged" in readme
    page = "to paste into its description there; its tags: Electro; its credits: Mixed by nobody"
    assert f"| `Bandcamp.md` | the text for its Bandcamp page, {page} |" in readme
    assert "| `Cover.jpg` | its cover |" in readme
    out = capsys.readouterr().out
    assert f"delivered {only}" in out and "Bandcamp takes" not in out
    with zipfile.ZipFile(only) as whole:
        small = {info.filename: info.file_size - info.compress_size for info in whole.infolist()}
    assert small[f"{NAME}/master.wav"] > 0 and small[f"{NAME}/Cover.jpg"] == 0


@pytest.mark.req("REQ-REL-01")
def test_a_second_zip_goes_beside_the_first_and_has_no_stems_unless_asked(
    tmp_path: Path, music: Path
) -> None:
    assert deliver(tmp_path, ID, "--zip", "--stems") == 0
    before = (tmp_path / "out" / f"{NAME}.zip").read_bytes()
    assert deliver(tmp_path, ID, "--zip") == 0
    assert (tmp_path / "out" / f"{NAME}.zip").read_bytes() == before
    second = unpacked(tmp_path, f"{NAME} 2.zip")
    assert not [name for name in second if name.startswith("stems/")]
    assert "stems/" not in second["README.md"].decode() and "Cover.jpg" not in second
    assert set(second) < set(unpacked(tmp_path))


@pytest.fixture
def no_file_over() -> Iterator[Callable[[int], None]]:
    """Sets the most bytes that a file can have here, as a drive's format does."""
    before = resource.getrlimit(resource.RLIMIT_FSIZE)
    yield lambda size: resource.setrlimit(resource.RLIMIT_FSIZE, (size, before[1]))
    resource.setrlimit(resource.RLIMIT_FSIZE, before)


@pytest.mark.req("REQ-REL-01")
def test_a_drive_that_takes_no_file_so_big_is_said_and_nothing_half_made_stays(
    tmp_path: Path,
    music: Path,
    capsys: pytest.CaptureFixture[str],
    no_file_over: Callable[[int], None],
) -> None:
    out = tmp_path / "out"
    assert deliver(tmp_path, ID, "--zip", "--stems") == 0
    whole = out / f"{NAME}.zip"
    no_file_over(whole.stat().st_size - 1)
    whole.unlink()
    assert deliver(tmp_path, ID, "--zip", "--stems") == 1
    said = f"not delivered: couldn't save it in {out}: File too large\n"
    assert capsys.readouterr().err.endswith(said)
    assert not list(out.iterdir())
    assert deliver(tmp_path, ID, "--zip") == 0  # a smaller one still fits


@pytest.mark.req("REQ-REL-01")
def test_a_full_drive_leaves_the_file_that_was_there(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch
) -> None:
    assert deliver(tmp_path, ID, "--audio-only") == 0
    before = saved(tmp_path).read_bytes()

    def fills_up(_: Path, to: Path) -> None:
        to.write_bytes(before[:100])
        raise OSError(errno.ENOSPC, "No space left on device")

    monkeypatch.setattr(shutil, "copyfile", fills_up)
    assert deliver(tmp_path, ID, "--audio-only") == 1
    said = f"not delivered: couldn't save it in {tmp_path / 'out'}: No space left on device\n"
    assert capsys.readouterr().err.endswith(said)
    assert saved(tmp_path).read_bytes() == before


@pytest.mark.req("REQ-REL-01")
@pytest.mark.req("REQ-MST-02")
def test_a_folder_that_the_take_is_in_already_is_brought_up_to_date(
    tmp_path: Path, music: Path
) -> None:
    cfg = cfg_for(tmp_path)
    art = {"artwork": str(tmp_path / "art.jpg")}
    (tmp_path / "art.jpg").write_bytes(picture_of("mine", side=1500))
    releases.save(cfg.data_dir, ID, Release(art))
    rendered(tmp_path, cfg, ID, "--stems")
    assert deliver(tmp_path, ID, fake=with_ffmpeg(), cfg=cfg) == 0
    folder = saved(tmp_path)
    assert (folder / "Cover.jpg").is_file() and not (folder / "stems").exists()
    releases.save(cfg.data_dir, ID, Release({"title": "Last bus"}, text="My own words.\n"))
    assert deliver(tmp_path, ID, "--stems", cfg=cfg) == 0 and saved(tmp_path) == folder
    assert (folder / "Bandcamp.md").read_text() == "My own words.\n"
    assert (folder / "stems" / "kick.wav").is_file() and not (folder / "Cover.jpg").exists()
    assert [p.name for p in folder.glob("*.aiff")] == ["Last bus (Club master).aiff"]


@pytest.mark.req("REQ-REL-06")
def test_a_cover_too_small_for_bandcamp_is_said_and_goes_along(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    (music / "small.jpg").write_bytes(picture_of("mine", side=900))
    write(music, '[release]\ntitle = "Night bus"\nartwork = "small.jpg"\n')
    assert deliver(tmp_path, ID, "--zip", fake=with_ffmpeg()) == 0
    said = "its cover is 900 x 900 pixels, and Bandcamp takes 1400 x 1400 or more"
    assert f"! {said}" in capsys.readouterr().out
    assert unpacked(tmp_path)["Cover.jpg"] == picture_of("mine", side=900)


@pytest.mark.req("REQ-REL-01")
def test_what_came_of_it_is_kept_for_booth(tmp_path: Path, music: Path) -> None:
    cfg = cfg_for(tmp_path)
    assert delivery.last_delivery(cfg.data_dir, ID) is None
    releases.save(cfg.data_dir, ID, Release({"tags": "electro, night", "credits": "By nobody"}))
    assert deliver(tmp_path, ID, "--zip", cfg=cfg) == 0
    done = delivery.last_delivery(cfg.data_dir, ID)
    assert done is not None
    assert (done.path, done.title) == (str(tmp_path / "out" / f"{NAME}.zip"), NAME)
    assert f"{done.text}\n".encode() == unpacked(tmp_path)["Bandcamp.md"]
    assert (done.tags, done.credits) == ("electro, night", "By nobody")
    assert done.sound.startswith("48 kHz, 24-bit AIFF, 0:09, ")
    assert (done.tagged, done.unsafe, done.missing) == (True, [], ["genre", "artwork"])
    assert datetime.fromisoformat(done.at).tzinfo is not None


def rendered(tmp_path: Path, cfg: Config, benchmark_id: str = ID, *how: str) -> Path:
    """The take's render folder, as a first listen leaves it, or a render asked for ``how``."""
    args = cli.build_parser().parse_args(["bench", "render", benchmark_id, *how])
    assert commands.dispatch(args, cfg, runner(), tmp_path) == 0
    found = (cfg.data_dir / "renders" / benchmark_id).iterdir()
    return max(found, key=lambda folder: (folder / "report.json").stat().st_mtime_ns)


def said_in(song: bytes) -> str:
    """What a Renoise song says, from its file."""
    with zipfile.ZipFile(io.BytesIO(song)) as inside:
        return inside.read("Song.xml").decode()


@pytest.mark.req("REQ-REL-11")
def test_a_renoise_song_goes_out_without_saying_where_its_samples_were(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    folder = rendered(tmp_path, cfg)
    report = json.loads((folder / "report.json").read_text())
    report["files"]["project"] = f"{ID}.xrns"  # its synths play in Renoise from now on
    (folder / "report.json").write_text(json.dumps(report))
    song, flac = folder / f"{ID}.xrns", "SampleData/Instrument00 (stab)/Sample00 (36).flac"
    with zipfile.ZipFile(song, "w") as whole:
        whole.writestr("Song.xml", SONG.format(f"//File:{folder}/sounds/stab/36.wav"))
        whole.writestr(flac, b"fLaC")
    before = song.read_bytes()
    assert deliver(tmp_path, ID, "--zip", cfg=cfg) == 0
    files = unpacked(tmp_path)
    assert said_in(files[song.name]) == SONG.format("//File:36.wav")
    with zipfile.ZipFile(io.BytesIO(files[song.name])) as sent:
        assert sent.read(flac) == b"fLaC"
    assert "which folders on your computer" not in files["README.md"].decode()
    here = str(tmp_path).encode()
    assert [name for name, data in files.items() if here in data] == []
    assert song.read_bytes() == before  # the render's own stays whole

    song.write_bytes(b"half a song")
    assert deliver(tmp_path, ID, "--zip", cfg=cfg) == 1
    assert "its Renoise song can't be read" in capsys.readouterr().err
    assert [path.name for path in (tmp_path / "out").iterdir()] == [f"{NAME}.zip"]


@pytest.mark.req("REQ-REL-10")
def test_a_version_finished_by_hand_goes_out_with_the_take_it_was_started_from(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    mine = file_of(tmp_path, tone(44100), 44100, "PCM_16", "my mix.wav")
    song = tmp_path / "my mix.xrns"
    with zipfile.ZipFile(song, "w") as whole:  # a song that plays only synths
        whole.writestr("Song.xml", SONG.format("//File:/Users/someone/Music/idea.wav"))
    asked = (ID, "--own", str(mine), "--project-file", str(song), "--zip")
    assert deliver(tmp_path, *asked, cfg=cfg) == 1
    assert "BM-MIX [supercollider] was never rendered" in capsys.readouterr().err
    folder = rendered(tmp_path, cfg)
    fake = runner()
    assert deliver(tmp_path, *asked, fake=fake, cfg=cfg) == 0
    assert not [call for call, _ in fake.calls if "scsynth" in call[0]]  # nothing is rendered
    files = unpacked(tmp_path)
    assert list(files)[:4] == ["README.md", f"{NAME}.aiff", "Bandcamp.md", "my mix.xrns"]
    rest = {name.split("/")[0] for name in list(files)[4:]}
    assert rest == {"started-from"}
    before = {name.removeprefix("started-from/") for name in files if "/" in name}
    assert {"README.md", "report.json", "project/project.toml"} <= before
    audio = {p.relative_to(folder).as_posix() for p in folder.rglob("*") if p.suffix != ".json"}
    assert {"master.wav", f"{ID}.aiff"} <= audio and not {"master.wav", f"{ID}.aiff"} & before
    (tmp_path / "it.aiff").write_bytes(files[f"{NAME}.aiff"])
    was, _ = soundfile.read(str(mine), dtype="int16")
    now, rate = soundfile.read(str(tmp_path / "it.aiff"), dtype="int16")
    assert rate == 44100 and (was == now).all() and aiff.unsafe(tmp_path / "it.aiff") == []
    tags = by_mutagen(tmp_path / "it.aiff").tags
    assert str(tags.getall("COMM")[0]).startswith("started from BM-MIX, supercollider take ")
    assert str(tags.getall("TDRC")[0]) == f"{datetime.now(UTC):%Y}"
    readme = files["README.md"].decode()
    assert "Finished by hand from a take that mph rendered." in readme
    assert "| `my mix.xrns` | what it was rendered from |" in readme
    assert said_in(files["my mix.xrns"]) == SONG.format("//File:idea.wav")  # REQ-REL-11
    done = delivery.last_delivery(cfg.data_dir, ID)
    assert done is not None and "your own version, its samples as they were: -" in done.sound


@pytest.mark.req("REQ-REL-10")
def test_what_a_club_would_trip_over_is_said_and_the_ear_decides(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    rendered(tmp_path, cfg)
    mine = file_of(tmp_path, tone(48000, right=-1.0), 48000, "PCM_24")
    assert deliver(tmp_path, ID, "--own", str(mine), "--audio-only", cfg=cfg) == 0
    assert "! its two sides differ below 120 Hz" in capsys.readouterr().out
    assert [p.name for p in (tmp_path / "out").iterdir()] == [f"{NAME}.aiff"]


@pytest.mark.req("REQ-REL-10")
def test_a_file_that_isnt_there_is_said_before_anything_is_done(
    tmp_path: Path, music: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    fake = runner()
    gone = str(tmp_path / "gone.wav")
    for asked, said in (
        (["--own", gone], f"there's no file at {gone}"),
        (["--project-file", gone], "--project-file goes with --own"),
    ):
        assert deliver(tmp_path, ID, *asked, fake=fake) == 2
        assert said in capsys.readouterr().err
    cfg = cfg_for(tmp_path)
    releases.save(cfg.data_dir, ID, Release()).write_text("not json")
    assert deliver(tmp_path, ID, fake=fake, cfg=cfg) == 1
    assert "release.json isn't one that mph wrote" in capsys.readouterr().err
    assert fake.calls == []


@pytest.mark.req("REQ-REL-06")
def test_a_pages_cover_is_the_middle_square_at_its_own_size(tmp_path: Path) -> None:
    image = tmp_path / "wide.png"
    image.write_bytes(b"an image")
    fake = with_ffmpeg()
    assert jpeg.large(fake, image) == picture_of("small")
    asked = " ".join(fake.calls[0][0])
    assert "scale='min(3000,iw)':'min(3000,ih)'" in asked and "crop='min(iw,ih)'" in asked
    for side, kept in ((3000, True), (3001, False)):
        image.write_bytes(picture_of("mine", side))
        assert (jpeg.large(fake, image) == picture_of("mine", side)) is kept
    told = b"\xff\xe1" + (12).to_bytes(2) + b"Exif\0\0a sea"  # where a photo was taken
    image.write_bytes(picture_of("mine")[:2] + told + picture_of("mine")[2:])
    assert jpeg.large(fake, image) == picture_of("small")  # made again, without that
    assert "-map_metadata -1" in " ".join(fake.calls[-1][0])
