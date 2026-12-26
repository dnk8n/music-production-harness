"""A passed take becomes parts (spec/components/briefs.md: REQ-PRT-03).

``backfill`` reads each take of the projects asked for (every project that is
on, by default) whose rating stands at 3 stars or more (REQ-FBK-02), unless
the rating is one that stood for the take's render before (REQ-FBK-06), and
makes parts from it, each written as its score writes it:

- for each voice, a **pattern** (its notes and feel) and a **sound** (what
  played it in that take: a synth and its settings, the Renoise take's
  plug-in, or the catalogue sound the take used, pinned by its hash, with
  where it was downloaded from, its licence and its credit). A knob the
  track turns is held at the middle of the values it had;
- the take's **mix**, when it has one;
- a whole track's **form**, its sections with the roles in each.

A take's variant is applied first, so a part is what Dean heard. A voice
that plays a recording's clips gives no parts: they are the recording's.
A score says which styles its takes fit, and words for them, with its own
top-level ``styles`` and ``tags`` (an excerpt with its track's), which only
parts read; a variant's ``tags`` stand in for the score's in its take. The
mix of a whole track has the tag ``production`` too: it was made for one.

A part whose body is already in the folder isn't written twice: the take is
added to its sources, and what it fits to the part's styles and tags, since a
kick that passed in a techno take and a garage one fits both. Whole scores go
first, so a part a track and its excerpts share is named after the track. It
writes only into the folder it is given (``parts/`` in the repo, or the
user's first parts folder) and returns what it did.
"""

from __future__ import annotations

import re
import sqlite3
import tomllib
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from mph.bench import feedback, kit, mix, projects, ratings, sc, score
from mph.bench.ratings import PASS, Rating
from mph.parts import write
from mph.parts.registry import (
    FORM,
    KIND_KEYS,
    MIX,
    PATTERN,
    PRODUCTION,
    SOUND,
    STRIP_KEYS,
    Part,
    Source,
    body_digest,
    discover,
)

HASH = re.compile(r"[0-9a-f]{64}")
CHANCE_KEYS = ("drop", "double", "fumble", "nudge_ms", "maybe")
SYNTH_KIT = "synth-kit"
RENOISE = "renoise"


@dataclass(frozen=True, slots=True)
class Done:
    """What backfill did with one part."""

    part: str  # its id
    take: str  # benchmark and variant
    action: str  # "wrote", "added the take to", or "already had"


@dataclass(frozen=True, slots=True)
class Origin:
    """Where a downloaded recording is from, and whose it is (REQ-CAT-07)."""

    source: str  # as a score names it: "freesound 331047"
    licence: str
    credit: str


@dataclass(frozen=True, slots=True)
class Take:
    """A passed take, and what it was made from."""

    benchmark: str
    variant: str
    title: str
    project: str
    raw: Mapping[str, Any]  # the score's tables, its variant applied
    report: Mapping[str, Any]
    rating: Rating
    whole: bool  # a whole score, not an excerpt of a track
    origins: Mapping[str, Origin]  # of the recordings it played that were downloaded, by hash

    def source(self, voice: str = "") -> Source:
        return Source(
            self.benchmark, self.variant, str(self.report["score_hash"]), voice, self.rating.stars
        )


def passed_takes(
    renders: Path, conn: sqlite3.Connection | None, project_refs: Sequence[str] = ()
) -> list[Take]:
    """Every take rated a pass, in the projects asked for or every one that is on."""
    chosen = projects.current()
    group = [chosen.find(r) for r in project_refs] if project_refs else chosen.on()
    found = []
    for project in group:
        for benchmark in project.scores:
            found += _takes(renders, conn, project, benchmark)
    return found


def _takes(
    renders: Path, conn: sqlite3.Connection | None, project: projects.Project, benchmark: str
) -> list[Take]:
    text = project.path(benchmark).read_text("utf-8")
    raw = tomllib.loads(text)
    loaded = score.load_text(text) if "excerpt" not in raw else score.load(benchmark)
    whole = "excerpt" not in raw
    tables = raw if whole else _track(str(raw["excerpt"]["of"]))
    found = []
    for variant in score.all_variants(loaded):
        report, rating = feedback.standing(renders, conn, benchmark, variant.name)
        if report is None or rating is None or not _passed(rating, report):
            continue
        applied = applied_variant(tables, variant.name, report)
        title = str(raw.get("title", benchmark))
        took = _origins(conn, report)
        found.append(
            Take(benchmark, variant.name, title, project.id, applied, report, rating, whole, took)
        )
    return found


