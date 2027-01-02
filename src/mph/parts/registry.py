"""Parts: the music mph already knows, as files (spec/components/briefs.md:
REQ-PRT-01, REQ-PRT-02).

A part is a TOML file under ``parts/`` in the repo (Dean's parts) or under a
folder in ``[parts].folders`` (the user's own). Its id is its path under that
folder without ``.toml``: ``<kind>/<group>/<name>``, where the group of a
pattern or a sound is its role (``pattern/bass/rolling-offbeat``). A user's
part with the id of one of Dean's is used instead of it.

Each part says what it is (``kind``, and ``role`` for a pattern or a sound),
how well it fits each style, its tags and why, where it came from (one
``[[source]]`` table per take, each with that take's stars, or ``made``, or both
when a take played one that was made), the tempo and bars it was played at, and
its ``body``: what a score holds for it, written as a score writes it
(``KIND_KEYS``). ``scores.score_of`` loads any part into a score. A line that plays
another role's, some octaves over it, says whose (``follows``).

Problems are collected rather than raised, so one broken part doesn't hide the
rest, as projects do (REQ-PRJ-06).
"""

from __future__ import annotations

import hashlib
import json
import re
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from mph.bench import projects
from mph.config import Config

ROOT = projects.CHECKOUT / "parts"  # Dean's parts, in the repo
SUFFIX = ".toml"
PATTERN, SOUND, MIX, FORM = "pattern", "sound", "mix", "form"
KINDS = (PATTERN, SOUND, MIX, FORM)
ROLED = (PATTERN, SOUND)  # kinds that are one role's
METER = "4/4"  # mph plays four beats to the bar (spec/components/briefs.md, REQ-BRF-03)
DEFAULT_BPM = 120.0
STRAIGHT = 0.5  # swing: none
PRODUCTION = "production"  # the tag of a mix made for a whole track (REQ-PRT-03)
ID = re.compile(r"(pattern|sound|mix|form)/[a-z0-9][a-z0-9_-]*/[a-z0-9][a-z0-9_-]*")
ROLE = re.compile(r"[A-Za-z0-9_]+")  # a voice's name in a score
STYLE = re.compile(r"[a-z0-9]+(?:-[a-z0-9]+)*")
KEY = re.compile(r"[A-G][#b]? (major|minor)")  # as a brief writes its own

# What a part's body may hold, as a score writes it (REQ-PRT-02).
KIND_KEYS: Mapping[str, frozenset[str]] = {
    PATTERN: frozenset(
        {
            "grid",
            "pulse",
            "slices",
            "chop",
            "pitch",
            "reverse",
            "roll",
            "soft",
            "velocities",
            "ramp",
            "humanise",
            "chokes",
            "notes",
            "gate",
            "accent",
            "slide",
            "chord",
            "syllables",
            "phrases",
            "drop",
            "double",
            "fumble",
            "nudge_ms",
            "maybe",
            "throws",
        }
    ),
    SOUND: frozenset({"sound", "params", "seconds", "gain_db", "renoise"}),
    MIX: frozenset({"voices", "sends", "master", "sidechain"}),
    FORM: frozenset({"sections"}),
}
REQUIRED: Mapping[str, frozenset[str]] = {
    PATTERN: frozenset(),
    SOUND: frozenset({"sound"}),
    MIX: frozenset(),
    FORM: frozenset({"sections"}),
}
STRIP_KEYS = frozenset({"mix", "automate"})  # what a mix holds for each role, as a score does
KNOB_KEYS = frozenset({"knobs", "synth"})  # and the knobs it turns, on the synth they belong to
PART_KEYS = frozenset(
    {
        "kind",
        "role",
        "styles",
        "tags",
        "source",
        "made",
        "bpm",
        "bars",
        "why",
        "body",
        "meter",
        "syncopation",
        "pitched",
        "swing",
        "key",
        "licence",
        "credit",
        "lasts",
        "form",
        "follows",
    }
)
SOURCE_KEYS = ("benchmark", "variant", "score", "voice", "stars", "moved", "version_of")


