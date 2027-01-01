"""Freesound's public previews in a scratch catalogue, for a render where there are no keys.

    uv run python scripts/freesound_previews.py DATA_DIR SOUND[:LICENCE] ...

A cloud copy has no Keychain, so `mph projects fill` can't ask Freesound there. A sound's
preview needs no key, only two numbers: the sound's and its uploader's, which the address
of the preview on its page has together, such as 50722_179538. This fetches each from
cdn.freesound.org into DATA_DIR and records it as a download of that sound, so a score
that pins it (`from = "freesound 50722"`) plays it, whichever of the sound's files the pin
is the hash of (REQ-PRJ-05, REQ-BEN-16). Then render with a config whose `data_dir` is
DATA_DIR.

LICENCE is what the sound's page says, cc0 when it isn't given: 86660_14771:cc-by. A sound
that isn't free to use is refused.
"""

from __future__ import annotations

import re
import sys
from collections.abc import Sequence
from contextlib import closing
from pathlib import Path

from mph.catalogue import db
from mph.catalogue.licences import CLEAR
from mph.catalogue.remote import Fetcher, FetchReport, RemoteSound
from mph.net import Http, UrllibHttp
from mph.proc import Runner, SubprocessRunner

CDN = "https://cdn.freesound.org/previews"
NAMED = re.compile(r"(\d+)_(\d+)(?::([a-z0-9-]+))?")


def preview(named: str) -> RemoteSound:
    """One sound's preview, from what the command line says of it."""
    found = NAMED.fullmatch(named)
    if found is None:
        raise SystemExit(f"{named}: name a sound as SOUND_UPLOADER[:LICENCE], like 50722_179538")
    sound, uploader, licence = found[1], found[2], found[3] or "cc0"
    if licence not in CLEAR:
        raise SystemExit(f"{named}: {licence} isn't one of {', '.join(sorted(CLEAR))}")
    return RemoteSound(
        remote_id=sound,
        title=f"freesound {sound}",
        creator="",
        url=f"{CDN}/{int(sound) // 1000}/{sound}_{uploader}-hq.ogg",
        page_url=f"https://freesound.org/s/{sound}/",
        licence_url="",
        filename=f"{sound}.ogg",
        licence=licence,
    )


class Previews:
    """Freesound, as a source that only has the sounds it was told of."""

    name = "freesound"

    def __init__(self, sounds: Sequence[RemoteSound]) -> None:
        self._sounds = list(sounds)

    def search(
        self, query: str, limit: int, *, clear_only: bool, filters: Sequence[str] = ()
    ) -> list[RemoteSound]:
        del query, limit, clear_only, filters
        return self._sounds

    def headers_for(self, sound_url: str) -> dict[str, str]:
        del sound_url
        return {}


def fetch(data_dir: Path, named: Sequence[str], http: Http, runner: Runner) -> FetchReport:
    source = Previews([preview(each) for each in named])
    data_dir.mkdir(parents=True, exist_ok=True)
    with closing(db.connect(data_dir / db.FILENAME)) as conn:
        fetcher = Fetcher(conn, runner, http, data_dir)
        return fetcher.fetch(source, "", len(named), clear_only=True)


def main(argv: Sequence[str]) -> int:
    data_dir, *named = argv or [""]
    if not named or data_dir.startswith("-"):
        print(__doc__)
        return 2
    report = fetch(Path(data_dir).expanduser(), named, UrllibHttp(), SubprocessRunner())
    for line in (*report.fetched, *(f"failed: {problem}" for problem in report.failed)):
        print(line)
    print(f"{len(report.fetched)} fetched, {report.already} already here")
    return 1 if report.failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