def _passed(rating: Rating, report: Mapping[str, Any]) -> bool:
    """3 stars or more, and not a rating that stood for the take's render before:
    Dean hasn't heard what this one plays (REQ-FBK-06)."""
    return rating.stars >= PASS and not ratings.on_earlier_render(rating, report)


def _origins(conn: sqlite3.Connection | None, report: Mapping[str, Any]) -> dict[str, Origin]:
    found = {}
    for digest in {str(entry.get("hash", "")) for entry in report.get("kit", ())}:
        row = (
            conn
            and conn.execute(
                "SELECT source_id, remote_id, licence, title, creator, page_url FROM download "
                "WHERE asset_hash = ? ORDER BY source_id, remote_id",
                (digest,),
            ).fetchone()
        )
        if row and score.SOURCE.fullmatch(source := f"{row[0]} {row[1]}"):
            found[digest] = Origin(source, str(row[2]), f"{row[3]} by {row[4]}, {row[5]}")
    return found


def _track(benchmark: str) -> dict[str, Any]:
    return tomllib.loads(projects.current().score(benchmark).text)


def applied_variant(
    raw: Mapping[str, Any], variant: str, report: Mapping[str, Any]
) -> dict[str, Any]:
    """The score's tables as this take played them: the variant's changes made,
    the plug-ins only the Renoise take plays kept only there (REQ-REN-15),
    each synth the synth-kit take chose named, and the one that stood in for a
    recording that wasn't there, and chance left out of a take that plays every
    note as written (REQ-BEN-20). A variant ``like`` another starts from that
    one's changes, and one that changes the tempo or adds a mix brings those
    (REQ-BEN-07)."""
    found = {k: v for k, v in raw.items() if k != "variants"}
    changes = score.declared_tables(raw).get(variant, {})
    voices = {name: dict(table) for name, table in raw.get("voices", {}).items()}
    for name, change in changes.get("voices", {}).items():
        voices[name] = _changed(voices[name], change)
    kit = {str(entry.get("voice")): entry for entry in report.get("kit", ())}
    for name, voice in voices.items():
        _as_played(voice, kit.get(name, {}), variant, report, changes)
    found["voices"] = voices
    for key in ("sidechain", "master"):
        if key in changes and key in raw:
            found[key] = {**raw[key], **changes[key]}
    found.update(
        {key: changes[key] for key in ("swing", "feel", "tags", "bpm", "sends") if key in changes}
    )
    return found


def _as_played(
    voice: dict[str, Any],
    heard: Mapping[str, Any],
    variant: str,
    report: Mapping[str, Any],
    changes: Mapping[str, Any],
) -> None:
    if report.get("engine") != RENOISE:
        voice.pop("renoise", None)
    sound = voice.get("sound", {})
    stood_in = bool(sound.get("hash")) and "sound" in heard and not heard.get("hash")
    if (variant == SYNTH_KIT or stood_in) and not sound.get("synth"):
        role = str(sound.get("role") or heard.get("voice", ""))
        synth = str(heard.get("sound", kit.AUTO))
        voice["sound"] = {"synth": synth}
        if stood_in:  # what only a recording has, such as its loop, isn't the synth's
            has = sc.controls_of(synth)
            for table in ("params", "knobs"):
                voice[table] = {k: v for k, v in voice.get(table, {}).items() if k in has}
        chosen, settings = kit.SYNTHS.get(role, ("", {}))
        if synth == chosen and settings:  # an open hat is the closed one's, left to ring
            voice["params"] = {**settings, **voice.get("params", {})}
    if changes.get("chance") is False:
        for chance in CHANCE_KEYS:
            voice.pop(chance, None)


def _changed(voice: Mapping[str, Any], change: Mapping[str, Any]) -> dict[str, Any]:
    found = dict(voice)
    if "chop" in change:  # a break chopped in place of its slices in order (REQ-BEN-27)
        found.pop("slices", None)
    for key, new in change.items():
        if key == "params":
            found["params"] = {**voice.get("params", {}), **new}
        elif key == "sound":  # merged with the voice's, as a score merges it
            found["sound"] = score.changed_sound(voice.get("sound", {}), new)
        else:
            found[key] = new
    return found


