"""What its user says that they may pass on: a sound of theirs (spec/components/catalogue.md,
REQ-CAT-13), and anything private in one release (spec/components/release.md, REQ-REL-13)."""

from __future__ import annotations

import argparse
import sqlite3
from collections.abc import Iterator
from contextlib import closing
from pathlib import Path

import pytest

from mph import cli, config
from mph.catalogue import commands, db, shares
from mph.catalogue.provenance import ProvenanceError
from mph.catalogue.shares import TERMS, WORD, Passed, Share, Thing
from tests.fakes import FakeRunner

LOOP, SLAP, SHORT = ("1" * 64, "2" * 64, "3" * 64)  # as found, cut out of it, and out of that
SAID = '0.25 to 0.5 s of "Tumbao 3" from Latin Pack, commercial pack'


@pytest.fixture
def conn(tmp_path: Path) -> Iterator[sqlite3.Connection]:
    with closing(db.connect(tmp_path / "data" / db.FILENAME)) as made:
        with made:
            fill(made)
        yield made


def fill(made: sqlite3.Connection) -> None:
    """A loop, one slap cut out of it, and a shorter cut of that."""
    made.execute("INSERT INTO source VALUES ('lib', 'local', '/lib', 'commercial-pack', NULL)")
    for digest, origin in ((LOOP, "source"), (SLAP, "derivative"), (SHORT, "derivative")):
        made.execute("INSERT INTO asset (hash, bytes, origin) VALUES (?, 1, ?)", (digest, origin))
    made.execute(
        "INSERT INTO source_file VALUES ('lib', 'Latin Pack/Tumbao 3.wav', 1, 1, ?, 1)", (LOOP,)
    )
    for number, (made_from, digest, end) in enumerate(
        ((LOOP, SLAP, 0.5), (SLAP, SHORT, 0.1)), start=1
    ):
        start = 0.25 if digest == SLAP else 0
        params = f'{{"start": {start}, "end": {end}}}'
        made.execute("INSERT INTO recipe VALUES (?, 'trim', 1, ?)", (f"r{number}", params))
        made.execute(
            "INSERT INTO derivation VALUES (?, ?, ?, 't')",
            (digest, f"r{number}", f'["{made_from}"]'),
        )


@pytest.mark.req("REQ-CAT-13")
def test_a_mark_holds_for_one_sound_and_keeps_what_was_agreed_to(conn: sqlite3.Connection) -> None:
    assert shares.standing(conn) == {} and shares.standing(None) == {}
    assert shares.agree(conn, SLAP, lambda: "monday") == Share(SLAP, TERMS, "monday")
    assert shares.agree(conn, SLAP, lambda: "tuesday").agreed_at == "monday"  # it stands already
    # Not for what it was made from, nor for what is made from it.
    assert list(shares.standing(conn)) == [SLAP]
    shares.agree(conn, SHORT, lambda: "wednesday")
    assert list(shares.standing(conn)) == [SLAP, SHORT]


@pytest.mark.req("REQ-CAT-13")
def test_a_mark_that_was_taken_back_stays_on_record(conn: sqlite3.Connection) -> None:
    assert not shares.take_back(conn, SLAP)  # it has none
    shares.agree(conn, SLAP, lambda: "monday")
    assert shares.take_back(conn, SLAP, lambda: "tuesday") and shares.standing(conn) == {}
    assert shares.agree(conn, SLAP, lambda: "friday").agreed_at == "friday"
    rows = conn.execute("SELECT asset_hash, terms, agreed_at, taken_back_at FROM share ORDER BY id")
    assert [tuple(row) for row in rows] == [
        (SLAP, TERMS, "monday", "tuesday"),
        (SLAP, TERMS, "friday", None),
    ]


@pytest.mark.req("REQ-CAT-13")
@pytest.mark.parametrize("digest", [LOOP, "f" * 64], ids=["as found", "not in the catalogue"])
def test_a_sound_as_it_was_found_cant_be_marked(conn: sqlite3.Connection, digest: str) -> None:
    with pytest.raises(ProvenanceError, match="is as it was found: only a sound that was edited"):
        shares.agree(conn, digest)
    assert shares.standing(conn) == {}


# --- for one release (REQ-REL-13) ------------------------------------------------------------

STEM = Thing("stems/conga.wav", 'Congas (conga): has inside: "Tumbao 3"', (SLAP,))
HELD = Thing("samples/conga/slap.wav", "Tumbao 3, 0.25 to 0.5 s: plays Congas (conga)", (SLAP,))


@pytest.mark.req("REQ-REL-13")
def test_each_thing_that_went_out_on_the_users_word_is_kept_with_the_terms_and_where_it_went(
    conn: sqlite3.Connection,
) -> None:
    assert shares.passed(conn) == []
    first = shares.give(conn, "BM-X", "renoise", (STEM, HELD), lambda: "monday")
    shares.saved(conn, first, "/out/One.zip")
    shares.give(conn, "BM-X", "renoise", (STEM,), lambda: "tuesday")  # there was no room for it
    said = ("BM-X", "renoise")
    assert shares.passed(conn) == [
        Passed(*said, "", STEM, WORD, "tuesday"),
        Passed(*said, "/out/One.zip", STEM, WORD, "monday"),
        Passed(*said, "/out/One.zip", HELD, WORD, "monday"),
    ]


