"""Renoise songs as files (spec/components/release.md, REQ-REL-11)."""

from __future__ import annotations

import io
import zipfile
from pathlib import Path

import pytest

from mph import xrns

SAMPLE = "SampleData/Instrument08 (organ)/Sample00 (organ C-2).flac"


def song(path: Path, *addresses: str, text: str = "") -> Path:
    """A song as Renoise saves one: each sample's address in its text, and a sample."""
    said = "".join(f"<Sample><FileName>{a}</FileName></Sample>" for a in addresses)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as made:
        made.writestr("Song.xml", f"<RenoiseSong><Name>a/b</Name>{said}{text}</RenoiseSong>")
        made.writestr(SAMPLE, b"fLaC and its sound", zipfile.ZIP_STORED)
    return path


@pytest.mark.req("REQ-REL-11")
@pytest.mark.parametrize(
    ("address", "left"),
    [
        ("//File:/Users/someone/Library/Application Support/x/organ/36.wav", "//File:36.wav"),
        ("//File:C:\\Users\\someone\\36 &amp; more.wav", "//File:36 &amp; more.wav"),
        ("/home/someone/36.wav", "36.wav"),
        ("//File:36.wav", "//File:36.wav"),  # nothing to take out
        ("36.wav", "36.wav"),
        ("", ""),
    ],
)
def test_a_songs_samples_keep_their_names_and_lose_their_folders(
    tmp_path: Path, address: str, left: str
) -> None:
    text = "<Path>of/a/plug-in</Path>"  # what isn't a sample's address stays
    made = song(tmp_path / "Night.xrns", address, address, text=text)
    before = made.read_bytes()
    with zipfile.ZipFile(made) as old:
        packed = [(f.filename, f.date_time, f.compress_type) for f in old.infolist()]
    with zipfile.ZipFile(io.BytesIO(xrns.without_folders(made))) as new:
        assert new.testzip() is None
        assert new.read("Song.xml").decode() == (
            f"<RenoiseSong><Name>a/b</Name><Sample><FileName>{left}</FileName></Sample>"
            f"<Sample><FileName>{left}</FileName></Sample>{text}</RenoiseSong>"
        )
        assert new.read(SAMPLE) == b"fLaC and its sound"
        assert [(f.filename, f.date_time, f.compress_type) for f in new.infolist()] == packed
    assert made.read_bytes() == before  # the user's own stays whole