# --- the parts a take gives ------------------------------------------------------------


def parts_of(take: Take) -> list[Part]:
    """The parts one passed take gives, before they are named."""
    styles = _styles(take.raw)
    said = tuple(str(t) for t in take.raw.get("tags", ()))
    tags = tuple(t for t in said if t != PRODUCTION)  # which says something of a mix alone
    common: dict[str, Any] = {"styles": styles, "tags": tags, "bpm": float(take.raw["bpm"])}
    found = []
    for role, voice in take.raw["voices"].items():
        if "clips" in voice:
            continue  # a recording's: not a part
        found.append(_pattern(take, role, voice, common))
        found.append(_sound(take, role, voice, common))
    track = take.whole and bool(take.raw.get("sections"))
    if mixed := _mix_body(take.raw):
        why = f"The mix of {take.benchmark}, {take.title} ({take.variant})."
        made_for = {
            "bars": int(take.raw["bars"]),
            "tags": tuple(dict.fromkeys((*said, PRODUCTION))) if track else said,
        }
        found.append(
            _part(MIX, "", mixed, source=take.source(), why=why, common={**common, **made_for})
        )
    if track:
        why = f"The form of {take.benchmark}, {take.title}."
        found.append(
            _part(FORM, "", _form_body(take.raw), source=take.source(), why=why, common=common)
        )
    return found


def _styles(raw: Mapping[str, Any]) -> dict[str, float]:
    return {str(k): float(v) for k, v in sorted(raw.get("styles", {}).items())}


def _part(
    kind: str,
    role: str,
    body: dict[str, Any],
    *,
    source: Source,
    why: str,
    common: Mapping[str, Any],
) -> Part:
    return Part(
        id="",
        kind=kind,
        path=Path(),
        body=body,
        role=role,
        sources=(source,),
        why=why,
        **common,
    )


def _pattern(take: Take, role: str, voice: Mapping[str, Any], common: Mapping[str, Any]) -> Part:
    body = {k: v for k, v in voice.items() if k in KIND_KEYS[PATTERN]}
    phrases = list(body.get("phrases", {}).values())
    first = phrases[0].get("gate") if phrases else ""
    grid = str(body.get("gate") or body.get("grid") or body.get("chop") or first)
    bars = len(score.bars_of(grid)) if grid else 1
    why = f"The {role} of {take.benchmark}, {take.title} ({take.variant})."
    swing = float(take.raw.get("swing", score.STRAIGHT))
    found = _part(
        PATTERN, role, body, source=take.source(role), why=why, common={**common, "bars": bars}
    )
    return replace(found, swing=swing if swing != score.STRAIGHT else None)


def _sound(take: Take, role: str, voice: Mapping[str, Any], common: Mapping[str, Any]) -> Part:
    body = {k: v for k, v in _held(take, role, voice).items() if k in KIND_KEYS[SOUND]}
    sound = dict(body.get("sound", {}))
    entries = take.report.get("kit", ())
    heard: Mapping[str, Any] = next((e for e in entries if e.get("voice") == role), {})
    digest, origin = str(heard.get("hash", "")), None
    if not sound.get("synth") and HASH.fullmatch(digest):
        why = str(sound.get("why") or heard.get("why") or "")
        origin = take.origins.get(digest)
        said = {k: sound[k] for k in score.PINNED_KEYS if k in sound}
        if sound.get("hash") != digest and not (origin and origin.source == sound.get("from")):
            said = {}  # another recording than the score's
        said.pop("from", None)
        sound = {
            "role": str(sound.get("role") or role),
            "hash": digest,
            "why": why or f"the catalogue's pick for {take.benchmark}'s {role}",
            **said,
            **({"from": origin.source} if origin else {}),
        }
    body["sound"] = sound
    pitched = "notes" in voice or "phrases" in voice
    why = str(sound.get("why") or f"The {role} sound of {take.benchmark}, {take.title}.")
    found = _part(SOUND, role, body, source=take.source(role), why=why, common=common)
    if origin is not None:
        found = replace(found, licence=origin.licence, credit=origin.credit)
    return replace(found, pitched=pitched)


