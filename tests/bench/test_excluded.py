"""What a release excludes, and the list that says where it is (spec/components/release.md:
REQ-REL-11, REQ-REL-12; spec/components/retention.md, REQ-RET-09)."""

from __future__ import annotations

import errno
import os
import sqlite3
import zipfile
from pathlib import Path

import pytest

from mph import cli, m3u
from mph.bench import delivery, excluded, releases
from mph.bench.contents import MADE, RECORDINGS, STEMS, Choice, Inside, Listed, Row
from mph.bench.delivery import Delivered
from mph.bench.excluded import Excluded
from mph.bench.releases import Release
from mph.catalogue import shares
from tests.bench import recorded
from tests.bench.recorded import ID, Sounds
from tests.bench.test_handover import deliver, saved
from tests.bench.test_own import file_of, tone
from tests.bench.test_packing import NAME, rendered, unpacked, with_ffmpeg
from tests.bench.test_render import cfg_for, conn
from tests.fake_setart import picture_of
from tests.test_retention import age

__all__ = ["conn"]  # the catalogue fixture, from the render tests

PLAYLIST = f"{NAME}, excluded.m3u8"
RECORDED = ("rain", "conga", "conga_far")  # the voices that play a recording


@pytest.fixture
def known(conn: sqlite3.Connection, tmp_path: Path) -> Sounds:
    """The recordings of a mastered track, which is in a project of the user's own."""
    found = recorded.sounds(conn, tmp_path)
    recorded.project(tmp_path, found)
    return found


def last(tmp_path: Path) -> Delivered:
    done = delivery.last_delivery(tmp_path / "data", ID)
    assert done is not None
    return done


def places(tmp_path: Path) -> dict[str, Path]:
    """What the last release excluded and where that is, by its name in a release."""
    return {one.name: Path(one.where) for one in last(tmp_path).excluded}


@pytest.mark.req("REQ-REL-11")
def test_nothing_of_a_recording_is_in_a_release_by_name_or_by_content(
    tmp_path: Path, known: Sounds
) -> None:
    assert deliver(tmp_path, ID, "--zip", "--stems") == 0
    files = unpacked(tmp_path)
    folders: dict[str, set[str]] = {}
    for name in (name for name in files if "/" in name):
        folder, _, file = name.rpartition("/")
        folders.setdefault(folder, set()).add(file)
    voices = {"kick.wav", "stab.wav"}
    assert folders == {
        "sounds": voices,
        "stems": voices,
        "supercollider": {f"{ID}.scd", "score.scd", "synthdefs.scd"},
        "project": {f"{ID}.toml", "project.toml"},
    }
    (render,) = (tmp_path / "data" / "renders" / ID).iterdir()
    out = [*known.files.values(), *(render / "stems" / f"{voice}.wav" for voice in RECORDED)]
    for path in out:
        sounding = path.read_bytes()[100:].lstrip(b"\0")[:400]  # past its header and any silence
        assert len(sounding) == 400 and not any(sounding in data for data in files.values()), path
    assert not any(str(tmp_path).encode() in data for data in files.values())  # no address
    readme = files["README.md"].decode()
    for line in (
        '- `samples/rain/Night rain.wav`: rain, "Night rain.wav" by maker, Freesound, public'
        " domain (CC0), https://freesound.org/s/380651/",
        f'- `samples/conga/{known.cut}.wav`: conga, 0.25 to 0.55 s of "Tumbao 3" from Latin'
        " Pack, commercial pack",
        "| `stems/` | 2 of its 5 voices, each alone |",
        "What has them inside isn't here either: the stems of those voices.",
    ):
        assert line in readme