class PartError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class Source:
    """A take a part came from, and its stars when the part was made."""

    benchmark: str
    variant: str
    score: str  # the render's score hash
    voice: str = ""  # for a pattern or a sound
    stars: int | None = None  # None: Dean hadn't rated it
    moved: bool = False  # it played in another key, or over other sections, than the part has
    version_of: str = ""  # the track its benchmark is another version of (REQ-PRT-03)

    @property
    def track(self) -> str:
        """The benchmark that stands for every version of its track: itself, when it is the
        only one or the first."""
        return self.version_of or self.benchmark

    def to_dict(self) -> dict[str, Any]:
        found: dict[str, Any] = {
            "benchmark": self.benchmark,
            "variant": self.variant,
            "score": self.score,
        }
        if self.voice:
            found["voice"] = self.voice
        if self.stars is not None:
            found["stars"] = self.stars
        if self.moved:
            found["moved"] = True
        if self.version_of:
            found["version_of"] = self.version_of
        return found


@dataclass(frozen=True, slots=True)
class Follows:
    """Whose line a pattern plays, and how many octaves over it (REQ-ASM-19)."""

    role: str
    octaves: int

    def to_dict(self) -> dict[str, Any]:
        return {"role": self.role, "octaves": self.octaves}


@dataclass(frozen=True, slots=True)
class Part:
    id: str  # <kind>/<group>/<name>
    kind: str
    path: Path
    body: Mapping[str, Any]
    own: bool = False  # the user's, from [parts].folders
    role: str = ""  # a pattern's or a sound's
    styles: Mapping[str, float] = field(default_factory=dict)
    tags: tuple[str, ...] = ()
    sources: tuple[Source, ...] = ()
    made: str = ""
    bpm: float = DEFAULT_BPM
    bars: int = 1
    why: str = ""
    meter: str = METER
    syncopation: str = ""  # a pattern's class (REQ-BEN-22)
    pitched: bool = False  # a sound that plays notes
    swing: float | None = None  # a pattern's swing as its take played it (REQ-BEN-13)
    key: str = ""  # the key a pattern was written in, such as "C minor", if it says one
    licence: str = ""  # a recording's, as the catalogue writes it: cc0, cc-by (REQ-CAT-07)
    credit: str = ""  # and its name, who made it and where it is from
    lasts: float = 0.0  # and how many seconds of it there are, if it says (REQ-ASM-22)
    form: str = ""  # a mix's: the form its automation was written over, if it names one
    follows: Follows | None = None  # a pattern's: the line it plays, if that is another role's

    @property
    def name(self) -> str:
        """The last part of its id, which the halves of one part share."""
        return self.id.rpartition("/")[2]

    @property
    def stars(self) -> int | None:
        """The most stars a take it came from earned, or None if none was rated."""
        rated = [s.stars for s in self.sources if s.stars is not None]
        return max(rated) if rated else None

    @property
    def takes(self) -> frozenset[tuple[str, str]]:
        """The takes that played it as it is, each a benchmark and its render's score
        hash: parts that share one go together as they are written."""
        return frozenset((s.benchmark, s.score) for s in self.sources if not s.moved)

    @property
    def digest(self) -> str:
        """The body's hash: two parts with the same body are the same part."""
        return body_digest(self.kind, self.role, self.body)

    def fit(self, style: str) -> float:
        return float(self.styles.get(style, 0.0))

    def roles(self) -> list[str]:
        """The roles it plays or names: its own, or those of a mix or a form."""
        if self.role:
            return [self.role]
        if self.kind == MIX:
            return sorted(_mix_roles(self.body))
        names = (entry for s in self.body.get("sections", ()) for entry in s.get("play", ()))
        return sorted({str(name) for name in names})


