"""Renoise songs as files (spec/components/release.md, REQ-REL-11).

A song is a zip: ``Song.xml`` says all that it is, and its samples are beside that as FLAC
files. Renoise also writes down where it loaded each sample from, the user's home folder and
all, and shows that to nobody: ``<FileName>//File:/Users/someone/Music/kick.wav</FileName>``.
``without_folders`` takes it out of a song that is to be passed on.
"""

from __future__ import annotations

import io
import re
import zipfile
from copy import copy
from pathlib import Path

SUFFIX = ".xrns"
TEXT = "Song.xml"
# All of a sample's address but its name. What Renoise starts one with stays, where there is
# any, so that an address without a folder is left as it is.
FOLDER = re.compile(rb"(<FileName>(?://File:)?+)[^<]*[/\\]")


def without_samples(song: Path) -> bool:
    """Whether a file is a Renoise song that has no samples inside."""
    try:
        with zipfile.ZipFile(song) as inside:
            return inside.namelist() == [TEXT]
    except (OSError, zipfile.BadZipFile):
        return False


def without_folders(song: Path) -> bytes:
    """The song with the name of each file that a sample came from, and not its folder. Its
    samples, and all else that it says, are as they were."""
    cleaned = io.BytesIO()
    with zipfile.ZipFile(song) as old, zipfile.ZipFile(cleaned, "w") as new:
        for file in old.infolist():
            data = old.read(file)
            if file.filename == TEXT:
                data = FOLDER.sub(rb"\1", data)
            new.writestr(copy(file), data)  # packed as it was
    return cleaned.getvalue()
