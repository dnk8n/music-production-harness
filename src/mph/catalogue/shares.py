"""What its user says that they may pass on (spec/components/catalogue.md, REQ-CAT-13;
spec/components/release.md, REQ-REL-13).

An edit can make something new of a sound, and only a person can judge when it has. One who
agrees to ``TERMS`` marks a sound that they edited in mph, and a release then holds it like
one of mph's own (REQ-REL-11). The mark is for that sound alone, by its hash.

Anything else that is private goes into a release when its user confirms ``WORD`` for that
release, and ``give`` keeps what they confirmed. Whatever a user agreed to stays on record
with the wording they read, also once a mark is taken back.
"""

from __future__ import annotations

import json
import sqlite3
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from mph.catalogue import provenance
from mph.catalogue.provenance import ProvenanceError
from mph.catalogue.scanner import utc_now

TERMS = (
    "I have changed this sound, and I judge that passing it on by itself breaks no copyright "
    "and no licence. That judgement is mine, and mph and the people who make it are not "
    "responsible for what I do with it."
)
WORD = (
    "I am allowed to pass on what I put in here: that breaks no copyright and no licence. That "
    "judgement is mine, and mph and the people who make it are not responsible for what I do "
    "with it."
)


@dataclass(frozen=True, slots=True)
class Share:
    """What a user agreed to for a sound, and when."""

    digest: str
    terms: str
    agreed_at: str


def standing(conn: sqlite3.Connection | None) -> dict[str, Share]:
    """The sounds that are marked now, by their hash, the first one marked first."""
    if conn is None:
        return {}
    rows = conn.execute(
        "SELECT asset_hash, terms, agreed_at FROM share WHERE taken_back_at IS NULL ORDER BY id"
    )
    return {str(digest): Share(digest, terms, agreed_at) for digest, terms, agreed_at in rows}


def check(conn: sqlite3.Connection, digest: str) -> None:
    """Raises ``ProvenanceError`` for a sound that can't be marked."""
    if not provenance.made(conn, digest).steps:
        raise ProvenanceError(
            f"{digest[:12]} is as it was found: only a sound that was edited in mph, such as "
            "a trim, can be yours to share"
        )


def agree(conn: sqlite3.Connection, digest: str, clock: Callable[[], str] = utc_now) -> Share:
    """Marks a sound, for a user who has agreed to the terms. One that is marked already
    stays as it was."""
    check(conn, digest)
    with conn:
        conn.execute(
            "INSERT OR IGNORE INTO share (asset_hash, terms, agreed_at) VALUES (?, ?, ?)",
            (digest, TERMS, clock()),
        )
    return standing(conn)[digest]


def take_back(conn: sqlite3.Connection, digest: str, clock: Callable[[], str] = utc_now) -> bool:
    """Ends a sound's mark; False when it has none."""
    with conn:
        ended = conn.execute(
            "UPDATE share SET taken_back_at = ? WHERE asset_hash = ? AND taken_back_at IS NULL",
            (clock(), digest),
        )
    return ended.rowcount > 0


# --- for one release (REQ-REL-13) ------------------------------------------------------------


@dataclass(frozen=True, slots=True)
class Thing:
    """Something private that goes into a release on its user's word."""

    name: str  # in the release
    what: str  # the same in words
    inside: tuple[str, ...]  # the hashes of the recordings in it


@dataclass(frozen=True, slots=True)
class Passed:
    """One that did, or was to."""

    benchmark_id: str
    take: str
    release: str  # where that was saved, or "" when it couldn't be
    thing: Thing
    terms: str
    agreed_at: str


def give(
    conn: sqlite3.Connection,
    benchmark_id: str,
    take: str,
    things: Iterable[Thing],
    clock: Callable[[], str] = utc_now,
) -> list[int]:
    """Keeps that a user confirmed ``WORD`` for these things in a take's release. Returns the
    rows, for ``saved`` to say where the release went."""
    now = clock()
    with conn:
        return [
            int(
                conn.execute(
                    "INSERT INTO passed_on (benchmark_id, take, name, what, inside_json, terms, "
                    "agreed_at) VALUES (?, ?, ?, ?, ?, ?, ?) RETURNING id",
                    (benchmark_id, take, one.name, one.what, json.dumps(one.inside), WORD, now),
                ).fetchone()[0]
            )
            for one in things
        ]


def saved(conn: sqlite3.Connection, rows: Iterable[int], release: str) -> None:
    with conn:
        conn.executemany(
            "UPDATE passed_on SET release = ? WHERE id = ?", ((release, n) for n in rows)
        )


def passed(conn: sqlite3.Connection) -> list[Passed]:
    """All that ever went into a release on its user's word, the newest first."""
    rows = conn.execute(
        "SELECT benchmark_id, take, release, name, what, inside_json, terms, agreed_at "
        "FROM passed_on ORDER BY agreed_at DESC, id"
    )
    return [
        Passed(track, take, release, Thing(name, what, tuple(json.loads(inside))), terms, at)
        for track, take, release, name, what, inside, terms, at in rows
    ]