def body_digest(kind: str, role: str, body: Mapping[str, Any]) -> str:
    payload = json.dumps({"kind": kind, "role": role, "body": body}, sort_keys=True)
    return hashlib.blake2b(payload.encode(), digest_size=8).hexdigest()


def _mix_roles(body: Mapping[str, Any]) -> set[str]:
    found = set(body.get("voices", {}))
    sidechain = body.get("sidechain", {})
    if "trigger" in sidechain:
        found.add(str(sidechain["trigger"]))
    found.update(str(t) for t in sidechain.get("targets", ()))
    return found


@dataclass(frozen=True, slots=True)
class Registry:
    """Every part found: Dean's, with the user's own in place of any that share an id."""

    parts: Mapping[str, Part]
    problems: tuple[str, ...] = ()

    def get(self, part_id: str) -> Part | None:
        return self.parts.get(part_id)

    def of(self, kind: str, role: str = "") -> list[Part]:
        return [p for p in self.parts.values() if p.kind == kind and (not role or p.role == role)]

    def styles(self) -> set[str]:
        """Every style some part fits."""
        return {s for p in self.parts.values() for s, w in p.styles.items() if w > 0}


def folders_of(cfg: Config) -> tuple[Path, ...]:
    return cfg.parts.folders


def discover(own: Sequence[Path] = (), root: Path | None = None) -> Registry:
    """Dean's parts under ``root`` (the repo's by default), then the user's own."""
    root = ROOT if root is None else root
    problems: list[str] = []
    found: dict[str, Part] = {}
    for folder, mine in ((root, False), *((f, True) for f in own)):
        if not folder.is_dir():
            if mine:
                problems.append(
                    f"{folder} isn't a folder: make it, or take it out of [parts].folders"
                )
            continue
        for path in sorted(folder.rglob(f"*{SUFFIX}")):
            try:
                part = read(path, folder, own=mine)
            except PartError as exc:
                problems.append(f"{path}: {exc}")
                continue
            found[part.id] = part  # the user's own come later, so they win
    return Registry(dict(sorted(found.items())), tuple(problems))


def read(path: Path, folder: Path, *, own: bool = False) -> Part:
    """The part in ``path``, whose id is its path under ``folder``."""
    part_id = path.relative_to(folder).with_suffix("").as_posix()
    try:
        raw = tomllib.loads(path.read_text("utf-8"))
    except (OSError, UnicodeDecodeError, tomllib.TOMLDecodeError) as exc:
        raise PartError(f"can't be read: {exc}") from exc
    return parse(part_id, raw, path=path, own=own)


def parse(part_id: str, raw: Mapping[str, Any], *, path: Path = Path(), own: bool = False) -> Part:
    if not ID.fullmatch(part_id):
        raise PartError(
            f"its id {part_id!r} must be <kind>/<group>/<name>, in lower-case words "
            f"(the kind one of {', '.join(KINDS)})"
        )
    if unknown := sorted(set(raw) - PART_KEYS):
        raise PartError(f"unknown keys {unknown} (a part takes {', '.join(sorted(PART_KEYS))})")
    kind = _kind(part_id, raw)
    role = _role(part_id, kind, raw)
    body = _body(kind, raw.get("body"))
    licence, credit = _text(raw, "licence"), _text(raw, "credit")
    if "from" in body.get("sound", {}) and not (licence and credit):
        raise PartError(
            "a sound that says where its recording is from needs its licence (such as cc0) "
            "and its credit: its name, who made it, and its page"
        )
    return Part(
        id=part_id,
        kind=kind,
        path=path,
        body=body,
        own=own,
        role=role,
        styles=_styles(raw.get("styles", {})),
        tags=_words(raw.get("tags", []), "tags"),
        sources=_sources(raw),
        made=_text(raw, "made"),
        bpm=_number(raw.get("bpm", DEFAULT_BPM), "bpm", above=0),
        bars=int(_number(raw.get("bars", 1), "bars", above=0, whole=True)),
        why=_text(raw, "why"),
        meter=_meter(raw.get("meter", METER)),
        syncopation=_text(raw, "syncopation"),
        pitched=_flag(raw.get("pitched", False), "pitched"),
        swing=_swing(raw.get("swing")),
        key=_key(raw),
        licence=licence,
        credit=credit,
        lasts=_lasts(body, raw),
        form=_form(kind, raw),
        follows=_follows(kind, role, body, raw),
    )


