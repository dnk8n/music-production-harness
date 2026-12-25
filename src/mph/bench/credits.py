"""Who made what plays in a take (spec/components/release.md, REQ-REL-03).

Each sound file a take played is credited once, by the file it comes from: a download by
its title, maker, licence and page, and one of the user's own by its name, its pack and
what the catalogue says it is, with nothing of where it is on this computer. Synths and
plug-ins are named by what they play.
"""

from __future__ import annotations

import re
import sqlite3
from collections.abc import Iterable, Iterator, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import PurePosixPath
from typing import Any

from mph.bench import arrangement
from mph.bench.kit import OWN
from mph.bench.played import File, plays_a_file
from mph.catalogue import provenance
from mph.catalogue.licences import CLEAR

SITES = {"freesound": "Freesound", "archive": "the Internet Archive", "librivox": "LibriVox"}
PACK = "commercial-pack"  # a sample pack's licence: fine in a track, not passed on as it is
MAY_BE_RELEASED = CLEAR | {PACK, OWN}
FORMS = {"oneshot": "one-shot", "loop": "loop", "phrase": "phrase", "track": "recording"}
CREATIVE_COMMONS = re.compile(r"licenses/([a-z-]+)/(\d\.\d)", re.IGNORECASE)
PATCH = re.compile(r"([^:]+): (.+)")  # a plug-in and the file of its patch


@dataclass(frozen=True, slots=True)
class Recording:
    """A sound file in a take, as its credit says it."""

    plays: tuple[str, ...]  # what it plays in the take, in plain words
    title: str
    by: str = ""  # who made it, when it is a download
    site: str = ""  # where it is from: "Freesound"
    link: str = ""  # its page there
    licence: str = ""  # its short name (mph.catalogue.licences)
    terms: str = ""  # the licence's own address
    pack: str = ""  # the user's own: the pack it is in,
    kind: str = ""  # and what it is: "conga loop, 120 BPM, A minor"

    @property
    def licence_name(self) -> str:
        return licence_name(self.licence, self.terms)

    @property
    def called(self) -> str:
        """ "Night market" by somebody, or "Conga 3" from its pack."""
        where = f" from {self.pack}" if self.pack else ""
        by = f" by {self.by}" if self.by else ""
        return f'"{self.title}"{by}{where}'


@dataclass(frozen=True, slots=True)
class Instrument:
    """What plays without a sound file: a synth of mph's, or a plug-in with its patch."""

    plays: tuple[str, ...]
    name: str = ""  # a plug-in's
    patch: str = ""


def licence_name(licence: str, terms: str = "") -> str:
    """A licence as people write it: cc-by with its address is CC BY 4.0."""
    if licence == "cc0":
        return "public domain (CC0)"
    if licence == OWN:
        return "own recording"
    if licence.startswith("cc-"):
        version = CREATIVE_COMMONS.search(terms)
        return " ".join(["CC", licence[3:].upper(), *([version[2]] if version else [])])
    return licence.replace("-", " ") or "unknown"


def unreleasable(recordings: Iterable[Recording]) -> list[str]:
    """The sounds whose licence doesn't allow a release, for the user to act on
    (REQ-CAT-07)."""
    found = []
    for one in recordings:
        if one.licence not in MAY_BE_RELEASED:
            by, where = f" by {one.by}" if one.by else "", f", {one.link}" if one.link else ""
            found.append(
                f'"{one.title}"{by} ({", ".join(one.plays).lower()}) has a licence that '
                f"doesn't allow a release: {one.licence_name}{where}"
            )
    return found


# --- what a take's report says it played -------------------------------------------------


def plays(kit: Mapping[str, Any]) -> str:
    """What a voice plays, in plain words, from its entry in a take's report: "Congas"."""
    asked = kit.get("request") or {}
    synth = str(asked.get("synth") or kit.get("sound") or "")
    role = str(asked.get("role") or "")
    return arrangement.part(role, synth, str(kit["voice"])).label


def recordings(report: Mapping[str, Any], conn: sqlite3.Connection | None) -> list[Recording]:
    """Each sound file a take played, once, in the order of its voices."""
    found: dict[str, Recording] = {}
    for kit in (k for k in report.get("kit", ()) if plays_a_file(k)):
        for digest in _origins(conn, str(kit["hash"])):
            before = found.get(digest) or _credit(conn, digest, kit)
            found[digest] = replace(before, plays=_with(before.plays, plays(kit)))
    return list(found.values())


def synths(report: Mapping[str, Any]) -> tuple[str, ...]:
    """What mph's own SuperCollider synths play."""
    found: tuple[str, ...] = ()
    for kit in report.get("kit", ()):
        if arrangement.SYNTH.fullmatch(str(kit["sound"])):
            found = _with(found, plays(kit))
    return found


def plugins(report: Mapping[str, Any]) -> list[Instrument]:
    """Each plug-in's patch, and what it plays."""
    found: dict[tuple[str, str], Instrument] = {}
    for kit in (k for k in report.get("kit", ()) if "turned" in k):
        named = PATCH.fullmatch(str(kit["sound"]))
        name, patch = (named[1], PurePosixPath(named[2]).stem) if named else (kit["sound"], "")
        before = found.get((name, patch), Instrument((), str(name), patch))
        found[name, patch] = replace(before, plays=_with(before.plays, plays(kit)))
    return list(found.values())


