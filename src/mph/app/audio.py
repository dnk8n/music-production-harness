"""Audio for Booth's player (spec/components/companion-app.md, REQ-APP-19).

Booth serves only sounds the catalogue knows by hash and files a render's
own report lists (REQ-BRW-01, REQ-FBK-05), so no path from the browser ever
reaches the filesystem. A file the browser plays as stored is streamed from
disk with byte ranges. AIFF, which browsers can't play, is decoded by ffmpeg
into memory, never to disk (REQ-BRW-03, REQ-AUD-01), and the decodes are
kept up to a total size, least recently played first out, so seeking a long
take doesn't decode it again.
"""

from __future__ import annotations

import re
import threading
from collections import OrderedDict
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path

from mph.proc import Runner

NATIVE = {
    ".wav": "audio/wav",
    ".mp3": "audio/mpeg",
    ".m4a": "audio/mp4",
    ".flac": "audio/flac",
    ".ogg": "audio/ogg",
}
DECODED = "audio/wav"
DECODE_TO_WAV = ("-c:a", "pcm_f32le", "-f", "wav", "-")  # float, native rate, to a pipe
DECODE_CACHE_MB = 512  # REQ-APP-19
RANGE = re.compile(r"^bytes=(\d*)-(\d*)$")


def native_type(path: Path) -> str | None:
    """The type to send a file as, if a browser plays it as stored."""
    return NATIVE.get(path.suffix.lower())


@dataclass(frozen=True, slots=True)
class Slice:
    """What to send of a body in memory: all of it, a range, or nothing."""

    status: HTTPStatus
    start: int = 0
    end: int = 0  # exclusive
    size: int = 0

    @property
    def headers(self) -> dict[str, str]:
        found = {"Accept-Ranges": "bytes", "Cache-Control": "no-store"}
        if self.status == HTTPStatus.PARTIAL_CONTENT:
            found["Content-Range"] = f"bytes {self.start}-{self.end - 1}/{self.size}"
        elif self.status == HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE:
            found["Content-Range"] = f"bytes */{self.size}"
        return found


def slice_of(range_header: str | None, size: int) -> Slice:
    """The whole body, or the one range asked for: browsers seek with ranges.
    A range that doesn't parse is ignored, as RFC 9110 allows."""
    whole = Slice(HTTPStatus.OK, 0, size, size)
    match = RANGE.match(range_header or "")
    if match is None:
        return whole
    first, last = match.groups()
    if not first and not last:
        return whole
    if not first:  # the last N bytes
        start, end = max(0, size - int(last)), size
    else:
        start = int(first)
        end = min(size, int(last) + 1) if last else size
    if start >= size or start >= end:
        return Slice(HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE, size=size)
    return Slice(HTTPStatus.PARTIAL_CONTENT, start, end, size)


class Decodes:
    """AIFF decodes kept in memory up to ``limit`` bytes in all, least
    recently played first out; a decode bigger than the limit serves its
    request and isn't kept (REQ-APP-19)."""

    def __init__(self, runner: Runner, limit: int = DECODE_CACHE_MB * 1024 * 1024) -> None:
        self._runner = runner
        self._limit = limit
        self._kept: OrderedDict[str, bytes] = OrderedDict()
        self._size = 0
        self._lock = threading.Lock()

    @property
    def size(self) -> int:
        with self._lock:
            return self._size

    def get(self, key: str, path: Path) -> bytes | None:
        """The decode of ``path``, kept under ``key``; None if ffmpeg can't."""
        with self._lock:
            if key in self._kept:
                self._kept.move_to_end(key)
                return self._kept[key]
        result = self._runner.capture(
            ["ffmpeg", "-nostdin", "-v", "error", "-i", str(path), *DECODE_TO_WAV]
        )
        if not result.ok or not result.data:
            return None
        self._keep(key, result.data)
        return result.data

    def _keep(self, key: str, data: bytes) -> None:
        if len(data) > self._limit:
            return
        with self._lock:
            if key in self._kept:
                return
            self._kept[key] = data
            self._size += len(data)
            while self._size > self._limit:
                _, dropped = self._kept.popitem(last=False)
                self._size -= len(dropped)