def _kind(part_id: str, raw: Mapping[str, Any]) -> str:
    kind = raw.get("kind")
    if kind not in KINDS:
        raise PartError(f"kind must be one of {', '.join(KINDS)}")
    if not part_id.startswith(f"{kind}/"):
        raise PartError(f"a {kind} part lives under {kind}/, not {part_id.partition('/')[0]}/")
    return str(kind)


def _role(part_id: str, kind: str, raw: Mapping[str, Any]) -> str:
    role = raw.get("role", "")
    if kind not in ROLED:
        if role:
            raise PartError(f"a {kind} part names its roles in its body, so it takes no role")
        return ""
    if not isinstance(role, str) or not ROLE.fullmatch(role):
        raise PartError(f"a {kind} part needs its role, the voice's name (such as kick or bass)")
    group = part_id.split("/")[1]
    if group != role.lower().replace("_", "-"):
        raise PartError(f"a {kind} part for {role} lives under {kind}/{role.lower()}/")
    return role


def _body(kind: str, raw: object) -> dict[str, Any]:
    if not isinstance(raw, dict) or not raw:
        raise PartError("needs its body: what a score holds for it (REQ-PRT-02)")
    if unknown := sorted(set(raw) - KIND_KEYS[kind]):
        raise PartError(
            f"a {kind} part's body holds {', '.join(sorted(KIND_KEYS[kind]))}, "
            f"not {', '.join(unknown)}"
        )
    if missing := sorted(REQUIRED[kind] - set(raw)):
        raise PartError(f"a {kind} part's body needs {', '.join(missing)}")
    if kind == MIX:
        _mix_body(raw)
    if kind == FORM:
        _form_body(raw)
    return dict(raw)


def _mix_body(raw: Mapping[str, Any]) -> None:
    voices = raw.get("voices", {})
    if not isinstance(voices, dict):
        raise PartError("a mix's voices is a table of roles")
    for role, table in voices.items():
        if not isinstance(table, dict) or not table or set(table) - STRIP_KEYS - KNOB_KEYS:
            raise PartError(
                f"a mix holds only each role's mix and automate tables, and its synth's knobs "
                f"({role})"
            )
        if len(KNOB_KEYS & set(table)) == 1:
            raise PartError(f"a mix that turns a synth's knobs names the synth, and both ({role})")


def _form_body(raw: Mapping[str, Any]) -> None:
    sections = raw["sections"]
    if not isinstance(sections, list) or not sections:
        raise PartError("a form's sections is a list of tables, as a score's is")
    for section in sections:
        play = section.get("play", []) if isinstance(section, dict) else None
        if not isinstance(play, list) or not all(
            isinstance(p, str) and ROLE.fullmatch(p) for p in play
        ):
            raise PartError("a form's sections play roles by name, with no cues")


def _styles(raw: object) -> dict[str, float]:
    if not isinstance(raw, dict):
        raise PartError("styles is a table of styles and how well it fits each, from 0 to 1")
    found = {}
    for name, weight in raw.items():
        if not STYLE.fullmatch(str(name)):
            raise PartError(f"style {name!r} must be lower-case words joined by hyphens")
        found[str(name)] = _number(weight, f"styles.{name}", above=None, most=1.0)
    return dict(sorted(found.items()))


