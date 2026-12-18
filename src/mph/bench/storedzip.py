"""A zip written as it is sent (spec/components/feedback.md, REQ-FBK-09).

The listening page sends a take's bundle as one zip. Its files are stored, not
compressed: audio hardly compresses, and storing costs no time. Each file's
size is taken when its member is made, and its CRC is read from the file just
before it is sent, so both go in its own header: the zip needs no data
descriptors after its files (which some unzip tools can't read after a stored
file), and its length is known before the first byte is sent, so the browser
can show how far along it is. A file that changes in the meantime (to another
size, or to other bytes as it is sent) stops the zip short with an error: the
download fails rather than hold a file that its header doesn't match. ZIP64
records are written where a size or an offset is too big for the plain ones.
"""

from __future__ import annotations

import struct
import zlib
from collections.abc import Iterator, Sequence
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Protocol

CHUNK = 1 << 20
LIMIT = 0xFFFFFFFF  # a plain field holding this says "see the ZIP64 record"
MAX_ENTRIES = 0xFFFF
UTF8_NAMES = 0x0800
STORED = 0
VERSION = 20  # 2.0: plain files and folders
VERSION_ZIP64 = 45
MADE_ON_UNIX = 3 << 8
FILE_MODE = 0o100644 << 16  # a plain file, readable by all
ZIP64_EXTRA = 0x0001
LOCAL = b"PK\x03\x04"
CENTRAL = b"PK\x01\x02"
END = b"PK\x05\x06"
END_ZIP64 = b"PK\x06\x06"
LOCATOR_ZIP64 = b"PK\x06\x07"
END_ZIP64_SIZE = 44  # the record's length after its first two fields
DOS_EPOCH = 1980


class ZipError(OSError):
    pass


class Sink(Protocol):
    """Where a zip is written: a file, or a socket that can't seek."""

    def write(self, data: bytes, /) -> object: ...


@dataclass(frozen=True, slots=True)
class Member:
    """One file of the zip: read from ``path``, or ``data`` itself. Its size is
    taken when it is made, so the zip's length can be given before it is sent."""

    name: str
    path: Path | None = None
    data: bytes = b""
    size: int = -1  # left out: the file's size now

    def __post_init__(self) -> None:
        if self.size < 0:
            now = self.path.stat().st_size if self.path is not None else len(self.data)
            object.__setattr__(self, "size", now)  # frozen: set once, here

    def chunks(self) -> Iterator[bytes]:
        """The member's bytes, a piece at a time: no more than its size, and an
        error if the file is now longer or shorter."""
        if self.path is None:
            yield self.data
            return
        left = self.size
        with self.path.open("rb") as file:  # read-only
            while left and (chunk := file.read(min(CHUNK, left))):
                left -= len(chunk)
                yield chunk
            if left or file.read(1):
                raise ZipError(f"{self.name} changed while the zip was being sent")

    def crc(self) -> int:
        found = 0
        for chunk in self.chunks():
            found = zlib.crc32(chunk, found)
        return found


def dos_time(when: datetime) -> tuple[int, int]:
    """(time, date) as a zip header holds them, to two seconds."""
    when = max(when, datetime(DOS_EPOCH, 1, 1, tzinfo=when.tzinfo))
    return (
        (when.hour << 11) | (when.minute << 5) | (when.second // 2),
        ((when.year - DOS_EPOCH) << 9) | (when.month << 5) | when.day,
    )


def _local(name: bytes, size: int, crc: int, stamp: tuple[int, int]) -> bytes:
    big = size >= LIMIT
    extra = struct.pack("<HHQQ", ZIP64_EXTRA, 16, size, size) if big else b""
    small = LIMIT if big else size
    fields = (VERSION_ZIP64 if big else VERSION, UTF8_NAMES, STORED, *stamp, crc, small, small)
    return LOCAL + struct.pack("<HHHHHIIIHH", *fields, len(name), len(extra)) + name + extra


def _central(name: bytes, size: int, crc: int, offset: int, stamp: tuple[int, int]) -> bytes:
    wide = [size, size] if size >= LIMIT else []
    wide += [offset] if offset >= LIMIT else []
    extra = struct.pack(f"<HH{len(wide)}Q", ZIP64_EXTRA, 8 * len(wide), *wide) if wide else b""
    version = VERSION_ZIP64 if wide else VERSION
    small = min(size, LIMIT)
    head = (MADE_ON_UNIX | version, version, UTF8_NAMES, STORED, *stamp, crc, small, small)
    rest = (len(name), len(extra), 0, 0, 0, FILE_MODE, min(offset, LIMIT))
    return CENTRAL + struct.pack("<HHHHHHIIIHHHHHII", *head, *rest) + name + extra


def _end(count: int, size: int, offset: int) -> bytes:
    """The end of the central directory, with its ZIP64 records where needed."""
    plain = struct.pack(
        "<HHHHIIH", 0, 0, min(count, MAX_ENTRIES), min(count, MAX_ENTRIES),
        min(size, LIMIT), min(offset, LIMIT), 0,
    )  # fmt: skip
    if count < MAX_ENTRIES and size < LIMIT and offset < LIMIT:
        return END + plain
    record = struct.pack(
        "<QHHIIQQQQ", END_ZIP64_SIZE, MADE_ON_UNIX | VERSION_ZIP64, VERSION_ZIP64, 0, 0,
        count, count, size, offset,
    )  # fmt: skip
    locator = struct.pack("<IQI", 0, offset + size, 1)
    return END_ZIP64 + record + LOCATOR_ZIP64 + locator + END + plain


def length(members: Sequence[Member]) -> int:
    """The zip's length in bytes, before it is written."""
    offset, central = 0, 0
    for member in members:
        name, size = member.name.encode(), member.size
        central += len(_central(name, size, 0, offset, (0, 0)))
        offset += len(_local(name, size, 0, (0, 0))) + size
    return offset + central + len(_end(len(members), central, offset))


def write(members: Sequence[Member], stream: Sink, when: datetime) -> int:
    """Writes the zip to ``stream``, which needn't seek; returns its length."""
    stamp = dos_time(when)
    offset, central = 0, []
    for member in members:
        name, size, crc = member.name.encode(), member.size, member.crc()
        header = _local(name, size, crc, stamp)
        stream.write(header)
        sent, check = 0, 0
        for chunk in member.chunks():
            stream.write(chunk)
            sent, check = sent + len(chunk), zlib.crc32(chunk, check)
        if (sent, check) != (size, crc):  # its header says otherwise: stop the zip short
            raise ZipError(f"{member.name} changed while the zip was being sent")
        central.append(_central(name, size, crc, offset, stamp))
        offset += len(header) + size
    directory = b"".join(central)
    end = _end(len(members), len(directory), offset)
    stream.write(directory + end)
    return offset + len(directory) + len(end)
