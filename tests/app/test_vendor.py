"""Third-party files Booth serves are pinned (spec/components/companion-app.md,
REQ-APP-21): each is listed in the manifest beside it with its version,
licence and SHA-256, and nothing is loaded from elsewhere."""

from __future__ import annotations

import hashlib
import re
import tomllib
from pathlib import Path

import pytest

import mph.app

pytestmark = pytest.mark.req("REQ-APP-21")

STATIC = Path(mph.app.__file__).parent / "static"
VENDOR = STATIC / "vendor"
MANIFEST = tomllib.loads((VENDOR / "MANIFEST.toml").read_text("utf-8"))["file"]


def test_every_vendored_file_matches_its_manifest_entry() -> None:
    for entry in MANIFEST:
        path = VENDOR / entry["path"]
        assert hashlib.sha256(path.read_bytes()).hexdigest() == entry["sha256"], entry["path"]
        assert entry["version"] and entry["licence"] and (VENDOR / entry["licence_file"]).is_file()
        assert entry["source"].startswith("https://registry.npmjs.org/")


def test_every_vendored_file_is_in_the_manifest() -> None:
    listed = {entry["path"] for entry in MANIFEST} | {"MANIFEST.toml"}
    found = {p.relative_to(VENDOR).as_posix() for p in VENDOR.rglob("*") if p.is_file()}
    assert found == listed


def test_the_pages_load_scripts_only_from_booth() -> None:
    for script in STATIC.glob("*.js"):
        text = script.read_text("utf-8")
        for target in re.findall(r"""^import .*?["']([^"']+)["']""", text, re.MULTILINE):
            assert target.startswith(("/static/", "./")), f"{script.name} imports {target}"
        assert "eval(" not in text and "new Function" not in text, script.name
