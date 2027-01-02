"""Something private goes into a release on its user's word (spec/components/release.md,
REQ-REL-11 and REQ-REL-13)."""

from __future__ import annotations

import errno
import re
import sqlite3
import zipfile
from pathlib import Path

import pytest

from mph.bench import bundle, delivery
from mph.catalogue import shares
from mph.catalogue.shares import WORD, Thing
from tests.bench import recorded
from tests.bench.recorded import ID, Sounds
from tests.bench.test_handover import deliver
from tests.bench.test_own import file_of, tone
from tests.bench.test_packing import NAME, rendered, said_in, unpacked
from tests.bench.test_render import cfg_for, conn, runner
from tests.bench.test_trials import passes

__all__ = ["conn"]  # the catalogue fixture, from the render tests

pytestmark = pytest.mark.req("REQ-REL-13")

RAIN = "samples/rain/Night rain.wav"


@pytest.fixture
def known(conn: sqlite3.Connection, tmp_path: Path) -> Sounds:
    """The recordings of a mastered track that was rendered, and so has a list."""
    found = recorded.sounds(conn, tmp_path)
    recorded.project(tmp_path, found)
    rendered(tmp_path, cfg_for(tmp_path), ID)
    return found


def to_say(tmp_path: Path, capsys: pytest.CaptureFixture[str], *argv: str) -> tuple[str, str]:
    """What mph wants confirmed before it saves this release, and the code to say so with."""
    capsys.readouterr()
    fake = runner()
    assert deliver(tmp_path, ID, *argv, fake=fake) == 2
    assert passes(fake) == 0 and not (tmp_path / "out").exists()
    said = capsys.readouterr().err
    code = re.search(r"--agree ([0-9a-f]{10})\. Nothing is saved until then\.", said)
    assert code is not None, said
    return said, code[1]


def score(tmp_path: Path) -> Path:
    return tmp_path / "music" / "projects" / "night-bus" / f"{ID}.toml"


