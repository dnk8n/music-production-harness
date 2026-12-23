"""An AIFF file's chunks, and the tag in it (spec/components/mastering.md, REQ-MST-12
and REQ-MST-13).

An AIFF is a list of chunks inside one ``FORM``: ``COMM`` says how the sound is
stored, ``SSND`` holds it, and ``ID3 `` holds what a player shows. ``tagged`` copies a
file with a tag of its own, the sound copied byte for byte. ``unsafe`` says what would
keep a club player from playing a file or showing its cover.
"""

from __future__ import annotations

import hashlib
import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO

from mph import id3, jpeg

HEAD = struct.Struct(">4sI")  # a chunk's name, and how many bytes follow
STORED = struct.Struct(">hIhHQ")  # COMM: channels, frames, bits, and the rate as a float
TAG = b"ID3 "
SOUND = b"SSND"
FORMAT = b"COMM"
FORM_TYPE = b"AIFF"  # AIFC, its compressed kin, is one that a player may refuse
PIECE = 1 << 20  # bytes copied at a time
RATES = (44_100, 48_000)  # what every CDJ since the first CDJ-2000 plays
DEPTHS = (16, 24)
CHANNELS = 2
EXPONENT_BIAS = 16383 + 63  # an 80-bit float's, as COMM writes the rate


class AiffError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Chunk:
    name: bytes
    at: int  # where its bytes start
    size: int  # how many, without the byte that pads an odd one


@dataclass(frozen=True, slots=True)
class Sound:
    channels: int
    frames: int
    bits: int
    rate: int

    @property
    def seconds(self) -> float:
        return self.frames / self.rate


def chunks(path: Path) -> list[Chunk]:
    """The file's chunks, in their order."""
    with path.open("rb") as file:
        name, size = _head(file, path)
        kind = file.read(4)
        if name != b"FORM" or kind != FORM_TYPE:
            what = kind.decode("ascii", "replace") if name == b"FORM" else "no FORM"
            raise AiffError(f"{path.name} isn't a plain AIFF ({what})")
        return list(_chunks(file, path, end=HEAD.size + size))


def _chunks(file: BinaryIO, path: Path, end: int) -> Iterator[Chunk]:
    at = HEAD.size + 4
    while at + HEAD.size <= end:
        file.seek(at)
        name, size = _head(file, path)
        yield Chunk(name, at + HEAD.size, size)
        at += HEAD.size + size + size % 2


def _head(file: BinaryIO, path: Path) -> tuple[bytes, int]:
    read = file.read(HEAD.size)
    if len(read) < HEAD.size:
        raise AiffError(f"{path.name} ends in the middle of a chunk")
    name, size = HEAD.unpack(read)
    return bytes(name), int(size)


def sound(path: Path) -> Sound:
    """How the file's sound is stored, from its COMM chunk."""
    found = next((c for c in chunks(path) if c.name == FORMAT), None)
    if found is None:
        raise AiffError(f"{path.name} has no COMM chunk")
    with path.open("rb") as file:
        file.seek(found.at)
        said = file.read(STORED.size)
    if len(said) < STORED.size:
        raise AiffError(f"{path.name} ends in the middle of a chunk")
    channels, frames, bits, exponent, mantissa = STORED.unpack(said)
    return Sound(channels, frames, bits, round(mantissa * 2.0 ** (exponent - EXPONENT_BIAS)))


def sound_hash(path: Path) -> str:
    """The hash of the sound alone, whatever tag is beside it."""
    found = next((c for c in chunks(path) if c.name == SOUND), None)
    if found is None:
        raise AiffError(f"{path.name} has no sound in it")
    digest = hashlib.blake2b(digest_size=32)
    with path.open("rb") as file:
        for piece in _pieces(file, found.at, found.size):
            digest.update(piece)
    return digest.hexdigest()


def _pieces(file: BinaryIO, at: int, size: int) -> Iterator[bytes]:
    file.seek(at)
    left = size
    while left and (piece := file.read(min(PIECE, left))):
        left -= len(piece)
        yield piece


def tagged(source: Path, target: Path, tag: bytes) -> Path:
    """Copies ``source`` to ``target`` with ``tag`` as its only tag, last in the file,
    where taggers put it. Every other chunk is copied as it is."""
    kept = [c for c in chunks(source) if c.name.upper() != TAG]
    sizes = [*(c.size for c in kept), len(tag)]
    whole = 4 + sum(HEAD.size + size + size % 2 for size in sizes)
    target.parent.mkdir(parents=True, exist_ok=True)
    with source.open("rb") as old, target.open("wb") as new:
        new.write(HEAD.pack(b"FORM", whole) + FORM_TYPE)
        for chunk in kept:
            new.write(HEAD.pack(chunk.name, chunk.size))
            for piece in _pieces(old, chunk.at, chunk.size):
                new.write(piece)
            new.write(b"\0" * (chunk.size % 2))
        new.write(HEAD.pack(TAG, len(tag)) + tag + b"\0" * (len(tag) % 2))
    return target


def tag_of(path: Path) -> id3.Tag | None:
    """The tag in the file, read back, or None when it has none."""
    found = [c for c in chunks(path) if c.name.upper() == TAG]
    if not found:
        return None
    if len(found) > 1:
        raise AiffError(f"{path.name} has {len(found)} tags in it")
    with path.open("rb") as file:
        file.seek(found[0].at)
        return id3.read(file.read(found[0].size))


def unsafe(path: Path) -> list[str]:
    """What would stop a CDJ-2000 or a CDJ-900, or any later player, from playing the
    file or showing its cover; nothing when it is safe on them all."""
    try:
        kept, tag = sound(path), tag_of(path)
    except (AiffError, id3.TagError) as exc:
        return [str(exc)]
    found = []
    if kept.rate not in RATES:
        found.append(f"it is at {kept.rate} Hz, and they play 44.1 and 48 kHz")
    if kept.bits not in DEPTHS:
        found.append(f"it is {kept.bits}-bit, and they play 16 and 24")
    if kept.channels != CHANNELS:
        found.append(f"it has {kept.channels} channels, and they play stereo")
    if tag is not None and tag.artwork:
        found += jpeg.unsafe(tag.artwork)
    return found
