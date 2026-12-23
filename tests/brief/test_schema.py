"""The brief's schema and its validator (spec/components/briefs.md: REQ-BRF-02)."""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Any

import jsonschema
import pytest

from mph import release
from mph.brief import schema

SPEC = Path(__file__).resolve().parents[2] / "spec" / "components" / "briefs.md"
HASH = "ab" * 32


def table_rows() -> list[tuple[list[str], str, str]]:
    """REQ-BRF-02's table: each row's fields, what they say, and their defaults."""
    text = SPEC.read_text("utf-8")
    section = text.split("### REQ-BRF-02", 1)[1].split("\n### ", 1)[0]
    rows = []
    for line in section.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split(" | ")]
        if not line.startswith("| `") or len(cells) != 3:
            continue
        fields = [f.strip("`[]") for f in cells[0].split(", ")]
        rows.append((fields, cells[1], cells[2]))
    return rows


def literal(cell: str) -> tuple[bool, Any]:
    """A default written as one value (`synth`, `true`, 1), and what it is."""
    found = re.fullmatch(r"`([^`]+)`|(\d+)", cell)
    if not found:
        return False, None
    text = found.group(1) or found.group(2)
    try:
        return True, tomllib.loads(f"v = {text}")["v"]
    except tomllib.TOMLDecodeError:
        return True, text


@pytest.mark.req("REQ-BRF-02")
def test_the_schema_and_the_spec_table_agree() -> None:
    found = schema.brief_schema()
    properties = found["properties"]
    rows = table_rows()
    named = [f for fields, _, _ in rows for f in fields]
    assert named == list(properties)  # the same fields, in the same order
    for fields, says, default in rows:
        defaults = default.split("; ") if len(fields) > 1 else [default]
        for name, cell in zip(fields, defaults, strict=True):
            field = properties[name]
            assert field["description"] == says, name
            assert field["x-default"] == cell, name
            is_value, value = literal(cell)
            if is_value:
                assert field["default"] == value, name
            else:
                assert "default" not in field or name == "about", name
    assert found["required"] == ["level"]  # and styles or a source:
    assert [alt["required"] for alt in found["anyOf"]] == [["styles"], ["source"]]


@pytest.mark.req("REQ-BRF-02")
@pytest.mark.req("REQ-MST-12")
def test_a_briefs_release_takes_what_every_release_takes() -> None:
    fields = schema.brief_schema()["properties"]["release"]["properties"]
    assert set(fields) == set(release.FIELDS)
    for name, (low, high) in release.NUMBERS.items():
        assert (fields[name]["minimum"], fields[name]["maximum"]) == (low, high)
    texts = set(release.FIELDS) - set(release.NUMBERS)
    assert {fields[name]["type"] for name in texts} == {"string"}


@pytest.mark.req("REQ-BRF-02")
def test_the_schema_is_valid_json_schema_and_uses_only_what_mph_checks() -> None:
    found = schema.brief_schema()
    jsonschema.Draft202012Validator.check_schema(found)
    assert set(schema._keywords(found)) <= schema.KEYWORDS


