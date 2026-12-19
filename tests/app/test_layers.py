"""Booth's layers (spec/components/companion-app.md, REQ-APP-02, REQ-APP-03):
the domain never imports the app, only the server imports Starlette and
uvicorn and only the pages module Jinja2, templates compute nothing, and
the app imports no HTTP client and not mph's network module."""

from __future__ import annotations

import ast
import re
import subprocess
import sys
from pathlib import Path

import pytest

import mph

SRC = Path(mph.__file__).parent
APP = SRC / "app"


def imports(path: Path) -> set[str]:
    found: set[str] = set()
    for node in ast.walk(ast.parse(path.read_text("utf-8"))):
        if isinstance(node, ast.Import):
            found.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module)
            found.update(f"{node.module}.{alias.name}" for alias in node.names)
    return found


@pytest.mark.req("REQ-APP-02")
def test_the_domain_never_imports_the_app() -> None:
    offenders = [
        p.relative_to(SRC).as_posix()
        for p in SRC.rglob("*.py")
        if not p.is_relative_to(APP)
        and p.name != "cli.py"
        and any(name == "mph.app" or name.startswith("mph.app.") for name in imports(p))
    ]
    assert offenders == []


@pytest.mark.req("REQ-APP-02")
def test_view_models_know_nothing_of_http_or_html() -> None:
    for name in ("views.py", "demo.py", "components.py", "audio.py", "guard.py", "commands.py"):
        found = imports(APP / name)
        assert not {n for n in found if n.split(".")[0] in {"starlette", "uvicorn", "jinja2"}}, name


STRING = re.compile(r"'[^']*'|\"[^\"]*\"")
SUM = re.compile(r"[\w)\]]\s*[-+*/%]\s*[\w(]")


@pytest.mark.req("REQ-APP-02")
def test_templates_lay_out_and_compute_nothing() -> None:
    """No sums in a template: counts, levels and stars come from Python."""
    for template in (APP / "templates").glob("*.html"):
        text = re.sub(r"\{#.*?#\}", "", template.read_text("utf-8"), flags=re.S)
        for code in re.findall(r"\{\{(.*?)\}\}|\{%(.*?)%\}", text, re.S):
            bare = STRING.sub("''", "".join(code))
            assert not SUM.search(bare), f"{template.name} computes: {''.join(code).strip()}"


@pytest.mark.req("REQ-APP-02")
def test_scripts_compute_no_domain_fact() -> None:
    """The browser picks a level the view model gave; it works none out."""
    for script in (APP / "static").glob("*.js"):
        text = script.read_text("utf-8")
        found = re.search(r"Math\.(?:pow|log10|log2|log)\b|\*\*|lufs|integrated", text, re.I)
        assert found is None, f"{script.name} computes {found.group(0) if found else ''}"


@pytest.mark.req("REQ-APP-03")
def test_the_app_imports_no_http_client_or_the_network_module() -> None:
    """Run in a fresh interpreter, so other tests' imports don't count.
    Starlette loads the standard library's ``http.client`` for its status
    phrases; nothing loads a client library, ``urllib.request`` or mph's own
    network module."""
    code = (
        "import sys, mph.app.server, mph.app.commands, mph.app.demo\n"
        "bad = sorted(m for m in sys.modules if m.split('.')[0] in "
        "{'httpx', 'httpx2', 'requests', 'urllib3', 'aiohttp'} "
        "or m in {'mph.net', 'urllib.request'})\n"
        "print(','.join(bad))\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True
    )
    assert result.stdout.strip() == ""
