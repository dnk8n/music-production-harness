"""A zip written as it is sent (spec/components/feedback.md, REQ-FBK-09)."""

from __future__ import annotations

import io
import struct
import zipfile
from datetime import UTC, datetime
from pathlib import Path

import pytest

from mph.bench import storedzip
from mph.bench.storedzip import Member

WHEN = datetime(2026, 12, 12, 21, 3, 7, tzinfo=UTC)


class Socket:
    """A stream that can't seek or tell, as a web server's is."""

    def __init__(self) -> None:
        self.sent = bytearray()

    def write(self, data: bytes, /) -> int:
        self.sent += data
        return len(data)


@pytest.mark.req("REQ-FBK-09")
def test_a_zip_is_written_as_it_is_sent_and_reads_back(tmp_path: Path) -> None:
    (tmp_path / "stem.wav").write_bytes(bytes(range(256)) * 5000)
    members = [
        Member("Take (club)/README.md", data="Héllo\n".encode()),
        Member("Take (club)/stems/bass.wav", tmp_path / "stem.wav"),
        Member("Take (club)/empty.txt"),
    ]
    out = Socket()
    length = storedzip.write(members, out, WHEN)
    assert length == len(out.sent) == storedzip.length(members)  # known before it is sent
    with zipfile.ZipFile(io.BytesIO(bytes(out.sent))) as made:
        assert made.testzip() is None  # every CRC holds
        assert made.namelist() == [m.name for m in members]
        infos = made.infolist()
        assert {i.compress_type for i in infos} == {zipfile.ZIP_STORED}
        assert all(i.flag_bits == storedzip.UTF8_NAMES for i in infos)  # no data descriptors
        assert infos[0].date_time == (2026, 12, 12, 21, 3, 6)  # to two seconds
        assert made.read("Take (club)/stems/bass.wav") == (tmp_path / "stem.wav").read_bytes()
        assert made.read("Take (club)/README.md").decode() == "Héllo\n"


@pytest.mark.req("REQ-FBK-09")
@pytest.mark.parametrize("now", [b"x" * 9, b"x" * 3, b"y" * 5], ids=["longer", "shorter", "same"])
def test_a_file_that_changes_while_it_is_sent_spoils_the_zip_loudly(
    tmp_path: Path, now: bytes
) -> None:
    changes = tmp_path / "changes.wav"
    changes.write_bytes(b"x" * 5)

    class Racing(Member):
        def crc(self) -> int:  # the file changes after its CRC is read, before it is sent
            found = super().crc()
            changes.write_bytes(now)
            return found

    members = [Racing("a.wav", changes)]  # its size as the zip's length was given
    out = Socket()
    with pytest.raises(storedzip.ZipError, match=r"a\.wav changed while the zip was being sent"):
        storedzip.write(members, out, WHEN)
    assert len(out.sent) < storedzip.length(members)  # cut short: the download fails


@pytest.mark.req("REQ-FBK-09")
def test_a_member_keeps_the_size_its_file_had_when_it_was_made(tmp_path: Path) -> None:
    grows = tmp_path / "grows.wav"
    grows.write_bytes(b"x" * 5)
    member = Member("a.wav", grows)
    given = storedzip.length([member])
    grows.write_bytes(b"x" * 9)
    assert member.size == 5 and storedzip.length([member]) == given
    assert Member("b.wav", grows).size == 9 and Member("c", data=b"abc").size == 3
    with pytest.raises(storedzip.ZipError, match="changed"):
        storedzip.write([member], Socket(), WHEN)  # before any of it is sent


@pytest.mark.req("REQ-FBK-09")
def test_zip64_records_hold_what_the_plain_fields_cant() -> None:
    big = storedzip.LIMIT + 10
    local = storedzip._local(b"big.wav", big, 7, (0, 0))
    fields = struct.unpack_from("<4sHHHHHIIIHH", local)
    assert fields[1] == storedzip.VERSION_ZIP64 and fields[7:9] == (storedzip.LIMIT,) * 2
    assert struct.unpack_from("<HHQQ", local, 30 + len(b"big.wav")) == (1, 16, big, big)
    central = storedzip._central(b"late.wav", 3, 7, big, (0, 0))
    head = struct.unpack_from("<4sHHHHHHIIIHHHHHII", central)
    assert head[8:10] == (3, 3) and head[-1] == storedzip.LIMIT  # only the offset is too big
    assert struct.unpack_from("<HHQ", central, 46 + len(b"late.wav")) == (1, 8, big)
    many = [Member(f"m/{n}", data=b"x") for n in range(storedzip.MAX_ENTRIES + 1)]
    out = Socket()
    storedzip.write(many, out, WHEN)
    assert storedzip.END_ZIP64 in out.sent[-200:]
    with zipfile.ZipFile(io.BytesIO(bytes(out.sent))) as made:
        assert len(made.infolist()) == storedzip.MAX_ENTRIES + 1
        assert made.read(f"m/{storedzip.MAX_ENTRIES}") == b"x"


def test_times_before_1980_are_written_as_1980() -> None:
    assert storedzip.dos_time(datetime(1970, 1, 1)) == (0, (1 << 5) | 1)