@pytest.mark.req("REQ-REL-12")
def test_what_was_excluded_is_listed_with_what_it_is_and_where(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    render = rendered(tmp_path, cfg_for(tmp_path), ID, "--stems")
    assert deliver(tmp_path, ID, "--zip", "--stems", "--exclude", "report.json") == 0
    kept = releases.folder(tmp_path / "data", ID) / "private" / "supercollider" / render.name
    slap = f"samples/conga/{known.cut}.wav"
    rain, loop = "samples/rain/Night rain.wav", "samples/conga/from/Tumbao 3.wav"
    assert places(tmp_path) == {
        "report.json": render / "report.json",  # which renders again, so it isn't kept
        **{f"stems/{voice}.wav": kept / "stems" / f"{voice}.wav" for voice in RECORDED},
        rain: known.files[known.rain],  # mph never deletes a download, nor one of the user's own
        slap: kept / "recordings" / f"{known.cut}.wav",
        loop: known.files[known.loop],
    }
    of = {one.name: one for one in last(tmp_path).excluded}
    link = "https://freesound.org/s/380651/"
    of_rain = ("Night rain.wav", "plays Atmosphere (rain)", "by maker", "public domain (CC0)", link)
    wants = Excluded(rain, RECORDINGS, *of_rain, str(known.files[known.rain]), of[rain].seconds)
    assert of[rain] == wants and of[rain].plays
    assert (of[slap].title, of[slap].whose) == ("Tumbao 3, 0.25 to 0.55 s", "from Latin Pack")
    assert of[loop].says == "what mph made the sound of Congas (conga), Congas (conga_far) from"
    assert not of["report.json"].plays
    assert not (tmp_path / "out" / PLAYLIST).exists()  # nobody asked for it

    said = capsys.readouterr().out
    assert "\nnot in it: 3 recordings, 3 stems and 1 other thing\n" in said
    assert (
        f"\n  Night rain.wav by maker: plays Atmosphere (rain), public domain (CC0), {link}\n"
        f"    {known.files[known.rain]}\n"
    ) in said
    assert (
        '\n  Atmosphere (rain): has inside: "Night rain.wav" by maker, Freesound, public domain'
        f" (CC0), {link}\n    {kept}/stems/rain.wav\n"
    ) in said


@pytest.mark.req("REQ-REL-11")
def test_anything_but_the_track_itself_can_be_excluded(tmp_path: Path, known: Sounds) -> None:
    out = ("master.wav", "supercollider/", "sounds/", "project/", "Bandcamp.md", "report.json")
    rendered(tmp_path, cfg_for(tmp_path), ID)
    assert deliver(tmp_path, ID, "--zip", *(f"--exclude={name}" for name in out)) == 0
    files = unpacked(tmp_path)
    assert set(files) == {f"{NAME}.aiff", "README.md"}
    readme = files["README.md"].decode()
    assert not any(f"`{name}`" in readme for name in out)
    assert "The code reads each by the name" not in readme  # there is no code
    # What mph writes for each release has no place of its own.
    assert set(out) - {"Bandcamp.md"} <= set(places(tmp_path))
    assert "Bandcamp.md" not in places(tmp_path)


@pytest.mark.req("REQ-REL-12")
def test_the_audio_that_was_excluded_can_be_had_as_a_playlist(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    cover = tmp_path / "art.jpg"
    cover.write_bytes(picture_of("mine", side=1500))
    cfg = cfg_for(tmp_path)
    releases.save(cfg.data_dir, ID, Release({"artwork": str(cover)}))
    rendered(tmp_path, cfg, ID, "--stems")
    asked = (ID, "--zip", "--stems", "--playlist", "--exclude=report.json")
    assert deliver(tmp_path, *asked, fake=with_ffmpeg(), cfg=cfg) == 0
    assert sorted(p.name for p in (tmp_path / "out").iterdir()) == [PLAYLIST, f"{NAME}.zip"]
    file = tmp_path / "out" / PLAYLIST
    assert f"\nthe audio among them is a playlist in {file}\n" in capsys.readouterr().out
    assert last(tmp_path).playlist == str(file)
    text = file.read_text("utf-8")
    assert text == delivery.playlist(last(tmp_path))  # what Booth's button downloads
    names = [
        *(f"stems/{voice}.wav" for voice in RECORDED),
        *("samples/rain/Night rain.wav", f"samples/conga/{known.cut}.wav"),
        "samples/conga/from/Tumbao 3.wav",
    ]
    assert [Path(line) for line in m3u.files(text)] == [places(tmp_path)[name] for name in names]
    head, *_ = text.split("\n\n")
    assert head.splitlines()[:2] == ["#EXTM3U", f"#PLAYLIST:{NAME}, excluded"]
    of_each = f"#EXTALB:{NAME}\n#EXTART:The Whole Project\n#EXTALBUMARTURL:{cover.as_uri()}\n"
    for part in (
        "\n#EXTGRP:Recordings\n\n# plays Atmosphere (rain)\n# licence: public domain (CC0)\n"
        f"# page: https://freesound.org/s/380651/\n{of_each}#EXTINF:1,maker - Night rain.wav\n",
        "# plays Congas (conga), Congas (conga_far)\n# licence: commercial pack\n"
        f"{of_each}#EXTINF:1,Latin Pack - Tumbao 3, 0.25 to 0.55 s\n",
        '\n#EXTGRP:Stems\n\n# has inside: "Night rain.wav" by maker, Freesound, public domain'
        f" (CC0), https://freesound.org/s/380651/\n{of_each}#EXTINF:9,Atmosphere (rain)\n",
    ):
        assert part in text

    known.files[known.rain].unlink()  # the list still says where it was, and a player has no use
    assert "Night rain.wav\n" not in delivery.playlist(last(tmp_path))
    assert places(tmp_path)["samples/rain/Night rain.wav"] == known.files[known.rain]


@pytest.mark.req("REQ-REL-12")
@pytest.mark.req("REQ-RET-09")
def test_what_the_list_names_is_still_there_after_a_newer_render_and_a_prune(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    assert deliver(tmp_path, ID, "--zip", "--stems", cfg=cfg) == 0
    found = {path: path.read_bytes() for path in places(tmp_path).values()}
    (render,) = (cfg.data_dir / "renders" / ID).iterdir()
    kept = releases.folder(cfg.data_dir, ID) / "private" / "supercollider" / render.name
    stem = kept / "stems" / "rain.wav"
    assert stem in found and os.path.samefile(stem, render / "stems" / "rain.wav")  # no more room
    assert kept / "recordings" / f"{known.cut}.wav" in found

    score = tmp_path / "music" / "projects" / "night-bus" / f"{ID}.toml"
    score.write_text(score.read_text().replace(known.cut, known.loop))
    rendered(tmp_path, cfg, ID)  # which prunes the one before
    assert not (render / "stems").exists()
    age(cfg.data_dir)
    assert cli.cmd_prune(cfg, keep=None, delete=True, show_all=True) == 0
    assert not known.files[known.cut].exists()  # no render uses it any more
    assert {path: path.read_bytes() for path in found} == found
    said = f"MB of private files that they left out, in {cfg.data_dir}/releases"
    assert said in capsys.readouterr().out


@pytest.mark.req("REQ-RET-09")
def test_a_take_rendered_again_where_it_was_leaves_what_a_release_keeps(
    tmp_path: Path, known: Sounds
) -> None:
    cfg = cfg_for(tmp_path)
    assert deliver(tmp_path, ID, "--zip", "--stems", cfg=cfg) == 0
    (render,) = (cfg.data_dir / "renders" / ID).iterdir()
    stem = places(tmp_path)["stems/rain.wav"]
    before = stem.read_bytes()
    assert rendered(tmp_path, cfg, ID, "--stems", "--force-rerender") == render
    again = render / "stems" / "rain.wav"
    assert again.is_file() and not again.samefile(stem) and stem.read_bytes() == before


@pytest.mark.req("REQ-REL-12")
def test_a_playlist_has_its_releases_name_and_goes_over_nothing(
    tmp_path: Path, known: Sounds
) -> None:
    out = tmp_path / "out"
    out.mkdir()
    (out / PLAYLIST).write_text("#EXTM3U\n# of a release that has moved on\n")
    for playlist in (f"{NAME}, excluded 2.m3u8", f"{NAME} 2, excluded.m3u8"):
        assert deliver(tmp_path, ID, "--zip", "--playlist") == 0
        assert last(tmp_path).playlist == str(out / playlist)
        assert len(m3u.files((out / playlist).read_text("utf-8"))) == 3  # no stem was asked for
    assert (out / PLAYLIST).read_text() == "#EXTM3U\n# of a release that has moved on\n"
    assert {p.name for p in out.glob("*.zip")} == {f"{NAME}.zip", f"{NAME} 2.zip"}


@pytest.mark.req("REQ-REL-11")
@pytest.mark.req("REQ-REL-12")
def test_a_folder_has_no_recording_either_and_its_playlist_is_beside_it(
    tmp_path: Path, known: Sounds
) -> None:
    out, name = tmp_path / "out", f"{ID} A track with recordings (in SuperCollider)"
    assert deliver(tmp_path, ID, "--stems", "--playlist") == 0
    assert deliver(tmp_path, ID, "--stems") == 0  # which brings it up to date
    assert sorted(p.name for p in out.iterdir()) == [name, f"{name}, excluded.m3u8"]
    assert not (out / name / "samples").exists()
    assert sorted(p.name for p in (out / name / "stems").iterdir()) == ["kick.wav", "stab.wav"]
    (out / name / "samples" / "rain").mkdir(parents=True)  # a copy from before mph knew better,
    (out / name / "samples" / "rain" / "Night rain.wav").write_bytes(b"a recording")
    assert deliver(tmp_path, ID) == 0
    assert (out / f"{name} 2").is_dir()  # which is left as it is
    assert not (out / f"{name} 2" / "samples").exists()


@pytest.mark.req("REQ-REL-10")
@pytest.mark.req("REQ-REL-12")
def test_a_song_of_ones_own_with_sounds_inside_is_excluded_and_listed(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    cfg = cfg_for(tmp_path)
    rendered(tmp_path, cfg, ID)
    song = tmp_path / "my mix.xrns"
    with zipfile.ZipFile(song, "w") as made:
        made.writestr("Song.xml", "<RenoiseSong/>")
        made.writestr("SampleData/Instrument00 (rain)/Sample00.flac", "fLaC")
    mine = file_of(tmp_path, tone(48000), 48000, "PCM_24", "my mix.wav")
    asked = (ID, "--own", str(mine), "--project-file", str(song), "--zip")
    assert deliver(tmp_path, *asked, cfg=cfg) == 0
    files = unpacked(tmp_path)
    assert "my mix.xrns" not in files and "my mix.xrns" not in files["README.md"].decode()
    assert not [name for name in files if name.endswith(".wav")]  # none of mph's audio either
    assert places(tmp_path)["my mix.xrns"] == song  # where it is: mph never deletes that
    assert "not in it: 3 recordings and 1 song\n" in capsys.readouterr().out


@pytest.mark.req("REQ-REL-12")
def test_a_recording_that_isnt_on_this_computer_is_listed_and_says_so(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    known.files[known.loop].unlink()  # what the congas were cut from
    assert deliver(tmp_path, ID, "--zip", "--playlist") == 0
    (gone,) = [one for one in last(tmp_path).excluded if not one.where]
    assert (gone.title, gone.whose, gone.plays) == ("Tumbao 3", "from Latin Pack", False)
    out = capsys.readouterr().out
    assert "Congas (conga_far) from, commercial pack\n    not on this computer\n" in out
    assert "Tumbao 3.wav" not in (tmp_path / "out" / PLAYLIST).read_text("utf-8")


@pytest.mark.req("REQ-CAT-13")
@pytest.mark.req("REQ-REL-11")
def test_a_sound_marked_as_ones_own_goes_out_with_its_stems_until_that_is_taken_back(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection
) -> None:
    def sounding(name: str) -> set[str]:
        return {f for f in unpacked(tmp_path, name) if f.startswith(("stems/", "samples/"))}

    synths = {"stems/kick.wav", "stems/stab.wav"}
    slap = {f"samples/{voice}/{known.cut}.wav" for voice in ("conga", "conga_far")}
    shares.agree(conn, known.cut)
    assert deliver(tmp_path, ID, "--zip", "--stems") == 0  # with nothing to confirm
    assert sounding(f"{NAME}.zip") == synths | slap | {"stems/conga.wav", "stems/conga_far.wav"}
    files = unpacked(tmp_path)
    assert files[f"samples/conga/{known.cut}.wav"] == known.files[known.cut].read_bytes()
    said = (
        "## Sound files\n\nThe maker of this track judges that these may be passed on:\n\n"
        f'- `samples/conga/{known.cut}.wav`: conga, 0.25 to 0.55 s of "Tumbao 3" from Latin'
        " Pack, commercial pack\n"
    )
    assert said in files["README.md"].decode()
    assert last(tmp_path).allowed == [] and shares.passed(conn) == []
    # What it was made from is private still, as is the one that nobody marked.
    away = ["stems/rain.wav", "samples/rain/Night rain.wav", "samples/conga/from/Tumbao 3.wav"]
    assert list(places(tmp_path)) == away

    shares.take_back(conn, known.cut)
    assert deliver(tmp_path, ID, "--zip", "--stems") == 0
    assert sounding(f"{NAME} 2.zip") == synths
    assert slap < sounding(f"{NAME}.zip")  # the one that was made with it stays as it is


@pytest.mark.req("REQ-REL-12")
def test_a_release_with_everything_in_it_has_no_list_and_no_playlist(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    folder = tmp_path / "music" / "projects" / "night-bus"
    score = (folder / f"{ID}.toml").read_text()
    start, end = score.index("[voices.rain]"), score.index("[master]")
    (folder / f"{ID}.toml").write_text(score[:start] + score[end:])
    assert deliver(tmp_path, ID, "--zip", "--playlist") == 0
    assert saved(tmp_path).name == f"{NAME}.zip"
    assert (last(tmp_path).excluded, last(tmp_path).playlist) == ([], "")
    assert "not in it" not in capsys.readouterr().out


# --- keeping them (REQ-RET-09) ---------------------------------------------------------------


def private(name: str, group: str, path: Path) -> Row:
    return Row(name, group, name, "", path=path, files=(name,), inside=(Inside("", "a sound"),))


def kept(tmp_path: Path, room: Path, *rows: Row, stems: bool = False) -> list[Path]:
    """Where a release's list says that its private files are, once it is made."""
    fine = Row("stems/kick.wav", STEMS, "Kick", "")
    listed = Listed([fine, *rows], Choice(stems=stems))
    names = {row.name for row in rows}
    found = excluded.kept(listed, tmp_path, room)
    return [Path(one.where) for one in found if one.name in names]


@pytest.mark.req("REQ-RET-09")
def test_a_kept_file_is_a_second_name_and_a_copy_where_a_disk_has_no_such_thing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    stem = tmp_path / "renders" / ID / "take" / "stems" / "rain.wav"
    stem.parent.mkdir(parents=True)
    stem.write_bytes(b"rain")
    row, room = private("stems/rain.wav", STEMS, stem), tmp_path / "releases" / ID / "private"
    assert kept(tmp_path, room, row) == [stem]  # a release without stems keeps none
    assert room.is_dir() and not any(room.iterdir())
    (path,) = kept(tmp_path, room, row, stems=True)
    assert path == room / "stems" / "rain.wav" and path.samefile(stem)

    def none(*_: object) -> None:
        raise OSError(errno.ENOTSUP, "Operation not supported")

    monkeypatch.setattr(os, "link", none)
    (path,) = kept(tmp_path, room, row, stems=True)
    assert path.read_bytes() == stem.read_bytes() and not path.samefile(stem)


@pytest.mark.req("REQ-RET-09")
def test_songs_are_copied_and_two_of_a_name_are_both_kept(tmp_path: Path) -> None:
    songs = [tmp_path / "renders" / ID / take / f"{ID}.xrns" for take in ("one", "two")]
    for song in songs:
        song.parent.mkdir(parents=True)
        song.write_bytes(song.parent.name.encode())
    mine = tmp_path / "Documents" / "mine.xrns"
    rows = [private(f"{path.parent.name}/{path.name}", MADE, path) for path in (*songs, mine)]
    room = tmp_path / "releases" / ID / "private" / "renoise" / "two"
    found = kept(tmp_path, room, *rows)
    assert found == [room / f"{ID}.xrns", room / f"{ID} 2.xrns", mine]  # mph never deletes mine
    songs[0].write_bytes(b"saved over in Renoise")
    assert [path.read_bytes() for path in found[:2]] == [b"one", b"two"]


@pytest.mark.req("REQ-RET-09")
def test_a_cached_sound_is_kept_under_the_name_it_has_in_a_release(tmp_path: Path) -> None:
    cached = tmp_path / "cache" / "derivatives" / "ab" / f"{'ab' * 32}.wav"
    cached.parent.mkdir(parents=True)
    cached.write_bytes(b"a slap")
    room = tmp_path / "releases" / ID / "private"
    (path,) = kept(tmp_path, room, private("samples/conga/slap.wav", RECORDINGS, cached))
    assert path == room / "recordings" / "slap.wav" and path.samefile(cached)


@pytest.mark.parametrize(
    ("groups", "said"),
    [
        ((), ""),
        ((RECORDINGS,), "1 recording"),
        ((RECORDINGS, RECORDINGS, STEMS), "2 recordings and 1 stem"),
        ((MADE, RECORDINGS, STEMS), "1 recording, 1 stem and 1 song"),
    ],
)
@pytest.mark.req("REQ-REL-12")
def test_how_many_of_each_kind_is_said_in_words(groups: tuple[str, ...], said: str) -> None:
    assert excluded.in_words(Excluded("a.xrns", group, "a", "") for group in groups) == said