def of(conn: sqlite3.Connection | None, file: File) -> tuple[Recording, tuple[str, ...]]:
    """Who made a sound file that a take played, or the one it began as, and what mph made
    of that (REQ-CAT-06): nothing, for one that plays as it was found."""
    entry = {"sound": file.sound, "licence": file.licence}
    if conn is None:
        return _credit(None, file.digest, entry), ()
    return _traced(conn, file.digest, entry)


def said(conn: sqlite3.Connection | None, file: File) -> str:
    """A sound file in words, for people who haven't got it."""
    return in_full(*of(conn, file))


def in_catalogue(conn: sqlite3.Connection, digest: str) -> tuple[Recording, tuple[str, ...]]:
    """The same for any sound of the catalogue, whether a take played it or not."""
    return _traced(conn, digest, {"sound": digest[:12]})


def _traced(
    conn: sqlite3.Connection, digest: str, entry: Mapping[str, Any]
) -> tuple[Recording, tuple[str, ...]]:
    made = provenance.made(conn, digest)
    return _credit(conn, made.began, entry), made.steps


def called(one: Recording, steps: Sequence[str]) -> str:
    """ "0 to 0.2 s of "Night market" by somebody"."""
    return " of ".join([*steps, one.called])


def in_full(one: Recording, steps: Sequence[str]) -> str:
    """What was made of a recording, its name and maker, where it is from and its licence."""
    whole = (called(one, steps), one.site, one.licence_name, one.link)
    return ", ".join(part for part in whole if part)


def _with(before: tuple[str, ...], more: str) -> tuple[str, ...]:
    return before if more in before else (*before, more)


# --- what the catalogue knows about a file ------------------------------------------------


def _origins(conn: sqlite3.Connection | None, digest: str) -> Iterator[str]:
    """The files a sound was made from, back to where they came from: itself, unless mph
    made it (REQ-CAT-06)."""
    if conn is None:
        yield digest
        return
    todo = [provenance.lineage_tree(conn, digest)]
    while todo:
        node = todo.pop(0)
        if not node.inputs:
            yield node.digest
        todo += node.inputs


def _credit(conn: sqlite3.Connection | None, digest: str, kit: Mapping[str, Any]) -> Recording:
    known = conn and (_download(conn, digest) or _own(conn, digest))
    if known:
        return known
    title = PurePosixPath(str(kit["sound"])).stem  # it left the catalogue since
    return Recording((), title, licence=str(kit.get("licence") or ""))


def _download(conn: sqlite3.Connection, digest: str) -> Recording | None:
    row = conn.execute(
        "SELECT source_id, remote_id, title, creator, licence, licence_url, page_url "
        "FROM download WHERE asset_hash = ? ORDER BY source_id, remote_id",
        (digest,),
    ).fetchone()
    if row is None:
        return None
    source, number, title, by, licence, terms, page = (str(value or "").strip() for value in row)
    link = f"https://freesound.org/s/{number}/" if source == "freesound" else page
    return Recording(
        (), title, by, SITES.get(source, source), link, licence, terms.replace("http:", "https:")
    )


def _own(conn: sqlite3.Connection, digest: str) -> Recording | None:
    row = conn.execute(
        "SELECT f.rel_path, s.licence FROM source_file f JOIN source s ON s.id = f.source_id "
        "WHERE f.asset_hash = ? ORDER BY f.rel_path",
        (digest,),
    ).fetchone()
    if row is None:
        return None
    path, licence = PurePosixPath(str(row[0])), str(row[1])
    pack = path.parts[0] if len(path.parts) > 1 else ""
    return Recording((), path.stem, licence=licence, pack=pack, kind=_kind(conn, digest))


def _kind(conn: sqlite3.Connection, digest: str) -> str:
    """What a sound is, as its labels say: "conga loop, 120 BPM, A minor"."""
    form = _label(conn, digest, "form")
    role = _label(conn, digest, "role")
    known = arrangement.PARTS.get(role)
    what = " ".join(w for w in (known.label if known else role, FORMS.get(form, "")) if w)
    tempo = _label(conn, digest, "bpm") if form != "oneshot" else ""
    key = _label(conn, digest, "key").replace(":", " ")
    said = [what.replace("_", " ").lower(), f"{float(tempo):.4g} BPM" if tempo else "", key]
    return ", ".join(s for s in said if s)


def _label(conn: sqlite3.Connection, digest: str, name: str) -> str:
    row = conn.execute(
        "SELECT value FROM tag WHERE asset_hash = ? AND name = ? "
        "ORDER BY origin = 'human' DESC, confidence DESC, value LIMIT 1",
        (digest, name),
    ).fetchone()
    return str(row[0]) if row else ""


def in_words(names: Sequence[str], *, first: bool = True) -> str:
    """ "Kick, snare and hats", or "kick, snare and hats" for anywhere but ``first`` in a
    line."""
    lower = [name if name.isupper() else name[0].lower() + name[1:] for name in names]
    if first:
        lower[0] = names[0]
    return " and ".join([", ".join(lower[:-1]), lower[-1]] if len(lower) > 1 else lower)
