"""A part as the TOML file it is kept in (spec/components/briefs.md, REQ-PRT-01).

``text`` writes a part so that ``registry.read`` gives it back: its fields
first, then one ``[[source]]`` table per take, then its ``[body]``, whose
tables are written as a score writes them. Lists of tables (a form's sections)
are written one inline table to a line.
"""

from __future__ import annotations

import json
import re
from collections.abc import Mapping
from typing import Any

from mph.parts.registry import DEFAULT_BPM, METER, Part

BARE_KEY = re.compile(r"[A-Za-z0-9_-]+")


def key(name: str) -> str:
    return name if BARE_KEY.fullmatch(name) else json.dumps(name)


def value(found: Any) -> str:
    """One value, inline."""
    if isinstance(found, bool):
        return "true" if found else "false"
    if isinstance(found, str):
        return json.dumps(found, ensure_ascii=False)  # a TOML basic string is a JSON string
    if isinstance(found, int | float):
        return repr(found)
    if isinstance(found, list | tuple):
        return "[" + ", ".join(value(v) for v in found) + "]"
    if isinstance(found, Mapping):
        if not found:
            return "{}"
        return "{ " + ", ".join(f"{key(k)} = {value(v)}" for k, v in found.items()) + " }"
    raise TypeError(f"can't write {found!r} as TOML")


def _table(name: str, found: Mapping[str, Any]) -> list[str]:
    """A table and the tables inside it: plain values first, as TOML needs."""
    plain = {k: v for k, v in found.items() if not isinstance(v, Mapping) or not v}
    inner = {k: v for k, v in found.items() if isinstance(v, Mapping) and v}
    lines = [f"[{name}]"] if plain or not inner else []
    for k, v in plain.items():
        if isinstance(v, list) and v and all(isinstance(e, Mapping) for e in v):
            lines += [f"{key(k)} = [", *(f"  {value(e)}," for e in v), "]"]
        else:
            lines.append(f"{key(k)} = {value(v)}")
    for k, v in inner.items():
        lines += ["", *_table(f"{name}.{key(k)}", v)]
    return lines


def _head(part: Part) -> dict[str, Any]:
    """The part's fields, leaving out those at their defaults."""
    fields: list[tuple[bool, str, Any]] = [
        (True, "kind", part.kind),
        (bool(part.role), "role", part.role),
        (True, "styles", dict(part.styles)),
        (bool(part.tags), "tags", list(part.tags)),
        (bool(part.why), "why", part.why),
        (part.bpm != DEFAULT_BPM, "bpm", part.bpm),
        (part.bars != 1, "bars", part.bars),
        (part.swing is not None, "swing", part.swing),
        (bool(part.key), "key", part.key),
        (part.meter != METER, "meter", part.meter),
        (bool(part.syncopation), "syncopation", part.syncopation),
        (part.pitched, "pitched", True),
        (bool(part.made), "made", part.made),
        (bool(part.licence), "licence", part.licence),
        (bool(part.credit), "credit", part.credit),
        (part.lasts > 0, "lasts", part.lasts),
        (bool(part.form), "form", part.form),
        (part.follows is not None, "follows", part.follows.to_dict() if part.follows else {}),
    ]
    return {name: found for shown, name, found in fields if shown}


def text(part: Part) -> str:
    head = _head(part)
    wrote = "" if part.made else ", made by `mph parts backfill`"  # which adds takes to any
    lines = [
        f"# A part (spec/components/briefs.md, REQ-PRT-01){wrote}.",
        *(f"{key(k)} = {value(v)}" for k, v in head.items()),
    ]
    for source in part.sources:
        lines += ["", "[[source]]", *(f"{k} = {value(v)}" for k, v in source.to_dict().items())]
    lines += ["", *_table("body", part.body)]
    return "\n".join(lines) + "\n"
