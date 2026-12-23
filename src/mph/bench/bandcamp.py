"""The text for a track's Bandcamp page (spec/components/release.md, REQ-REL-02).

What the track is, not how it was made: what it is about, its facts, every sound in it
with its maker, its synths and where their code is, where the track itself can be read,
and its cover. Bandcamp shows a description as it is typed and makes links of the
addresses in it, so the text is plain, and reads the same as Markdown. A part with nothing
to say isn't there.
"""

from __future__ import annotations

import sqlite3
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from mph import checkout, release
from mph.bench import credits, projects
from mph.bench.credits import Instrument, Recording
from mph.bench.kit import OWN
from mph.catalogue.licences import CLEAR
from mph.proc import Runner
from mph.release import Said

FILE = "Bandcamp.md"
SYNTHS = Path(__file__).with_name("synthdefs.scd")
FACTS = ("genre", "bpm", "key")
WHOSE = {credits.PACK: "Recordings from sample packs", OWN: "Recordings of my own"}
MINUTE = 60


@dataclass(frozen=True, slots=True)
class Made:
    """What a take is made of, and where it can be read."""

    recordings: Sequence[Recording] = ()
    synths: tuple[str, ...] = ()
    synth_code: str = ""  # its address
    renoise: str = ""  # the version that mixed it, or "" for SuperCollider
    plugins: Sequence[Instrument] = ()
    brief: str = ""  # addresses, when they open for anyone (REQ-REL-04)
    score: str = ""


def made(report: Mapping[str, Any], conn: sqlite3.Connection | None, runner: Runner) -> Made:
    """What a take's report says it is made of, with links to what GitHub has of it."""
    state = report.get("checkout") or {}
    there = None
    if not state.get("uncommitted"):  # or the files there may not be the ones it played
        there = checkout.published(runner, str(state.get("commit") or ""))
    brief = score = code = ""
    if there is not None:
        project = projects.current().owner(str(report["id"]))
        brief = there.link(project.folder / projects.BRIEF_FILE)
        score = there.link(project.path(str(report["id"])))
        code = there.link(SYNTHS)
    in_renoise = report.get("engine") == "renoise"
    return Made(
        recordings=credits.recordings(report, conn),
        synths=credits.synths(report),
        synth_code=code,
        renoise=str(report.get("tools", {}).get("renoise", "")) if in_renoise else "",
        plugins=credits.plugins(report),
        brief=brief,
        score=score,
    )


def text(found: Mapping[str, Said], seconds: float, what: Made, cover: str = "") -> str:
    """The whole description. ``seconds`` is 0 for a take that isn't rendered yet, and
    ``cover`` the page of what drew it, when Setart did."""
    about = found[release.ABOUT].value.strip() if release.ABOUT in found else ""
    parts = [
        about,
        _facts(found, seconds),
        *_recordings(what.recordings),
        _part("Synthesised in SuperCollider", _synths(what)),
        _renoise(what),
        _part("The track as text", [("Brief", what.brief), ("Score", what.score)]),
        f"Cover: drawn from the track by Setart, {cover}" if cover else "",
    ]
    return "\n\n".join(p for p in parts if p) + "\n"


def changed(typed: str, own: str, about: str) -> tuple[str, str]:
    """What a person made of mph's ``own`` text, which starts with what the track is
    ``about``: the text to keep as it is typed, or "" when only that start is another, and
    the start. The rest then goes on following the track (REQ-REL-05)."""
    text, rest = typed.strip(), own.strip().removeprefix(about).strip()
    if text.endswith(rest):
        return "", text.removesuffix(rest).strip()
    return f"{text}\n", about


def tags(found: Mapping[str, Said]) -> str:
    """What Bandcamp's own tags field takes: the user's, or else its genre."""
    said = found.get(release.TAGS) or found.get("genre")
    return said.value if said is not None else ""


def length(seconds: float) -> str:
    whole = round(seconds)
    return f"{whole // MINUTE}:{whole % MINUTE:02d}"


def _facts(found: Mapping[str, Said], seconds: float) -> str:
    said = {name: found[name].value for name in FACTS if name in found and found[name].value}
    if "bpm" in said:
        said["bpm"] += " BPM"
    return ", ".join([*said.values(), *([length(seconds)] if seconds else [])])


def _part(heading: str, lines: Sequence[tuple[str, str]]) -> str:
    """A heading and a line for each thing under it, or "" when there is nothing."""
    shown = [f"- {name}: {value}" if name else f"- {value}" for name, value in lines if value]
    return "\n".join([f"{heading}:", *shown]) if shown else ""


def _recordings(recordings: Sequence[Recording]) -> list[str]:
    """Every recording under where it is from and the licence it has, said once."""
    groups: dict[str, list[Recording]] = {}
    first = list(dict.fromkeys(one.plays for one in recordings))  # all voices, then all keys
    for one in sorted(recordings, key=lambda one: first.index(one.plays)):
        groups.setdefault(_heading(one), []).append(one)
    parts = []
    for heading, own in groups.items():
        lines = [(credits.in_words(one.plays), _credit(one)) for one in own]
        if own[0].licence.startswith("cc-"):  # such a licence asks for its own address
            lines.append(("Licence", own[0].terms))
        parts.append(_part(heading, lines))
    return parts


def _heading(one: Recording) -> str:
    if one.site:
        return f"Recordings from {one.site}, {one.licence_name}"
    if one.licence in CLEAR:
        return f"Recordings, {one.licence_name}"
    return WHOSE.get(one.licence, "Recordings")


def _credit(one: Recording) -> str:
    where = f" from {one.pack}" if one.pack else ""
    by = f" by {one.by}" if one.by else ""
    return ", ".join(p for p in (f'"{one.title}"{by}{where}', one.kind, one.link) if p)


def _synths(what: Made) -> list[tuple[str, str]]:
    if not what.synths:
        return []
    return [("", credits.in_words(what.synths)), ("Code", what.synth_code)]


def _renoise(what: Made) -> str:
    if not what.renoise:
        return ""
    mixed = f"Arranged and mixed in Renoise {what.renoise}"
    lines = [
        (credits.in_words(p.plays), f'{p.name}, from its patch "{p.patch}"' if p.patch else p.name)
        for p in what.plugins
    ]
    return _part(f"{mixed}, with", lines) or mixed