@pytest.mark.req("REQ-REL-13")
def test_what_went_out_stays_on_record_when_its_sound_leaves_the_catalogue(
    conn: sqlite3.Connection,
) -> None:
    shares.saved(conn, shares.give(conn, "BM-X", "renoise", (HELD,)), "/out/One.zip")
    with conn:
        for table, column in (("derivation", "output_hash"), ("asset", "hash")):
            conn.execute(f"DELETE FROM {table} WHERE {column} = ?", (SLAP,))  # noqa: S608
    assert [one.thing for one in shares.passed(conn)] == [HELD]


# --- the command -----------------------------------------------------------------------------


def share(tmp_path: Path, *words: str) -> int:
    """`mph catalogue share`."""
    raw = {"paths": {"data_dir": str(tmp_path / "data")}}
    cfg = config.parse(config.deep_merge(config.defaults(), raw))
    args = cli.build_parser().parse_args(["catalogue", "share", *words])
    assert isinstance(args, argparse.Namespace)
    return commands.dispatch(args, cfg, FakeRunner())


@pytest.mark.req("REQ-CAT-13")
def test_the_command_marks_nothing_until_the_terms_are_agreed_to(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    assert share(tmp_path) == 0
    assert "no sound is marked as yours to share" in capsys.readouterr().out
    assert share(tmp_path, SLAP[:8]) == 0
    said = capsys.readouterr().out
    assert said.startswith(f"{SAID}\n") and " ".join(TERMS.split()) in " ".join(said.split())
    assert said.endswith(f"To agree to them: mph catalogue share {SLAP[:12]} --agree\n")
    assert shares.standing(conn) == {}

    assert share(tmp_path, SLAP[:8], "--agree") == 0
    said = capsys.readouterr().out
    assert said.startswith(f"{SAID}\nis yours to share since ")
    assert " ".join(TERMS.split()) in " ".join(said.split())
    assert list(shares.standing(conn)) == [SLAP]
    assert share(tmp_path, SLAP[:8]) == 0
    assert capsys.readouterr().out == said  # and says so again
    assert share(tmp_path) == 0
    (line,) = capsys.readouterr().out.splitlines()
    assert line.startswith(f"{SLAP[:12]}  since ") and line.endswith(SAID)


@pytest.mark.req("REQ-CAT-13")
def test_the_command_takes_a_mark_back(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    shares.agree(conn, SLAP)
    assert share(tmp_path, SLAP[:8], "--take-back") == 0
    assert "is no longer yours to share: your next release leaves it out" in capsys.readouterr().out
    assert shares.standing(conn) == {}
    assert share(tmp_path, SLAP[:8], "--take-back") == 0
    assert capsys.readouterr().out == f"{SAID}\nisn't marked as yours to share\n"


@pytest.mark.req("REQ-REL-13")
def test_the_command_lists_what_went_into_each_release_on_the_users_word(
    tmp_path: Path, conn: sqlite3.Connection, capsys: pytest.CaptureFixture[str]
) -> None:
    rows = shares.give(conn, "BM-X", "renoise", (STEM, HELD), lambda: "monday")
    shares.saved(conn, rows, "/out/One.zip")
    shares.give(conn, "BM-Y", "supercollider", (STEM,), lambda: "tuesday")
    assert share(tmp_path) == 0
    assert capsys.readouterr().out == (
        "no sound is marked as yours to share; `mph catalogue share REF` marks one\n\n"
        "What you put into a release, saying that you may pass it on:\n\n"
        "tuesday  BM-Y [supercollider]\n"
        "  a release that was never saved\n"
        f"    {STEM.name}  {STEM.what}\n\n"
        "monday  BM-X [renoise]\n"
        "  /out/One.zip\n"
        f"    {STEM.name}  {STEM.what}\n"
        f"    {HELD.name}  {HELD.what}\n"
    )


@pytest.mark.req("REQ-CAT-13")
@pytest.mark.parametrize(
    ("words", "why"),
    [
        (("Latin Pack/Tumbao 3.wav",), "is as it was found"),
        (("Latin Pack/Tumbao 3.wav", "--agree"), "is as it was found"),
        (("--agree",), "say which sound"),
        (("--take-back",), "say which sound"),
        (("ffffff",), "matches no sounds"),
    ],
)
def test_what_the_command_cant_mark_is_said(
    tmp_path: Path,
    conn: sqlite3.Connection,
    capsys: pytest.CaptureFixture[str],
    words: tuple[str, ...],
    why: str,
) -> None:
    assert share(tmp_path, *words) == 2
    said = capsys.readouterr()
    assert why in said.err and not said.out
    assert shares.standing(conn) == {}
