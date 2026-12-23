"""ID3v2.3 tags: what a DJ's player shows of a file (spec/components/mastering.md,
REQ-MST-12).

Version 2.3, plain: no padding, no extended header, nothing scrambled. Each text is in
Latin-1 where it can be, which every player reads, and in UTF-16 where it can't.
``read`` reads back what ``write`` writes, and enough of 2.4 to say what is in a file
that another program tagged. Of a tag in the older 2.2, whose frames are laid out in
another way, it says only that it is one.
"""

from __future__ import annotations

import struct
from collections.abc import Mapping
from dataclasses import dataclass, field

VERSION = 3  # ID3v2.3
HEAD = struct.Struct(">3sBBB4s")  # "ID3", its version and revision, flags, and its size
FRAME = struct.Struct(">4sI2s")
LATIN, WIDE = 0, 1  # how a text is written
ENCODINGS = {LATIN: "latin-1", WIDE: "utf-16", 2: "utf-16-be", 3: "utf-8"}
LANGUAGE = b"eng"
FRONT_COVER = 3
JPEG = b"image/jpeg"
COMMENT, PICTURE = "COMM", "APIC"
SYNCSAFE_BITS = 7  # the tag's size has seven bits to a byte


class TagError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Tag:
    texts: Mapping[str, str] = field(default_factory=dict)  # by frame, such as TIT2
    artwork: bytes = b""  # a JPEG
    version: int = VERSION


def write(tag: Tag) -> bytes:
    """The tag's bytes, its frames in the order it gives them, the picture last."""
    frames = [_frame(name, _text(name, said)) for name, said in tag.texts.items() if said]
    if tag.artwork:
        said = bytes([LATIN]) + JPEG + b"\0" + bytes([FRONT_COVER]) + b"\0"
        frames.append(_frame(PICTURE, said + tag.artwork))
    body = b"".join(frames)
    return HEAD.pack(b"ID3", VERSION, 0, 0, _syncsafe(len(body))) + body


def _frame(name: str, body: bytes) -> bytes:
    return FRAME.pack(name.encode("ascii"), len(body), b"\0\0") + body


def _text(name: str, said: str) -> bytes:
    """A frame's text: a comment also says its language and has an empty title."""
    try:
        kind, written, nothing = LATIN, said.encode("latin-1"), b"\0"
    except UnicodeEncodeError:
        kind, written, nothing = WIDE, _wide(said), _wide("") + b"\0\0"
    return bytes([kind]) + (LANGUAGE + nothing if name == COMMENT else b"") + written


def _wide(said: str) -> bytes:
    return b"\xff\xfe" + said.encode("utf-16-le")


def _syncsafe(size: int) -> bytes:
    return bytes((size >> SYNCSAFE_BITS * n) & 0x7F for n in (3, 2, 1, 0))


def _from_syncsafe(size: bytes) -> int:
    return sum(byte << SYNCSAFE_BITS * n for byte, n in zip(size, (3, 2, 1, 0), strict=True))


def read(data: bytes) -> Tag:
    if len(data) < HEAD.size or data[:3] != b"ID3":
        raise TagError("its tag isn't an ID3 one")
    _, version, _, _, size = HEAD.unpack_from(data)
    if version < VERSION:
        return Tag(version=version)
    end = min(len(data), HEAD.size + _from_syncsafe(size))
    texts, artwork, at = {}, b"", HEAD.size
    while at + FRAME.size <= end and data[at] != 0:  # a zero starts the padding
        name, length, _ = FRAME.unpack_from(data, at)
        if version > VERSION:
            length = _from_syncsafe(data[at + 4 : at + 8])
        body = data[at + FRAME.size : at + FRAME.size + length]
        if name == PICTURE.encode():
            artwork = _picture(body)
        elif name[:1] == b"T" or name == COMMENT.encode():
            texts[name.decode("ascii")] = _said(name.decode("ascii"), body)
        at += FRAME.size + length
    return Tag(texts, artwork, version)


def _said(name: str, body: bytes) -> str:
    if not body:
        return ""
    kind, said = body[0], body[1:]
    if name == COMMENT:
        said = _after_a_null(kind, said[len(LANGUAGE) :])
    return said.decode(ENCODINGS.get(kind, "latin-1"), "replace").rstrip("\0")


def _after_a_null(kind: int, body: bytes) -> bytes:
    """What follows the first text of a frame that holds two."""
    wide = kind in (WIDE, 2)
    width = 2 if wide else 1
    for at in range(0, len(body), width):
        if body[at : at + width] == b"\0" * width:
            return body[at + width :]
    return b""


def _picture(body: bytes) -> bytes:
    kind = body[0]
    kind_and_picture = body[1:].split(b"\0", 1)[-1]  # past what sort of image it is
    return _after_a_null(kind, kind_and_picture[1:])
