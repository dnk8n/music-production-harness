"""Sounds that are their user's to share (spec/components/catalogue.md, REQ-CAT-13).

An edit can make something new of a sound, and only a person can judge when it has. One who
agrees to ``TERMS`` marks a sound that they edited in mph, and a release then holds it like
one of mph's own (spec/components/release.md, REQ-REL-11). The mark is for that sound alone,
by its hash. Every agreement stays on record with the wording that was agreed to, also once
it is taken back.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Callable
from dataclasses import dataclass

from mph.catalogue import provenance
from mph.catalogue.provenance import ProvenanceError
from mph.catalogue.scanner import utc_now

TERMS = (
    "I have changed this sound, and I judge that passing it on by itself breaks no copyright "
    "and no licence. That judgement is mine, and mph and the people who make it are not "
    "responsible for what I do with it."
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
