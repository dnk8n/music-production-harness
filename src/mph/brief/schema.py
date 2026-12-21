"""The brief's schema, and a validator for it (spec/components/briefs.md: REQ-BRF-02).

The fields of a brief live in one place, ``schema.json`` (JSON Schema, draft
2020-12): ``mph brief check`` validates against it, and Booth draws its intake
form from it (REQ-UX-16). Each field carries the spec table's words as its
``description`` and its default, so a test can hold the two together.

The validator here reads only the keywords the schema uses (``KEYWORDS``) and
refuses any other, so the subset is explicit and mph needs no new library for
it. The tests hold it to the reference validator, ``jsonschema``, on the schema
itself and on good and bad briefs. Problems are said in plain words, with the
field they are in: ``bpm: must be a tempo such as 128, or a range such as [124,
130]``.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterator, Mapping
from functools import cache
from importlib import resources
from typing import Any

# What the validator checks, and what it only carries for people and Booth.
CHECKS = frozenset(
    {
        "type",
        "enum",
        "properties",
        "required",
        "additionalProperties",
        "propertyNames",
        "minProperties",
        "items",
        "minItems",
        "maxItems",
        "uniqueItems",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "minLength",
        "pattern",
        "oneOf",
        "anyOf",
    }
)
NOTES = frozenset({"$schema", "$id", "title", "description", "default", "x-default"})
KEYWORDS = CHECKS | NOTES
TYPES: Mapping[str, str] = {
    "object": "a table",
    "array": "a list",
    "string": "text",
    "integer": "a whole number",
    "number": "a number",
    "boolean": "true or false",
}

Schema = Mapping[str, Any]


class SchemaError(ValueError):
    """The schema uses a keyword this validator doesn't check."""


@cache
def brief_schema() -> Schema:
    text = resources.files("mph.brief").joinpath("schema.json").read_text("utf-8")
    found: Schema = json.loads(text)
    unknown = sorted(set(_keywords(found)) - KEYWORDS)
    if unknown:
        raise SchemaError(f"schema.json uses keywords mph's validator doesn't check: {unknown}")
    return found


def _keywords(schema: Schema) -> Iterator[str]:
    """Every keyword in ``schema`` and the schemas inside it."""
    for key, value in schema.items():
        yield key
        if key == "properties":
            for inner in value.values():
                yield from _keywords(inner)
        elif key in ("oneOf", "anyOf"):
            for inner in value:
                yield from _keywords(inner)
        elif key in ("items", "additionalProperties", "propertyNames") and isinstance(value, dict):
            yield from _keywords(value)


def problems(value: object, schema: Schema | None = None) -> list[str]:
    """What is wrong with ``value`` against ``schema`` (the brief's by default)."""
    return _check(value, brief_schema() if schema is None else schema, "")


def _where(path: str) -> str:
    return path or "the brief"


def _join(path: str, key: object) -> str:
    return f"{path}.{key}" if path else str(key)


def _is(value: object, kind: str) -> bool:
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, int | float) and not isinstance(value, bool)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "string":
        return isinstance(value, str)
    if kind == "array":
        return isinstance(value, list)
    return isinstance(value, dict)


def _check(value: object, schema: Schema, path: str) -> list[str]:
    found = _alternatives(value, schema, path)
    kind = schema.get("type")
    if kind is not None and not _is(value, kind):
        return [*found, f"{_where(path)}: must be {TYPES[kind]}{_shown(schema)}"]
    if "enum" in schema and value not in schema["enum"]:
        return [*found, f"{_where(path)}: must be one of {', '.join(map(_text, schema['enum']))}"]
    return found + _inside(value, schema, path)


def _inside(value: object, schema: Schema, path: str) -> list[str]:
    """What is wrong within a value of the right type."""
    if isinstance(value, dict):
        return _table(value, schema, path)
    if isinstance(value, list):
        return _list(value, schema, path)
    if isinstance(value, str):
        return _string(value, schema, path)
    if isinstance(value, int | float) and not isinstance(value, bool):
        return _number(value, schema, path)
    return []


def _shown(schema: Schema) -> str:
    return f": {schema['title']}" if "title" in schema else ""


def _text(value: object) -> str:
    return json.dumps(value)


def _alternatives(value: object, schema: Schema, path: str) -> list[str]:
    """``oneOf`` needs exactly one alternative to fit, ``anyOf`` at least one."""
    found: list[str] = []
    if "anyOf" in schema:
        options = schema["anyOf"]
        if not any(not _check(value, option, path) for option in options):
            titles = " or ".join(option.get("title", "?") for option in options)
            found.append(f"{_where(path)}: needs {titles}")
    if "oneOf" in schema:
        options = schema["oneOf"]
        fits = [option for option in options if not _check(value, option, path)]
        if len(fits) != 1:
            titles = ", or ".join(option.get("title", "?") for option in options)
            found.append(f"{_where(path)}: must be {titles}")
    return found


def _table(value: dict[str, Any], schema: Schema, path: str) -> list[str]:
    found = [
        f"{_where(path)}: needs {key}" for key in schema.get("required", ()) if key not in value
    ]
    if len(value) < schema.get("minProperties", 0):
        found.append(f"{_where(path)}: can't be empty")
    properties = schema.get("properties", {})
    extra = schema.get("additionalProperties", True)
    names = schema.get("propertyNames")
    for key, inner in value.items():
        if names is not None and _check(key, names, ""):
            found.append(f"{_join(path, key)}: its name must be {names.get('title', 'valid')}")
        elif key in properties:
            found += _check(inner, properties[key], _join(path, key))
        elif extra is False:
            known = ", ".join(properties)
            found.append(f"{_join(path, key)}: isn't a field (it takes {known})")
        elif isinstance(extra, dict):
            found += _check(inner, extra, _join(path, key))
    return found


def _list(value: list[Any], schema: Schema, path: str) -> list[str]:
    shown = _shown(schema)
    if len(value) < schema.get("minItems", 0) or len(value) > schema.get("maxItems", len(value)):
        return [f"{_where(path)}: has {len(value)} entries{shown or ', too few or too many'}"]
    if schema.get("uniqueItems") and len({_text(v) for v in value}) != len(value):
        return [f"{_where(path)}: lists something twice"]
    items = schema.get("items")
    if items is None:
        return []
    return [p for n, v in enumerate(value, 1) for p in _check(v, items, f"{_where(path)}[{n}]")]


def _string(value: str, schema: Schema, path: str) -> list[str]:
    if len(value) < schema.get("minLength", 0):
        return [f"{_where(path)}: can't be empty"]
    if "pattern" in schema and not re.search(schema["pattern"], value):
        return [f"{_where(path)}: {value!r} isn't {schema.get('title', 'written as it should be')}"]
    return []


def _number(value: float, schema: Schema, path: str) -> list[str]:
    if "minimum" in schema and value < schema["minimum"]:
        return [f"{_where(path)}: must be {schema['minimum']} or more"]
    if "maximum" in schema and value > schema["maximum"]:
        return [f"{_where(path)}: must be {schema['maximum']} or less"]
    if "exclusiveMinimum" in schema and value <= schema["exclusiveMinimum"]:
        return [f"{_where(path)}: must be above {schema['exclusiveMinimum']}"]
    return []
