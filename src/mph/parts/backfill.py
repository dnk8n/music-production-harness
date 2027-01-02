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
- the take's **mix**, when it has one, with the knobs its track turned;
- a whole track's **form**, its sections with the roles in each.

A track that `mph assemble` made is made of parts already (REQ-PRT-05). While
its scores are as they were written, each part a take of it played gains the
take, and only what its brief made itself becomes a part: a form it wrote out, a
mix its knobs turned, and a line in a drum's rhythm (``assembled.py``).

A take's variant is applied first, so a part is what Dean heard. A voice
that plays a recording's clips gives no parts: they are the recording's. One that
stayed under its level in the take, since its sound was too quiet for the most a gain
may add, doesn't give that sound.
A score says which styles its takes fit, and words for them, with its own
top-level ``styles`` and ``tags`` (an excerpt with its track's), which only
parts read; a variant's own stand in for the score's in its take. The
mix of a whole track has the tag ``production`` too: it was made for one. One that
is another version of a track says so, and what it shares with that one is one part
(``versions.py``).

A voice is a role of its name, unless its score says which it plays (``roles``,
which only parts read too). Of several that play one role at once, those that play
the same rows are layers: each gives its sound, and the first of them the pattern.
Any other is a piece of what they play together (one word of a phrase, one hit of a
break) and gives neither. A line that strikes every note of a lower one with it,
whole octaves over it, follows that one's role (REQ-ASM-19).

A part whose body is already in the folder isn't written twice: the take is
added to its sources, and what it fits to the part's styles and tags, since a
kick that passed in a techno take and a garage one fits both. Whole scores go
first, so a part a track and its excerpts share is named after the track. It
writes only into the folder it is given (``parts/`` in the repo, or the
user's first parts folder) and returns what it did. ``rated_again`` gives the
parts of that folder the stars their takes have now, where Dean changed them.
"""

from __future__ import annotations

import json
import math
import re
import sqlite3
import tomllib
from collections.abc import Iterable, Mapping, Sequence, Set
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

from mph.bench import audio, feedback, kit, levels, mix, projects, ratings, sc, score
from mph.bench.ratings import PASS, Rating
from mph.brief import fit, harmony, turnaround, turns
from mph.brief.backgrounds import BACKGROUNDS
from mph.brief.follow import LEVEL
from mph.parts import assembled, versions, write
from mph.parts.registry import (
    FORM,
    KEY,
    KIND_KEYS,
    MIX,
    PATTERN,
    PRODUCTION,
    ROLE,
    SOUND,
    Follows,
    Part,
    Source,
    body_digest,
    discover,
)

HASH = re.compile(r"[0-9a-f]{64}")
SAME_DB = 0.05  # closer than this, two levels are one
CHANCE_KEYS = ("drop", "double", "fumble", "nudge_ms", "maybe")
ROWS = (
    "grid",
    "pulse",
    "slices",
    "chop",
    "notes",
    "gate",
    "phrases",
)  # when a voice plays, and what
SYNTH_KIT = "synth-kit"
RENOISE = "renoise"
VERSION_OF = "version_of"  # a score's key for the track it is another version of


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
    made: assembled.Made | None = None  # what `mph assemble` made it from, if it did
    lasts: Mapping[str, float] = field(default_factory=dict)  # each recording's seconds, by hash
    faint: frozenset[str] = frozenset()  # the voices that stayed under their level (REQ-BEN-09)

    @property
    def roles(self) -> assembled.Roles:
        """The role each voice plays that isn't one by its name: in an assembled track,
        which may have several voices of one, or as its score says."""
        return self.raw.get("roles", {}) if self.made is None else self.made.roles

    def role(self, voice: str) -> str:
        """The role a voice plays."""
        return str(self.roles.get(voice, voice))

    def source(self, voice: str = "") -> Source:
        return Source(
            self.benchmark,
            self.variant,
            str(self.report["score_hash"]),
            voice,
            self.rating.stars,
            version_of=str(self.raw.get(VERSION_OF, "")),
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
    track = benchmark if whole else str(raw["excerpt"]["of"])
    tables = raw if whole else {**_track(track), "excerpt": raw["excerpt"]}
    _check_said(tables)
    files = dict.fromkeys(project.path(name).name for name in (track, benchmark))
    made = assembled.read(project.folder, files)
    found = []
    for variant in score.all_variants(loaded):
        report, rating = feedback.standing(renders, conn, benchmark, variant.name)
        if report is None or rating is None or not _passed(rating, report):
            continue
        applied = applied_variant(tables, variant.name, report)
        title = str(raw.get("title", benchmark))
        took = _origins(conn, report)
        found.append(
            Take(
                benchmark,
                variant.name,
                title,
                project.id,
                applied,
                report,
                rating,
                whole,
                took,
                made,
                _lasts(conn, report),
                _faint(renders / benchmark / str(report["score_hash"]), applied, report),
            )
        )
    return found


def _faint(folder: Path, raw: Mapping[str, Any], report: Mapping[str, Any]) -> frozenset[str]:
    """The voices that stayed under their level in a take, as its report says, or, for one
    made before reports did, the note that its render kept of each plug-in."""
    found = set()
    for heard in report.get("kit", ()):
        name = str(heard.get("voice"))
        note, voice = folder / feedback.made_sound(name), raw["voices"].get(name, {})
        if heard.get("under_db") or _was_faint(note, name, voice, float(heard.get("gain_db") or 0)):
            found.add(name)
    return frozenset(found)


def _was_faint(note: Path, name: str, voice: Mapping[str, Any], gain_db: float) -> bool:
    table = voice.get(versions.PLUGGED)
    if table is None or not note.is_file():
        return False
    matched = round(gain_db - float(table.get("gain_db", 0)), 2)  # without its fader
    if matched < levels.GAIN_RANGE_DB[1]:
        return False
    return levels.under_db(_level(name, voice), levels.hit_loudness(*audio.read(note))) > 0


def _check_said(raw: Mapping[str, Any]) -> None:
    """What a score says for its parts: ``roles`` name voices it has, and a role for
    each, its ``key`` is one, and it is a version of another track than itself."""
    if (key := raw.get("key")) is not None and not KEY.fullmatch(str(key)):
        raise score.ScoreError(f'{raw["id"]}: key is one such as "A minor", not {key!r}')
    for voice, role in raw.get("roles", {}).items():
        named = isinstance(role, str) and ROLE.fullmatch(role)
        if voice not in raw["voices"] or not named:
            raise score.ScoreError(
                f"{raw['id']}: roles says {voice} = {role!r}, but it gives each of the score's "
                'voices, by its name, the role it plays for parts, such as weight = "kick"'
            )
    first = raw.get(VERSION_OF)
    if first is not None and (first == raw["id"] or not str(first).startswith("BM-")):
        raise score.ScoreError(
            f"{raw['id']}: version_of is the id of the track that it is another version of, "
            f'such as "BM-HIT-00", not {first!r}'
        )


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


def _lasts(conn: sqlite3.Connection | None, report: Mapping[str, Any]) -> dict[str, float]:
    """How many seconds there are of each recording a take played."""
    hashes = sorted({str(entry.get("hash", "")) for entry in report.get("kit", ())})
    rows = (
        conn.execute(
            "SELECT hash, duration_s FROM asset WHERE hash IN (SELECT value FROM json_each(?))",
            (json.dumps(hashes),),
        )
        if conn
        else ()
    )
    return {str(digest): float(seconds) for digest, seconds in rows if seconds}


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
    own = ("swing", "feel", "styles", "tags", "key", "bpm", "sends")
    found.update({key: changes[key] for key in own if key in changes})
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
    common, (pieces, layers) = _common(take), _at_once(take)
    take = _at_one_level(take, pieces, layers)
    found = []
    for name, voice in take.raw["voices"].items():
        if "clips" in voice or name in pieces:
            continue  # a recording's, or not a part by itself
        if layers.get(name, [name])[0] == name:
            found.append(_pattern(take, name, voice, common))
        if name not in take.faint:
            found.append(_sound(take, name, voice, common))
    found += _mix(take, common)
    if _is_track(take):
        found += _form(take, common)
    return found


def _at_once(take: Take) -> tuple[set[str], dict[str, list[str]]]:
    """Of the voices that some section plays at once in one role: each that is a piece of
    what they play, and each that is a layer, with the same rows as the others, and which
    those are."""
    voices, pieces, layers = take.raw["voices"], set[str](), dict[str, list[str]]()
    for _, _, playing in assembled.sections(take.raw):
        by_role: dict[str, list[str]] = {}
        for name in (n for n in voices if n in playing):
            by_role.setdefault(take.role(name), []).append(name)
        for names in by_role.values():
            rows = {json.dumps([voices[name].get(row) for row in ROWS]) for name in names}
            if len(rows) > 1:
                pieces |= set(names)
            elif len(names) > len(layers.get(names[0], names[:1])):
                layers |= dict.fromkeys(names, names)
    return pieces, layers


def _at_one_level(take: Take, pieces: Set[str], layers: Mapping[str, Sequence[str]]) -> Take:
    """A take whose voices are as loud as parts of their roles: every sound of a role at the
    level of its first voice, a layer at that of them all together (REQ-BEN-09), and what
    the score asks of another voice beside that in the other's strip. Pieces keep theirs."""
    voices = dict(take.raw["voices"])
    by_role: dict[str, list[str]] = {}
    for name in voices:
        by_role.setdefault(take.role(name), []).append(name)
    for role, names in by_role.items():
        if pieces.isdisjoint(names):
            asked = {name: _asked(voices, layers.get(name, [name])) for name in names}
            level = asked[names[0]]
            for name, db in asked.items():
                voices[name] = _leveled(voices[name], role, level, db - level)
    return replace(take, raw={**take.raw, "voices": voices})


def _asked(voices: Mapping[str, Mapping[str, Any]], names: Sequence[str]) -> float:
    """How loud a score asks a hit of some layers to be together, before the strip of the
    first, which is the one a part of them gets."""
    strips = [float(voices[name].get("mix", {}).get(LEVEL, 0)) for name in names]
    heard = [_level(name, voices[name]) + strip for name, strip in zip(names, strips, strict=True)]
    return 10 * math.log10(sum(10 ** (db / 10) for db in heard)) - strips[0]


def _level(name: str, voice: Mapping[str, Any]) -> float:
    """How loud a score asks a hit of a voice to be, before its strip (REQ-BEN-09)."""
    role = voice.get("sound", {}).get("role") or name
    return levels.target(role) + float(voice.get("gain_db", 0))


def _leveled(voice: Mapping[str, Any], role: str, level: float, over: float) -> dict[str, Any]:
    """A voice whose sound is this loud in a role, and its strip so much louder."""
    found = dict(voice)
    gain = round(level - levels.target(voice.get("sound", {}).get("role") or role), 1)
    if not math.isclose(gain, float(voice.get("gain_db", 0)), abs_tol=SAME_DB):
        found.pop("gain_db", None)
        found |= {"gain_db": gain} if gain else {}
    if abs(over) > SAME_DB:
        strip, moves = voice.get("mix", {}), voice.get("automate", {})
        if lane := moves.get(LEVEL):
            moved = tuple(
                (bar, db if db <= mix.SILENT_DB else round(db + over, 1))
                for bar, db in turns.read(lane)
            )
            found["automate"] = {**moves, LEVEL: turns.written(moved)}
        else:
            db = float(strip.get(LEVEL, 0)) + over
            found["mix"] = {**strip, LEVEL: round(db, 1)}
    return found


def _common(take: Take) -> dict[str, Any]:
    """What each part of a take has from its score."""
    said = (str(t) for t in take.raw.get("tags", ()))
    tags = tuple(t for t in said if t != PRODUCTION)  # which says something of a mix alone
    return {"styles": _styles(take.raw), "tags": tags, "bpm": float(take.raw["bpm"])}


def _is_track(take: Take) -> bool:
    return take.whole and bool(take.raw.get("sections"))


def _mix(take: Take, common: Mapping[str, Any]) -> list[Part]:
    if not (body := assembled.mix_body(take.raw, take.roles)):
        return []
    said = tuple(str(t) for t in take.raw.get("tags", ()))
    tags = tuple(dict.fromkeys((*said, PRODUCTION))) if _is_track(take) else said
    why = f"The mix of {take.benchmark}, {take.title} ({take.variant})."
    made_for = {**common, "bars": int(take.raw["bars"]), "tags": tags}
    return [_part(MIX, "", body, source=take.source(), why=why, common=made_for)]


def _form(take: Take, common: Mapping[str, Any]) -> list[Part]:
    body = assembled.form_body(take.raw, take.roles)
    why = f"The form of {take.benchmark}, {take.title}."
    return [_part(FORM, "", body, source=take.source(), why=why, common=common)]


def given_back(take: Take, made: assembled.Made, have: Mapping[str, Part]) -> list[Part]:
    """What a take of an assembled track gives (REQ-PRT-05): each part it played, of
    those there are, to gain the take; and what its brief made itself."""
    common, heard = _common(take), _heard(take)
    found = []
    for played in made.parts:
        voice = next((name for name in played.voices if name in heard), "")
        if played.kind == PATTERN and voice in made.in_rhythm:  # its notes, but not its line
            line = _pattern(take, voice, take.raw["voices"][voice], common)
            found.append(replace(line, key=made.key))
            continue
        part = have.get(played.part)
        if part is None or part.digest != played.digest or not _as_it_is(take, part, voice):
            continue
        source = replace(take.source(voice), moved=played.moved)
        found.append(replace(part, sources=(source,), styles=common["styles"], tags=()))
    return [*found, *_by_the_brief(take, made, common)] if take.whole else found


def _by_the_brief(take: Take, made: assembled.Made, common: Mapping[str, Any]) -> list[Part]:
    """The mix a brief's knobs turned, and the form it wrote out, or gave another
    length: the one that mix's bars are counted in."""
    form = next((played for played in made.parts if played.kind == FORM), None)
    counted = form.part if form is not None and not form.moved else ""
    mixes = [replace(part, form=counted) for part in _mix(take, common)] if made.turned else []
    forms = _form(take, common) if form is None or (mixes and not counted) else []
    return [*mixes, *forms]


def _heard(take: Take) -> list[str]:
    """The voices that play in a take: a block of a track plays those of its bars."""
    first, last = take.raw.get("excerpt", {}).get("bars", (1, int(take.raw["bars"])))
    entries = [
        str(entry).partition(score.CUE)[0]
        for section in take.raw["sections"]
        if section["bars"][0] <= last and section["bars"][1] >= first
        for entry in section["play"]
    ]
    return list(dict.fromkeys(entries))


def _as_it_is(take: Take, part: Part, voice: str) -> bool:
    """Whether a take played one of its track's parts: a pattern or a sound that no
    voice in it plays wasn't heard, nor a sound that another stood in for or that stayed
    under its level, and a form only in the whole track."""
    if part.kind == MIX:
        return True
    if part.kind == FORM:
        return take.whole
    if not voice:
        return False
    played = take.raw["voices"][voice]
    if part.kind == SOUND and voice in take.faint:
        return False
    return part.kind == PATTERN or all(
        _but_its_level(played.get(key, {})) == _but_its_level(part.body.get(key, {}))
        for key in ("sound", "renoise")
    )


def _but_its_level(table: Mapping[str, Any]) -> dict[str, Any]:
    """A sound without the role its level is matched by, which a track may add."""
    return {k: v for k, v in table.items() if k != "role"}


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


def _pattern(take: Take, name: str, voice: Mapping[str, Any], common: Mapping[str, Any]) -> Part:
    role = take.role(name)
    body = {k: v for k, v in voice.items() if k in KIND_KEYS[PATTERN]}
    starts = (first for first, _, playing in assembled.sections(take.raw) if name in playing)
    body = fit.rotated(body, 1 - next(starts, 1))  # from where its first section starts it
    if take.made is not None:  # one bar that mph wrote out over a phrase is still one
        body = turnaround.loop(body, role)
    if "notes" in body and not body.get("chord") and (held := voice["sound"].get("chord")):
        body["chord"] = list(held)  # its recording's (REQ-BEN-25)
    if chokes := body.get("chokes"):
        body["chokes"] = list(dict.fromkeys(take.role(str(other)) for other in chokes))
    phrases = list(body.get("phrases", {}).values())
    first = phrases[0].get("gate") if phrases else ""
    grid = str(body.get("gate") or body.get("grid") or body.get("chop") or first)
    bars = len(score.bars_of(grid)) if grid else 1
    why = f"The {role} of {take.benchmark}, {take.title} ({take.variant})."
    swing = float(take.raw.get("swing", score.STRAIGHT))
    found = _part(
        PATTERN, role, body, source=take.source(name), why=why, common={**common, "bars": bars}
    )
    return replace(
        found,
        swing=swing if swing != score.STRAIGHT else None,
        key=str(take.raw.get("key", "")) if harmony.pitched(body) else "",
        follows=_follows(take, name),
    )


def _follows(take: Take, name: str) -> Follows | None:
    """The role whose line a voice plays note for note, whole octaves over it: the lowest
    there is. A line of a note or less to a bar says nothing, as a chord's every root is
    the same."""
    voices = take.raw["voices"]
    own = voices[name]
    if "notes" not in own or harmony.strokes_a_bar(own) <= 1:
        return None
    over = {
        take.role(other): octaves
        for other, voice in voices.items()
        if take.role(other) != take.role(name) and (octaves := harmony.over(own, voice))
    }
    lowest = max(over, key=lambda role: over[role], default="")
    return Follows(lowest, over[lowest]) if over and over[lowest] > 0 else None


def _sound(take: Take, name: str, voice: Mapping[str, Any], common: Mapping[str, Any]) -> Part:
    role = take.role(name)
    body = {k: v for k, v in _held(take, role, voice).items() if k in KIND_KEYS[SOUND]}
    sound = dict(body.get("sound", {}))
    entries = take.report.get("kit", ())
    heard: Mapping[str, Any] = next((e for e in entries if e.get("voice") == name), {})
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
    found = _part(SOUND, role, body, source=take.source(name), why=why, common=common)
    if origin is not None:
        found = replace(found, licence=origin.licence, credit=origin.credit)
    if role in BACKGROUNDS and (seconds := take.lasts.get(digest)):  # so that it can go on
        found = replace(found, lasts=math.floor(seconds * 10) / 10)  # in it (REQ-ASM-22)
    return replace(found, pitched=pitched)


def _held(take: Take, role: str, voice: Mapping[str, Any]) -> dict[str, Any]:
    """The voice with each knob its track turns (REQ-BEN-24) held at the middle of
    the values it had, as a mix's moves are (REQ-ASM-11)."""
    lanes = [mix.turned(name, raw, role) for name, raw in voice.get("knobs", {}).items()]
    middle = {
        lane.target: round(lane.middle(int(take.raw["bars"])), 3)
        for lane in lanes
        if lane.target != score.START  # its sound says where the first hit starts
    }
    seconds = middle.pop(kit.LENGTH, None)
    return {
        **voice,
        **({"params": {**voice.get("params", {}), **middle}} if middle else {}),
        **({"seconds": seconds} if seconds is not None else {}),
    }


# --- named, merged and written ---------------------------------------------------------


def _group(part: Part, project: str) -> str:
    if part.role:
        return part.role.lower().replace("_", "-")
    styles = sorted(part.styles.items(), key=lambda s: (-s[1], s[0]))
    return styles[0][0] if styles else project


def backfill(takes: Iterable[Take], folder: Path) -> list[Done]:
    """Write the parts of each take into ``folder``; one already there gains the take."""
    have = discover(root=folder)
    own = [p for p in have.parts.values() if not p.own]
    by_body = {p.digest: p for p in sorted(own, key=lambda p: bool(p.sources))}
    taken = set(have.parts)
    done = []
    for take in sorted(takes, key=lambda t: not t.whole):  # a track names its parts first
        if take.made is None or take.made.edited:
            found = parts_of(take)
        else:
            now = {**have.parts, **{part.id: part for part in by_body.values()}}
            found = given_back(take, take.made, now)
        for made in found:
            done.append(_one(made, take, folder, by_body, taken))
    return done


def rated_again(conn: sqlite3.Connection | None, folder: Path) -> list[Done]:
    """Each part in ``folder`` records the stars its takes have now. Dean may have heard
    one again since and given it others, too few to pass among them (REQ-FBK-02)."""
    rated: dict[str, list[Rating]] = {}
    done = []
    for part in [p for p in discover(root=folder).parts.values() if not p.own]:
        now = []
        for was in part.sources:
            if was.benchmark not in rated:
                rated[was.benchmark] = ratings.history(conn, was.benchmark)
            stands = ratings.stood_on(was.score, rated[was.benchmark])
            stars = was.stars if stands is None or stands.cleared else stands.stars
            now.append(replace(was, stars=stars))
            if stars != was.stars:
                before = "unrated" if was.stars is None else was.stars
                take = f"{was.benchmark} {was.variant}: {before} to {stars}"
                done.append(Done(part.id, take, "changed the stars of"))
        if tuple(now) != part.sources:
            _save(replace(part, sources=tuple(now)), folder)
    return done


def _one(made: Part, take: Take, folder: Path, by_body: dict[str, Part], taken: set[str]) -> Done:
    label = f"{take.benchmark} {take.variant}"
    digest = body_digest(made.kind, made.role, made.body)
    known = by_body.get(digest) or versions.known(
        made, by_body.values(), plays_plug_ins=take.report.get("engine") == RENOISE
    )
    if known is not None:
        source = made.sources[0]
        if any(_same_take(s, source) for s in known.sources):
            return Done(known.id, label, "already had")
        known = replace(
            known,
            body=versions.both(known, made),
            sources=(*known.sources, source),
            styles=_most(known.styles, made.styles),
            tags=tuple(dict.fromkeys((*known.tags, *made.tags))),
        )
        _save(known, folder)
        by_body.update({found: known for found, part in by_body.items() if part.id == known.id})
        by_body[known.digest] = known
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
    name, voice = take.benchmark.lower(), made.sources[0].voice
    if voice != made.role:  # one of several that play this role in it, perhaps
        name += f"-{voice.lower().replace('_', '-')}"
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