def _sources(raw: Mapping[str, Any]) -> tuple[Source, ...]:
    entries = raw.get("source", [])
    if not isinstance(entries, list):
        raise PartError("each source is a [[source]] table")
    if not entries and not raw.get("made"):
        raise PartError("give the takes it came from ([[source]]) or how it was made (made)")
    found = []
    for entry in entries:
        if not isinstance(entry, dict) or set(entry) - set(SOURCE_KEYS):
            raise PartError(f"a source takes {', '.join(SOURCE_KEYS)}")
        if not all(isinstance(entry.get(k), str) for k in ("benchmark", "variant", "score")):
            raise PartError("a source needs its benchmark, variant and score hash")
        stars = entry.get("stars")
        if stars is not None and (not isinstance(stars, int) or not 0 <= stars <= 5):  # noqa: PLR2004
            raise PartError("a source's stars are a whole number from 0 to 5")
        found.append(
            Source(
                entry["benchmark"],
                entry["variant"],
                entry["score"],
                str(entry.get("voice", "")),
                stars,
                _flag(entry.get("moved", False), "a source's moved"),
                str(entry.get("version_of", "")),
            )
        )
    return tuple(found)


def _text(raw: Mapping[str, Any], key: str) -> str:
    value = raw.get(key, "")
    if not isinstance(value, str):
        raise PartError(f"{key} must be text")
    return value.strip()


def _words(raw: object, key: str) -> tuple[str, ...]:
    if not isinstance(raw, list) or not all(isinstance(w, str) and w for w in raw):
        raise PartError(f"{key} is a list of words")
    return tuple(raw)


def _number(
    raw: object,
    key: str,
    *,
    above: float | None = None,
    most: float | None = None,
    whole: bool = False,
) -> float:
    kinds = int if whole else int | float
    if isinstance(raw, bool) or not isinstance(raw, kinds):
        raise PartError(f"{key} must be a {'whole ' if whole else ''}number")
    value = float(raw)
    if above is not None and value <= above:
        raise PartError(f"{key} must be above {above:g}")
    if (above is None and value < 0) or (most is not None and value > most):
        raise PartError(f"{key} must be from 0 to {most:g}")
    return value


def _meter(raw: object) -> str:
    if raw != METER:
        raise PartError(f"meter is {METER}: mph plays four beats to the bar")
    return METER


def _swing(raw: object) -> float | None:
    if raw is None:
        return None
    swing = _number(raw, "swing", above=None, most=1.0)
    if swing < STRAIGHT:
        raise PartError("swing is from 0.5 (straight) to under 1, as a score's is")
    return swing


def _key(raw: Mapping[str, Any]) -> str:
    key = _text(raw, "key")
    if key and not KEY.fullmatch(key):
        raise PartError('key is one such as "A minor" or "F# major"')
    return key


def _lasts(body: Mapping[str, Any], raw: Mapping[str, Any]) -> float:
    if "lasts" not in raw:
        return 0.0
    if not body.get("sound", {}).get("hash"):
        raise PartError("lasts is how many seconds long a sound's recording is, and this has none")
    return _number(raw["lasts"], "lasts", above=0)


def _form(kind: str, raw: Mapping[str, Any]) -> str:
    form = _text(raw, "form")
    if form and (kind != MIX or not ID.fullmatch(form) or not form.startswith(f"{FORM}/")):
        raise PartError("form is the id of the form part a mix's automation was written over")
    return form


def _follows(
    kind: str, role: str, body: Mapping[str, Any], raw: Mapping[str, Any]
) -> Follows | None:
    found = raw.get("follows")
    if found is None:
        return None
    if (
        kind != PATTERN
        or "notes" not in body
        or not isinstance(found, dict)
        or set(found) != {"role", "octaves"}
        or not isinstance(found["role"], str)
        or not ROLE.fullmatch(found["role"])
        or found["role"] == role
        or type(found["octaves"]) is not int
    ):
        raise PartError(
            "follows says whose line a pattern with notes plays, and how far over it, such as "
            '{ role = "sub", octaves = 1 }'
        )
    return Follows(found["role"], found["octaves"])


def _flag(raw: object, key: str) -> bool:
    if not isinstance(raw, bool):
        raise PartError(f"{key} is true or false")
    return raw
