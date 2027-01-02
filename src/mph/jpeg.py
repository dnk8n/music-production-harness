"""A cover for a DJ's player (spec/components/mastering.md, REQ-MST-12 and REQ-MST-13),
and one for a page (spec/components/release.md, REQ-REL-06).

The first CDJ-2000 shows a JPEG of up to 800 x 800 pixels, and older players are said
to fail on a progressive one. ``cover`` makes any image into a square that is safe on
them, with ffmpeg; ``unsafe`` reads a JPEG's own header to say whether it is. ``large``
is the same square at its full size, for Bandcamp.
"""

from __future__ import annotations

import struct
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

from mph.proc import Runner

SIDE = 600  # pixels: under the 800 that a CDJ-2000 shows, and sharp on any of them
MOST_PIXELS = 800
MOST_BYTES = 500_000
QUALITY = "2"  # ffmpeg's scale, 2 (best) to 31
SQUARE = f"crop='min(iw,ih)':'min(iw,ih)',scale={SIDE}:{SIDE}:flags=lanczos"
LARGEST = 3000  # pixels: a page's cover, no larger than it was
SMALLEST = 1400  # and the least that Bandcamp takes
LARGE = (
    f"crop='min(iw,ih)':'min(iw,ih)',scale='min({LARGEST},iw)':'min({LARGEST},ih)':flags=lanczos"
)
AS_LARGE = (
    *("-vf", LARGE, "-frames:v", "1", "-pix_fmt", "yuvj444p", "-q:v", QUALITY),
    *("-c:v", "mjpeg", "-f", "mjpeg"),
)
AS_COVER = (
    *("-vf", SQUARE, "-frames:v", "1", "-pix_fmt", "yuvj420p", "-q:v", QUALITY),
    *("-c:v", "mjpeg", "-f", "mjpeg"),
)
MARK = 0xFF  # what comes before each of a JPEG's markers
START, SCAN = 0xD8, 0xDA  # the marker it starts with, and that of its picture's data
BASELINE = (0xC0, 0xC1)
FRAMES = frozenset({*range(0xC0, 0xD0)} - {0xC4, 0xC8, 0xCC})  # every sort of frame header
COLOURS = (1, 3)  # grey, or colour; four is a printer's CMYK
TOLD = (0xE1, 0xED)  # Exif and XMP, and IPTC: where and when a photo was taken, and with what


class CoverError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Frame:
    marker: int
    width: int
    height: int
    colours: int


def cover(runner: Runner, image: Path) -> bytes:
    """The middle square of an image as a baseline JPEG, 600 x 600."""
    return _made(runner, image, AS_COVER)


def large(runner: Runner, image: Path) -> bytes:
    """The middle square of an image as a JPEG at the size it has, up to 3000 x 3000. One
    that is such a JPEG already is left as it is, unless a camera wrote more in it than its
    picture: this one is made to be passed on."""
    if image.is_file() and _is_large(data := image.read_bytes()):
        return data
    return _made(runner, image, AS_LARGE)


def _is_large(data: bytes) -> bool:
    frame = frame_of(data)
    return (
        frame is not None
        and frame.width == frame.height <= LARGEST
        and frame.marker in BASELINE
        and frame.colours in COLOURS
        and not any(marker in TOLD for marker, _ in _segments(data))
    )


def _made(runner: Runner, image: Path, how: tuple[str, ...]) -> bytes:
    if not image.is_file():
        raise CoverError(f"there's no artwork at {image}")
    if runner.which("ffmpeg") is None:
        raise CoverError("making the artwork needs ffmpeg: run `mph install ffmpeg`")
    read = ["ffmpeg", "-nostdin", "-v", "error", "-i", str(image), "-map_metadata", "-1"]
    made = runner.capture([*read, *how, "pipe:1"])
    if not made.ok or not made.data:
        raise CoverError(f"ffmpeg can't read {image.name} as an image: {made.stderr.strip()[:200]}")
    return made.data


def _segments(data: bytes) -> Iterator[tuple[int, int]]:
    """A JPEG's segments before its picture's data: the marker of each, and where it is."""
    if data[:2] != bytes([MARK, START]):
        return
    at = 2
    while at + 4 <= len(data) and data[at] == MARK and data[at + 1] != SCAN:
        yield data[at + 1], at
        at += 2 + struct.unpack_from(">H", data, at + 2)[0]


def frame_of(data: bytes) -> Frame | None:
    """A JPEG's own frame header, or None when it hasn't got one."""
    for marker, at in _segments(data):
        if marker in FRAMES and at + 10 <= len(data):
            height, width, colours = struct.unpack_from(">HHB", data, at + 5)
            return Frame(marker, width, height, colours)
    return None


def unsafe(data: bytes) -> list[str]:
    """What would keep a player from showing the picture."""
    frame = frame_of(data)
    if frame is None:
        return ["its artwork isn't a JPEG"]
    found = []
    if frame.marker not in BASELINE:
        found.append("its artwork is a progressive JPEG, which older players can't show")
    if max(frame.width, frame.height) > MOST_PIXELS:
        found.append(f"its artwork is {frame.width} x {frame.height}, over {MOST_PIXELS} x 800")
    if frame.colours not in COLOURS:
        found.append("its artwork is in a printer's colours (CMYK)")
    if len(data) > MOST_BYTES:
        found.append(f"its artwork is {len(data) // 1000} KB, over {MOST_BYTES // 1000}")
    return found