def _held(take: Take, role: str, voice: Mapping[str, Any]) -> dict[str, Any]:
    """The voice with each knob its track turns (REQ-BEN-24) held at the middle of
    the values it had, as a mix's moves are (REQ-ASM-11)."""
    lanes = [mix.turned(name, raw, role) for name, raw in voice.get("knobs", {}).items()]
    middle = {lane.target: round(lane.middle(int(take.raw["bars"])), 3) for lane in lanes}
    seconds = middle.pop(kit.LENGTH, None)
    return {
        **voice,
        **({"params": {**voice.get("params", {}), **middle}} if middle else {}),
        **({"seconds": seconds} if seconds is not None else {}),
    }


def _mix_body(raw: Mapping[str, Any]) -> dict[str, Any]:
    strips = {
        role: {k: v for k, v in voice.items() if k in STRIP_KEYS}
        for role, voice in raw["voices"].items()
        if STRIP_KEYS & set(voice)
    }
    body: dict[str, Any] = {"voices": strips} if strips else {}
    body.update({k: raw[k] for k in ("sends", "master", "sidechain") if k in raw})
    return body


def _form_body(raw: Mapping[str, Any]) -> dict[str, Any]:
    sections = []
    for section in raw["sections"]:
        play = [str(p).partition(score.CUE)[0] for p in section.get("play", ())]
        sections.append({**section, "play": list(dict.fromkeys(play))})
    return {"sections": sections}


# --- named, merged and written ---------------------------------------------------------


def _group(part: Part, project: str) -> str:
    if part.role:
        return part.role.lower().replace("_", "-")
    styles = sorted(part.styles.items(), key=lambda s: (-s[1], s[0]))
    return styles[0][0] if styles else project


def backfill(takes: Iterable[Take], folder: Path) -> list[Done]:
    """Write the parts of each take into ``folder``; one already there gains the take."""
    have = discover(root=folder)
    by_body = {p.digest: p for p in have.parts.values() if not p.own}
    taken = set(have.parts)
    done = []
    for take in sorted(takes, key=lambda t: not t.whole):  # a track names its parts first
        for made in parts_of(take):
            done.append(_one(made, take, folder, by_body, taken))
    return done


def _one(made: Part, take: Take, folder: Path, by_body: dict[str, Part], taken: set[str]) -> Done:
    label = f"{take.benchmark} {take.variant}"
    digest = body_digest(made.kind, made.role, made.body)
    known = by_body.get(digest)
    if known is not None:
        source = made.sources[0]
        if any(_same_take(s, source) for s in known.sources):
            return Done(known.id, label, "already had")
        known = replace(
            known,
            sources=(*known.sources, source),
            styles=_most(known.styles, made.styles),
            tags=tuple(dict.fromkeys((*known.tags, *made.tags))),
        )
        _save(known, folder)
        by_body[digest] = known
        return Done(known.id, label, "added the take to")
    part_id = _free_id(made, take, taken)
    named = replace(made, id=part_id, path=folder / f"{part_id}.toml")
    _save(named, folder)
    by_body[digest] = named
    taken.add(part_id)
    return Done(part_id, label, "wrote")


def _most(a: Mapping[str, float], b: Mapping[str, float]) -> dict[str, float]:
    """Each style at the better of its two fits."""
    return {style: max(a.get(style, 0.0), b.get(style, 0.0)) for style in sorted({*a, *b})}


def _same_take(a: Source, b: Source) -> bool:
    return (a.benchmark, a.variant, a.score, a.voice) == (b.benchmark, b.variant, b.score, b.voice)


def _free_id(made: Part, take: Take, taken: set[str]) -> str:
    stem = f"{made.kind}/{_group(made, take.project)}"
    name = take.benchmark.lower()
    for candidate in (name, f"{name}-{take.variant}"):
        if f"{stem}/{candidate}" not in taken:
            return f"{stem}/{candidate}"
    n = 2
    while f"{stem}/{name}-{take.variant}-{n}" in taken:
        n += 1
    return f"{stem}/{name}-{take.variant}-{n}"


def _save(part: Part, folder: Path) -> None:
    path = folder / f"{part.id}.toml"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(write.text(part), "utf-8")
