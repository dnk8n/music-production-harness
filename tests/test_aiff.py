"""Tags in a delivered AIFF, and what a club player can take (spec/components/mastering.md:
REQ-MST-12, REQ-MST-13)."""

from __future__ import annotations

import re
import shutil
import struct
from pathlib import Path
from typing import Any

import numpy as np
import pytest
import soundfile
from mutagen.aiff import AIFF

from mph import aiff, id3, jpeg
from mph.deliver import deliver
from mph.proc import Result, SubprocessRunner
from tests.fakes import FakeRunner

TEXTS = {"TIT2": "Night bus (Club master)", "TPE1": "Someone", "TBPM": "128", "COMM": "Peak time"}


def frame_header(
    marker: int = 0xC0, width: int = 600, height: int = 600, colours: int = 3
) -> bytes:
    """Enough of a JPEG for a program that reads its header: a comment, then its frame."""
    comment = b"\xff\xfe" + struct.pack(">H", 5) + b"mph"
    parts = b"".join(bytes([n + 1, 0x22, 0]) for n in range(colours))
    size = struct.pack(">HBHHB", 8 + len(parts), 8, height, width, colours)
    return b"\xff\xd8" + comment + bytes([0xFF, marker]) + size + parts + b"\xff\xd9"


def by_mutagen(file: Path) -> Any:
    return AIFF(str(file))  # type: ignore[no-untyped-call]


def rendered(folder: Path, *, bits: int = 24, rate: int = 48000, channels: int = 2) -> Path:
    """A delivered file: a tone, three frames over a whole number of bytes."""
    at = np.arange(1003) / rate
    tone = np.tile(0.3 * np.sin(2 * np.pi * 440 * at)[:, None], channels)
    return deliver(tone, rate, folder / "take.aiff", to_rate=rate, bits=bits)


@pytest.mark.req("REQ-MST-12")
def test_a_tag_goes_in_and_the_sound_stays_as_it_was(tmp_path: Path) -> None:
    old = rendered(tmp_path)
    before = old.read_bytes()
    new = aiff.tagged(old, tmp_path / "out" / "new.aiff", id3.write(id3.Tag(TEXTS)))
    assert old.read_bytes() == before and aiff.tag_of(old) is None
    assert aiff.sound_hash(new) == aiff.sound_hash(old)
    assert np.array_equal(soundfile.read(new)[0], soundfile.read(old)[0])
    assert aiff.tag_of(new) == id3.Tag(TEXTS)
    assert new.stat().st_size == 8 + struct.unpack(">I", new.read_bytes()[4:8])[0]
    assert aiff.sound(new) == aiff.Sound(2, 1003, 24, 48000)


@pytest.mark.req("REQ-MST-12")
@pytest.mark.parametrize("said", ["odd", "even"])
def test_another_program_reads_the_tag(tmp_path: Path, said: str) -> None:
    """mutagen, which wrote none of it: names in and out of Latin-1, and a cover."""
    texts = {**TEXTS, "TPE1": "Beyoncé", "TALB": "夜のバス", "TPUB": said}
    cover = frame_header()
    tag = id3.write(id3.Tag(texts, cover))
    new = aiff.tagged(rendered(tmp_path), tmp_path / "new.aiff", tag)
    found = by_mutagen(new)
    assert found.tags.version == (2, 3, 0)
    assert {name: str(found.tags.getall(name)[0]) for name in texts} == texts
    picture = found.tags.getall("APIC")[0]
    assert (picture.mime, picture.type, picture.desc, picture.data) == ("image/jpeg", 3, "", cover)
    assert aiff.tag_of(new) == id3.Tag(texts, cover)
    assert (found.info.sample_rate, found.info.channels, found.info.bits_per_sample) == (
        48000,
        2,
        24,
    )


@pytest.mark.req("REQ-MST-12")
def test_a_second_tag_takes_the_place_of_the_first(tmp_path: Path) -> None:
    first = aiff.tagged(rendered(tmp_path), tmp_path / "1.aiff", id3.write(id3.Tag(TEXTS)))
    texts = {"TIT2": "Another"}
    second = aiff.tagged(first, tmp_path / "2.aiff", id3.write(id3.Tag(texts)))
    assert aiff.tag_of(second) == id3.Tag(texts)
    assert [c.name for c in aiff.chunks(second)].count(aiff.TAG) == 1
    by_mutagen(second).save()  # and one that another program put there, in version 2.4
    assert aiff.tag_of(second) == id3.Tag(texts, version=4)
    assert aiff.tag_of(aiff.tagged(second, tmp_path / "3.aiff", id3.write(id3.Tag()))) == id3.Tag()


@pytest.mark.req("REQ-MST-13")
def test_a_delivered_file_is_safe_on_the_first_cdj_2000(tmp_path: Path) -> None:
    tag = id3.write(id3.Tag(TEXTS, frame_header()))
    for bits, rate in ((24, 48000), (16, 44100)):
        file = rendered(tmp_path, bits=bits, rate=rate)
        assert aiff.unsafe(file) == []
        assert aiff.unsafe(aiff.tagged(file, tmp_path / "tagged.aiff", tag)) == []


