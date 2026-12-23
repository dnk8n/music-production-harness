"""Every run for a brief, one line each (spec/components/briefs.md, REQ-BRF-05).

``briefs.jsonl`` in mph's data folder gets a line for each ``mph assemble``:
when, which project, its level and seed, the parts it chose by their hashes,
and the gaps. The steps an agent takes for a brief add theirs too, with the
model that took them and the tokens they used where those are known
(REQ-ASM-06). #79 is judged by these: agent steps and tokens per block, and
the time from a brief to its first render. The file stays out of git, like
the catalogue.
"""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from mph.brief.assembly import Assembly

FILENAME = "briefs.jsonl"
ASSEMBLE = "mph assemble"  # who took the step


def path_of(data_dir: Path) -> Path:
    return data_dir / FILENAME


def of_assembly(found: Assembly, now: datetime) -> dict[str, Any]:
    return {
        "time": now.astimezone(UTC).isoformat(timespec="seconds"),
        "by": ASSEMBLE,
        "project": found.brief.project,
        "level": found.brief.level,
        "seed": found.brief.seed,
        "benchmarks": [found.track_id, found.block_id],
        "parts": [{"id": u.part.id, "hash": u.part.digest} for u in found.used()],
        "gaps": [g.what for g in found.gaps],
    }


def append(data_dir: Path, run: dict[str, Any]) -> None:
    path = path_of(data_dir)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as log:
        log.write(json.dumps(run, ensure_ascii=False) + "\n")


def read(data_dir: Path, project: str = "") -> Iterator[dict[str, Any]]:
    """The runs, oldest first; a line that isn't one is skipped."""
    path = path_of(data_dir)
    if not path.is_file():
        return
    for line in path.read_text("utf-8").splitlines():
        try:
            run = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(run, dict) and (not project or run.get("project") == project):
            yield run