def test_nothing_private_goes_in_until_its_user_says_that_they_may_pass_it_on(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = ("--zip", f"--include={RAIN}")
    said, code = to_say(tmp_path, capsys, *asked)
    line = "Night rain.wav by maker: plays Atmosphere (rain), public domain (CC0), https://"
    assert f"  {RAIN}\n    {line}" in said
    assert " ".join(WORD.split()) in " ".join(said.split())
    assert "stems/" not in said and "samples/conga" not in said  # only what was asked for
    assert shares.passed(conn) == []

    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 0
    files = unpacked(tmp_path)
    assert files[RAIN] == known.files[known.rain].read_bytes()
    readme = files["README.md"].decode()
    here = readme.index("The maker of this track judges that these may be passed on:")
    assert readme.index("## The recordings that aren't here") < here
    assert readme.index(f"- `{RAIN}`: rain") > here
    assert not [name for name in files if name.startswith("stems/")]  # its stem is another thing
    out = capsys.readouterr().out
    assert "\n  in it because you said that you may pass it on: Night rain.wav\n" in out
    assert "\nnot in it: 2 recordings\n" in out
    done = delivery.last_delivery(tmp_path / "data", ID)
    assert done is not None and done.allowed == ["Night rain.wav"]
    (row,) = shares.passed(conn)
    assert (row.benchmark_id, row.take, row.terms) == (ID, "supercollider", WORD)
    assert row.release == str(tmp_path / "out" / f"{NAME}.zip")
    assert row.thing == Thing(RAIN, "Night rain.wav: plays Atmosphere (rain)", (known.rain,))


def test_the_next_release_asks_again_and_keeps_what_was_said_again(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = ("--zip", f"--include={RAIN}")
    _, code = to_say(tmp_path, capsys, *asked)
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 0
    assert deliver(tmp_path, ID, *asked) == 2  # though it was said once, and nothing has changed
    assert len(list((tmp_path / "out").iterdir())) == 1
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 0
    names = [Path(row.release).name for row in shares.passed(conn)]
    assert sorted(names) == [f"{NAME} 2.zip", f"{NAME}.zip"]


def test_a_word_for_one_thing_isnt_taken_for_another(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    _, code = to_say(tmp_path, capsys, f"--include={RAIN}")
    slap = f"samples/conga/{known.cut}.wav"
    for others in ([slap], [slap, RAIN], ["stems/rain.wav"], [RAIN, "stems/rain.wav"]):
        asked = [f"--include={name}" for name in others]
        said, other = to_say(tmp_path, capsys, *asked, f"--agree={code}")
        assert other != code and all(f"\n  {name}\n" in said for name in others)
    assert shares.passed(conn) == []


def test_a_render_with_another_recording_inside_isnt_what_was_said(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = ("--zip", "--include=stems/rain.wav")
    said, code = to_say(tmp_path, capsys, *asked)
    assert '  stems/rain.wav\n    Atmosphere (rain): has inside: "Night rain.wav" by maker' in said
    file = score(tmp_path)
    file.write_text(file.read_text().replace(known.rain, known.loop))
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 1  # rendered again, as it is now
    said = capsys.readouterr().err
    assert "not delivered: what is private in it isn't what you said that you may pass on" in said
    assert not any((tmp_path / "out").iterdir()) and shares.passed(conn) == []

    # So the user looks again, and says it of what is inside now.
    capsys.readouterr()
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 2
    again = re.search(r"--agree ([0-9a-f]{10})", capsys.readouterr().err)
    assert again is not None and again[1] != code
    assert deliver(tmp_path, ID, *asked, f"--agree={again[1]}") == 0
    files = unpacked(tmp_path)
    assert [name for name in files if name.startswith("stems/")] == ["stems/rain.wav"]
    assert "| `stems/` | 1 of its 5 voices, each alone |" in files["README.md"].decode()
    assert [row.thing.inside for row in shares.passed(conn)] == [(known.loop,)]


def test_what_a_new_render_hasnt_got_any_more_isnt_passed_over_in_silence(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    asked = ("--zip", "--include=stems/conga_far.wav")
    _, code = to_say(tmp_path, capsys, *asked)
    text = score(tmp_path).read_text()
    start, end = text.index("[voices.conga_far]"), text.index("[master]")
    score(tmp_path).write_text(text[:start] + text[end:])
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 1
    assert "it has no stems/conga_far.wav now, so look at its list" in capsys.readouterr().err


def test_a_word_for_a_release_that_couldnt_be_saved_stays_on_record_too(
    tmp_path: Path,
    known: Sounds,
    conn: sqlite3.Connection,
    capsys: pytest.CaptureFixture[str],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def full(*_: object) -> None:
        raise OSError(errno.ENOSPC, "No space left on device")

    asked = ("--zip", f"--include={RAIN}")
    _, code = to_say(tmp_path, capsys, *asked)
    monkeypatch.setattr(bundle, "write_zip_file", full)
    assert deliver(tmp_path, ID, *asked, f"--agree={code}") == 1
    assert "No space left on device" in capsys.readouterr().err
    assert [(row.thing.name, row.release) for row in shares.passed(conn)] == [(RAIN, "")]


@pytest.mark.req("REQ-REL-10")
def test_a_song_of_ones_own_goes_in_on_the_same_word(
    tmp_path: Path, known: Sounds, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    song = tmp_path / "my mix.xrns"
    where = "/Users/someone/Samples/Night rain.wav"
    with zipfile.ZipFile(song, "w") as made:
        made.writestr("Song.xml", f"<RenoiseSong><FileName>{where}</FileName></RenoiseSong>")
        made.writestr("SampleData/Instrument00 (rain)/Sample00.flac", "fLaC")
    mine = file_of(tmp_path, tone(48000), 48000, "PCM_24", "my mix.wav")
    asked = ("--own", str(mine), "--project-file", str(song), "--zip", "--include=my mix.xrns")
    said, code = to_say(tmp_path, capsys, *asked, f"--include={RAIN}")
    assert "  my mix.xrns\n    what your version was rendered from, with sounds inside" in said
    assert deliver(tmp_path, ID, *asked, f"--include={RAIN}", f"--agree={code}") == 0
    files = unpacked(tmp_path)
    assert said_in(files["my mix.xrns"]).endswith(
        "<FileName>Night rain.wav</FileName></RenoiseSong>"
    )
    # The take that it came from has the recording that was put in, and none of mph's audio.
    audio = [name for name in files if name.endswith(".wav")]
    assert audio == [f"started-from/{RAIN}"]
    assert f"- `{RAIN}`: rain" in files["started-from/README.md"].decode()
    assert {row.thing.name for row in shares.passed(conn)} == {"my mix.xrns", RAIN}


# --- the list, and what can't be asked of it ----------------------------------------------------


@pytest.mark.req("REQ-REL-11")
def test_the_list_can_be_read_before_anything_is_made(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    capsys.readouterr()
    fake = runner()
    asked = ("--contents", "--stems", "--exclude=master.wav", f"--include={RAIN}")
    assert deliver(tmp_path, ID, *asked, fake=fake) == 0
    assert passes(fake) == 0 and not (tmp_path / "out").exists()
    listed = capsys.readouterr().out
    rows = re.findall(r"^  (in |out)  (.+)$", listed, re.MULTILINE)
    slap = f"samples/conga/{known.cut}.wav"
    assert [name for there, name in rows if there == "in "] == [
        *(f"{NAME}.aiff", "README.md", "Bandcamp.md"),
        *("supercollider/", "sounds/", "report.json", "project/"),
        *("stems/kick.wav", "stems/stab.wav", RAIN),
    ]
    assert [name for there, name in rows if there == "out"] == [
        *("master.wav", "stems/rain.wav", "stems/conga.wav", "stems/conga_far.wav"),
        *(slap, "samples/conga/from/Tumbao 3.wav"),
    ]
    assert re.findall(r"^(\S.*)$", listed, re.MULTILINE)[:-1] == [
        "The track", "What made it", "Stems", "Recordings",
    ]  # fmt: skip
    line = "Night rain.wav by maker: plays Atmosphere (rain), public domain (CC0), https://"
    assert f"         {line}" in listed and listed.count("[private]") == 6
    assert listed.endswith("and --stems for all that isn't private.\n")


@pytest.mark.req("REQ-REL-11")
def test_a_take_that_was_never_rendered_has_one_row_for_its_stems(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    recorded.project(tmp_path, recorded.sounds(conn, tmp_path))
    assert deliver(tmp_path, ID, "--contents") == 0
    said = capsys.readouterr().out
    assert "\nStems\n  out  stems/\n         Its stems: a stem for each voice that plays no" in said
    assert deliver(tmp_path, ID, "--zip", "--include=stems/") == 0  # like --stems
    stems = {name for name in unpacked(tmp_path) if name.startswith("stems/")}
    assert stems == {"stems/kick.wav", "stems/stab.wav"}


@pytest.mark.req("REQ-REL-11")
def test_what_cant_be_chosen_is_said_before_anything_is_rendered(
    tmp_path: Path, known: Sounds, capsys: pytest.CaptureFixture[str]
) -> None:
    known.files[known.loop].unlink()
    fake = runner()
    for asked, said in (
        (["--include=stems/nope.wav"], f"no stems/nope.wav on its list. `mph deliver {ID} --cont"),
        (["--exclude=nope"], "there's no nope on its list"),
        (["--exclude=README.md"], "README.md is in every release"),
        (["--include=samples/conga/from/Tumbao 3.wav"], "Tumbao 3 isn't on this computer, so"),
        (["--audio-only", f"--include={RAIN}"], "so there is nothing to choose"),
        (["--audio-only", "--playlist"], "so there is nothing to choose"),
    ):
        assert deliver(tmp_path, ID, *asked, fake=fake) == 2, asked
        assert said in capsys.readouterr().err
    assert passes(fake) == 0 and not (tmp_path / "out").exists()