GOOD: list[dict[str, Any]] = [
    {"level": 1, "styles": {"detroit-techno": 0.6, "jersey-garage": 0.4}},
    {"level": 3, "source": {"hash": HASH, "keep": ["vocals"]}},
    {
        "level": 2,
        "styles": {"house": 1},
        "seed": 7,
        "name": "Late train",
        "about": "deep and rolling",
        "code": "LT",
        "bpm": [124, 130],
        "key": "F# minor",
        "form": ["intro 16", "groove 32"],
        "length": "6:30",
        "sounds": "library",
        "engines": ["supercollider", "renoise"],
        "master": "streaming",
        "release": {"artist": "Someone", "year": 2027, "key": "F# minor", "mix": ""},
        "played": False,
        "block": [17, 48],
        "parts": {"bass": "pattern/bass/rolling", "drop": {"lead": "sound/lead/acid"}},
        "tags": {"bass": ["rolling", "dark"], "drop": {"lead": ["squelchy"]}, "mix": ["gentle"]},
        "knobs": {"bass": {"cutoff": 400}, "drop": {"lead": {"drive": 0.5}}},
    },
    {"level": 1, "styles": {"house": 1}, "bpm": 128, "form": "form/house/dj-tool", "length": 256},
    {
        "level": 1,
        "styles": {"house": 1},
        "sounds": "free",
        "parts": {
            "bass": ["pattern/bass/rolling", "sound/bass/acid"],
            "drop": {"bass": ["sound/bass/sub"]},
        },
        "knobs": {
            "bass": {"cutoff": [300, 900.5, 400], "drive": [[1, 0], [16.5, 0.8]]},
            "drop": {"bass": {"cutoff": [[1, 300], [1, 2000]]}, "echo": {"feedback": [0.3, 0.9]}},
            "master": {"highpass": [[1, 20], [8, 400]]},
        },
    },
    {
        "level": 1,
        "styles": {"house": 1},
        "form": ["intro 8: kick chh", "groove A 32:kick strings_a"],
    },
]
BAD: list[tuple[dict[str, Any], str]] = [
    ({"styles": {"house": 1}}, "the brief: needs level"),
    ({"level": 1}, "the brief: needs styles or a source"),
    ({"level": 4, "styles": {"house": 1}}, "level: must be one of 1, 2, 3"),
    ({"level": True, "styles": {"house": 1}}, "level: must be a whole number"),
    ({"level": 1, "styles": {}}, "styles: can't be empty"),
    ({"level": 1, "styles": {"House Music": 1}}, "styles.House Music: its name must be"),
    ({"level": 1, "styles": {"house": 0}}, "styles.house: must be above 0"),
    ({"level": 1, "source": {"hash": "abc"}}, "source.hash: 'abc' isn't the song's"),
    ({"level": 1, "source": {"hash": HASH, "keep": ["drums"]}}, "source.keep[1]: must be one"),
    ({"level": 1, "styles": {"house": 1}, "bpm": 300}, "bpm: must be a tempo such as 128"),
    ({"level": 1, "styles": {"house": 1}, "bpm": [120]}, "bpm: must be a tempo"),
    ({"level": 1, "styles": {"house": 1}, "key": "H minor"}, "key: 'H minor' isn't a key"),
    ({"level": 1, "styles": {"house": 1}, "form": ["intro"]}, "form: must be a form part's id"),
    ({"level": 1, "styles": {"house": 1}, "form": ["intro 8:"]}, "form: must be a form part's id"),
    ({"level": 1, "styles": {"house": 1}, "form": ["a 8: hi-hat"]}, "form: must be a form part's"),
    ({"level": 1, "styles": {"house": 1}, "length": "6m"}, "length: must be bars"),
    ({"level": 1, "styles": {"house": 1}, "sounds": "samples"}, "sounds: must be one of"),
    ({"level": 1, "styles": {"house": 1}, "engines": []}, "engines: has 0 entries"),
    ({"level": 1, "styles": {"house": 1}, "engines": ["renoise", "renoise"]}, "engines: lists"),
    ({"level": 1, "styles": {"house": 1}, "block": [1, 2, 3]}, "block: has 3 entries"),
    ({"level": 1, "styles": {"house": 1}, "parts": {"bass": 3}}, "parts.bass: must be"),
    ({"level": 1, "styles": {"house": 1}, "parts": {"bass": []}}, "parts.bass: must be"),
    ({"level": 1, "styles": {"house": 1}, "parts": {"a": {"bass": [3]}}}, "parts.a: must be"),
    ({"level": 1, "styles": {"house": 1}, "tags": {"bass": "dark"}}, "tags.bass: must be words"),
    ({"level": 1, "styles": {"house": 1}, "tags": {"bass": []}}, "tags.bass: must be words"),
    ({"level": 1, "styles": {"house": 1}, "knobs": {"bass": 3}}, "knobs.bass: must be a table"),
    ({"level": 1, "styles": {"house": 1}, "knobs": {"bass": {"q": []}}}, "knobs.bass.q: must be"),
    (
        {"level": 1, "styles": {"house": 1}, "knobs": {"bass": {"q": [[1, 2, 3]]}}},
        "knobs.bass.q: must be",
    ),
    ({"level": 1, "styles": {"house": 1}, "colour": "red"}, "colour: isn't a field"),
    ({"level": 1, "styles": {"house": 1}, "code": "lt"}, "code: 'lt' isn't capital letters"),
]


@pytest.mark.req("REQ-BRF-02")
@pytest.mark.parametrize("brief", GOOD)
def test_a_good_brief_passes_both_validators(brief: dict[str, Any]) -> None:
    assert schema.problems(brief) == []
    jsonschema.validate(brief, schema.brief_schema())


@pytest.mark.req("REQ-BRF-02")
@pytest.mark.parametrize(("brief", "said"), BAD)
def test_a_bad_brief_fails_both_and_says_why_in_plain_words(
    brief: dict[str, Any], said: str
) -> None:
    found = schema.problems(brief)
    assert any(p.startswith(said) for p in found), found
    with pytest.raises(jsonschema.ValidationError):
        jsonschema.validate(brief, schema.brief_schema())


@pytest.mark.req("REQ-BRF-02")
def test_a_keyword_the_validator_doesnt_check_is_refused() -> None:
    odd = {"type": "object", "properties": {"x": {"type": "string", "format": "email"}}}
    assert "format" in set(schema._keywords(odd)) - schema.KEYWORDS
