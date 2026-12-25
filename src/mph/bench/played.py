"""The sound files a take played, and those that mph made them from
(spec/components/feedback.md, REQ-FBK-09; spec/components/release.md, REQ-REL-11).

A take's report says which voice played which sound, by its hash, and the catalogue says
where that is now and how mph made it. Each has a name of its own in the take's bundle,
which is the one its code reads it by.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph.bench import scd as code
from mph.catalogue import provenance

FOLDER = "samples"
FROM = "from"  # in a voice's folder: what the sound it played was made from
ASSET_HASH = re.compile(r"[0-9a-f]{64}\Z")  # a catalogue sound's hash (BLAKE2b-256)


@dataclass(frozen=True, slots=True)
class File:
    """One sound file."""

    voice: str
    name: str  # in the take's bundle
    digest: str
    sound: str  # as the take's report, or the catalogue, calls it
    path: Path | None  # where it is now, or None when it isn't on this computer
    licence: str = ""  # as the report has it
    origin: bool = False  # what the voice played was made from this one


def plays_a_file(entry: Mapping[str, Any]) -> bool:
    """A kit entry for a sound file: it names the file in the bundle, or, in a
    report from before that, its hash is a catalogue sound's. A plug-in's patch
    has a hash of its own, and a synth none."""
    return "file" in entry or bool(ASSET_HASH.match(str(entry.get("hash") or "")))


def files(report: Mapping[str, Any], conn: sqlite3.Connection | None, data_dir: Path) -> list[File]:
    """Each voice's sound file, followed by those that it was made from."""
    found: list[File] = []
    for kit in (k for k in report.get("kit", ()) if plays_a_file(k)):
        voice, digest = str(kit["voice"]), str(kit["hash"])
        path = _here(conn, data_dir, digest)
        name = str(kit.get("file") or code.sample_file(voice, str(path or kit["sound"])))
        licence = str(kit.get("licence", "?"))
        found.append(File(voice, name, digest, str(kit["sound"]), path, licence))
        if conn is not None:
            found += _made_from(conn, data_dir, voice, digest)
    return found


def _here(conn: sqlite3.Connection | None, data_dir: Path, digest: str) -> Path | None:
    path = provenance.locate(conn, data_dir, digest) if conn is not None else None
    return path if path is not None and path.is_file() else None


def _made_from(conn: sqlite3.Connection, data_dir: Path, voice: str, digest: str) -> Iterator[File]:
    """The files that mph made a sound from, however many steps back."""
    names: set[str] = set()
    for node in _ancestors(conn, digest):
        path = _here(conn, data_dir, node.digest)
        file = path or Path(node.label)
        name = f"{FOLDER}/{voice}/{FROM}/{file.name}"
        if name in names:  # two files of that name
            name = f"{FOLDER}/{voice}/{FROM}/{file.stem} {node.digest[:8]}{file.suffix}"
        names.add(name)
        yield File(voice, name, node.digest, node.label, path, origin=True)


def _ancestors(conn: sqlite3.Connection, digest: str) -> Iterator[provenance.Node]:
    seen: set[str] = set()
    todo = list(provenance.lineage_tree(conn, digest).inputs)
    while todo:
        node = todo.pop(0)
        if node.digest not in seen:
            seen.add(node.digest)
            yield node
            todo += node.inputs