@pytest.mark.req("REQ-MST-13")
def test_what_a_cdj_would_refuse_is_said(tmp_path: Path) -> None:
    assert "it is at 96000 Hz" in aiff.unsafe(rendered(tmp_path, rate=96000))[0]
    assert "it has 1 channels" in aiff.unsafe(rendered(tmp_path, channels=1))[0]
    for kind, said in (("wav", "no FORM"), ("float", "AIFC")):
        file = tmp_path / f"{kind}.aiff"
        form = {"wav": ("WAV", "PCM_24"), "float": ("AIFF", "FLOAT")}[kind]
        soundfile.write(file, np.zeros((64, 2)), 48000, format=form[0], subtype=form[1])
        assert aiff.unsafe(file) == [f"{file.name} isn't a plain AIFF ({said})"]
    whole = rendered(tmp_path)
    whole.write_bytes(whole.read_bytes()[:14])
    assert "ends in the middle of a chunk" in aiff.unsafe(whole)[0]
    bare = tmp_path / "bare.aiff"
    bare.write_bytes(b"FORM" + struct.pack(">I", 4) + b"AIFF")
    assert "has no COMM chunk" in aiff.unsafe(bare)[0]
    bare.write_bytes(b"FORM" + struct.pack(">I", 16) + b"AIFFCOMM" + struct.pack(">Ihh", 18, 2, 0))
    assert "ends in the middle of a chunk" in aiff.unsafe(bare)[0]


@pytest.mark.req("REQ-MST-13")
def test_a_tag_in_an_older_form_is_no_problem(tmp_path: Path) -> None:
    """ID3v2.2, whose frames have three-letter names: players read it, and mph only says so."""
    frame = b"TT2" + (4).to_bytes(3, "big") + b"\0Old"
    old = b"ID3" + bytes([2, 0, 0, 0, 0, 0, len(frame)]) + frame
    file = aiff.tagged(rendered(tmp_path), tmp_path / "old.aiff", old)
    assert aiff.tag_of(file) == id3.Tag(version=2)
    assert aiff.unsafe(file) == []


@pytest.mark.req("REQ-MST-13")
@pytest.mark.parametrize(
    ("picture", "said"),
    [
        (frame_header(marker=0xC2), "progressive"),
        (frame_header(width=1000), "1000 x 600"),
        (frame_header(colours=4), "CMYK"),
        (frame_header() + bytes(500_000), "500 KB"),
        (b"\x89PNG\r\n\x1a\n", "isn't a JPEG"),
        (b"\xff\xd8\xff\xda\x00\x04\x00\x00", "isn't a JPEG"),
    ],
)
def test_a_cover_that_older_players_cant_show_is_said(
    tmp_path: Path, picture: bytes, said: str
) -> None:
    tag = id3.write(id3.Tag(TEXTS, picture))
    found = aiff.unsafe(aiff.tagged(rendered(tmp_path), tmp_path / "new.aiff", tag))
    assert len(found) == 1 and said in found[0]


@pytest.mark.req("REQ-MST-12")
def test_a_cover_is_made_by_ffmpeg_as_a_small_baseline_square(tmp_path: Path) -> None:
    image = tmp_path / "cover.png"
    with pytest.raises(jpeg.CoverError, match="no artwork at"):
        jpeg.cover(FakeRunner(), image)
    image.write_bytes(b"an image")
    with pytest.raises(jpeg.CoverError, match="needs ffmpeg"):
        jpeg.cover(FakeRunner(), image)
    here = {"ffmpeg": "/bin/ffmpeg"}
    runner = FakeRunner(here, {"ffmpeg": Result(0, data=frame_header())})
    assert jpeg.cover(runner, image) == frame_header()
    asked = " ".join(runner.calls[0][0])
    assert re.search(r"-i \S+cover\.png .*scale=600:600\S* .*yuvj420p .*mjpeg pipe:1$", asked)
    broken = FakeRunner(here, {"ffmpeg": Result(1, stderr="Invalid data found")})
    with pytest.raises(jpeg.CoverError, match=r"can't read cover\.png as an image: Invalid data"):
        jpeg.cover(broken, image)


@pytest.mark.tools
@pytest.mark.req("REQ-MST-13")
def test_a_wide_png_becomes_a_cover_every_player_shows(tmp_path: Path) -> None:
    if shutil.which("ffmpeg") is None:
        pytest.skip("ffmpeg isn't installed")
    runner, image = SubprocessRunner(), tmp_path / "wide.png"
    made = runner.run(
        ["ffmpeg", "-f", "lavfi", "-i", "testsrc2=s=3000x2000", "-frames:v", "1", str(image)]
    )
    assert made.ok, made.stderr
    cover = jpeg.cover(runner, image)
    frame = jpeg.frame_of(cover)
    assert frame == jpeg.Frame(0xC0, 600, 600, 3) and jpeg.unsafe(cover) == []
