"""Audio for Booth's player: byte ranges, and AIFF decodes kept within a
size (REQ-APP-19)."""

from __future__ import annotations

from collections.abc import Sequence
from http import HTTPStatus
from pathlib import Path

import pytest

from mph.app import audio
from mph.proc import Result
from tests.fakes import FakeRunner

SIZE = 1000


@pytest.mark.req("REQ-APP-19")
@pytest.mark.parametrize(
    ("asked", "status", "start", "end"),
    [
        (None, HTTPStatus.OK, 0, SIZE),
        ("bytes=0-99", HTTPStatus.PARTIAL_CONTENT, 0, 100),
        ("bytes=900-", HTTPStatus.PARTIAL_CONTENT, 900, SIZE),
        ("bytes=-100", HTTPStatus.PARTIAL_CONTENT, 900, SIZE),
        ("bytes=990-5000", HTTPStatus.PARTIAL_CONTENT, 990, SIZE),
        ("bytes=-", HTTPStatus.OK, 0, SIZE),
        ("bytes=0-1,5-9", HTTPStatus.OK, 0, SIZE),  # several ranges: the whole file
        ("pages=1-2", HTTPStatus.OK, 0, SIZE),
    ],
)
def test_the_player_seeks_with_byte_ranges(
    asked: str | None, status: HTTPStatus, start: int, end: int
) -> None:
    found = audio.slice_of(asked, SIZE)
    assert (found.status, found.start, found.end) == (status, start, end)
    assert found.headers["Accept-Ranges"] == "bytes"
    if status == HTTPStatus.PARTIAL_CONTENT:
        assert found.headers["Content-Range"] == f"bytes {start}-{end - 1}/{SIZE}"


@pytest.mark.req("REQ-APP-19")
@pytest.mark.parametrize("asked", ["bytes=1000-", "bytes=5-2"])
def test_a_range_outside_the_file_is_refused(asked: str) -> None:
    found = audio.slice_of(asked, SIZE)
    assert found.status == HTTPStatus.REQUESTED_RANGE_NOT_SATISFIABLE
    assert found.headers["Content-Range"] == f"bytes */{SIZE}"


@pytest.mark.req("REQ-APP-19")
def test_only_files_the_browser_plays_as_stored_are_streamed() -> None:
    assert audio.native_type(Path("take.WAV")) == "audio/wav"
    assert audio.native_type(Path("take.flac")) == "audio/flac"
    assert audio.native_type(Path("take.aiff")) is None


def decoding(sizes: dict[str, int]) -> FakeRunner:
    def decode(argv: Sequence[str]) -> Result:
        name = Path(argv[argv.index("-i") + 1]).name
        return Result(0, data=b"x" * sizes[name]) if name in sizes else Result(1, stderr="bad")

    return FakeRunner(responses={"ffmpeg": decode})


@pytest.mark.req("REQ-APP-19")
def test_decodes_are_kept_up_to_a_total_size_least_recently_played_first_out() -> None:
    runner = decoding({"a.aif": 40, "b.aif": 40, "c.aif": 40})
    kept = audio.Decodes(runner, limit=100)
    assert kept.get("a", Path("a.aif")) == b"x" * 40
    kept.get("b", Path("b.aif"))
    kept.get("a", Path("a.aif"))  # played again: kept, not decoded again
    assert len(runner.calls) == 2
    kept.get("c", Path("c.aif"))  # 120 bytes: b, played least recently, goes
    assert kept.size == 80
    kept.get("b", Path("b.aif"))
    assert len(runner.calls) == 4
    assert runner.calls[0][0][:2] == ("ffmpeg", "-nostdin")
    assert runner.calls[0][0][-5:] == audio.DECODE_TO_WAV  # to a pipe, never to disk


@pytest.mark.req("REQ-APP-19")
def test_a_decode_bigger_than_the_cache_serves_its_request_and_is_not_kept() -> None:
    runner = decoding({"long.aif": 200})
    kept = audio.Decodes(runner, limit=100)
    assert kept.get("long", Path("long.aif")) == b"x" * 200
    assert kept.size == 0
    assert kept.get("bad", Path("other.aif")) is None  # ffmpeg couldn't
