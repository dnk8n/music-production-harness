"""Takes rated in a catalogue made for a test, for the backfill to read."""

from __future__ import annotations

import hashlib
import json
import sqlite3
from pathlib import Path
from typing import Any

from mph.parts import backfill

PINNED = "ab" * 32
A_HAT = {"voice": "chh", "sound": "a hat", "hash": PINNED, "why": "the hat Dean liked"}


def render(
    renders: Path,
    conn: sqlite3.Connection,
    benchmark: str,
    variant: str,
    stars: int,
    *kit: dict[str, Any],
) -> str:
    """A report for one take, rated with ``stars``, of a hat or of the kit given."""
    digest = hashlib.sha1(f"{benchmark} {variant}".encode()).hexdigest()[:16]  # noqa: S324
    folder = renders / benchmark / digest
    folder.mkdir(parents=True)
    report = {
        "id": benchmark,
        "variant": variant,
        "score_hash": digest,
        "rendered_at": "2026-12-01T00:00:00Z",
        "engine": "renoise" if variant == "renoise" else "supercollider",
        "kit": list(kit) or [A_HAT],
        "files": {"delivery": f"{benchmark}.aiff"},
    }
    (folder / "report.json").write_text(json.dumps(report))
    conn.execute(
        "INSERT INTO rating (benchmark, score_hash, scope, stars, status, notes, created_at, "
        "take, via) VALUES (?, ?, 'take', ?, NULL, '', '2026-12-02T00:00:00Z', ?, 'page')",
        (benchmark, digest, stars, variant),
    )
    return digest


def ids(done: list[backfill.Done], action: str) -> list[str]:
    return [d.part for d in done if d.action == action]
