"""Structural rules from the spec, enforced as tests."""

from __future__ import annotations

import ast
import sys
import time
from pathlib import Path

import pytest

SRC = Path(__file__).resolve().parents[1] / "src" / "mph"


def imported_names(path: Path) -> set[str]:
    """Every module ``path`` imports, by its full name: ``from urllib import
    request`` imports both ``urllib`` and ``urllib.request``."""
    tree = ast.parse(path.read_text("utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module)
            names.update(f"{node.module}.{alias.name}" for alias in node.names)
    return names


def imported_modules(path: Path) -> set[str]:
    tree = ast.parse(path.read_text("utf-8"))
    names: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            names.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            names.add(node.module.split(".")[0])
    return names


@pytest.mark.req("REQ-ENG-03")
def test_only_proc_spawns_processes() -> None:
    offenders = [
        p.name
        for p in SRC.rglob("*.py")
        if p.name != "proc.py"
        and imported_modules(p) & {"subprocess", "os.system", "pty", "webbrowser"}
    ]
    assert offenders == []


@pytest.mark.req("REQ-ENG-03")
def test_the_tests_run_in_a_time_zone_of_their_own() -> None:
    """So a time shown in the machine's zone by mistake shows on every machine."""
    assert time.localtime().tm_gmtoff == (5 * 60 + 45) * 60


# Third-party runtime imports, each justified by an ADR (REQ-ENG-05), and the
# only modules allowed to use them, so heavy dependencies stay contained.
AUDIO_IO = {"catalogue/analysis.py", "bench/audio.py", "bench/own.py", "deliver.py"}
MATCHING = {"match/candidates.py", "match/describe.py", "match/fit.py", "match/views.py"}
JUSTIFIED = {
    "librosa": {"compiled.py"},  # ADR-0008, ADR-0014: the rest of mph takes it from there
    "numba": {"compiled.py"},  # ADR-0008: librosa's compiler, for its lock (REQ-CAT-04)
    "numpy": AUDIO_IO
    | {"bench/render.py", "bench/levels.py", "catalogue/grid.py", "catalogue/keys.py"}  # ADR-0008
    | {"bench/limiter.py", "bench/mastering.py"}  # ADR-0008: mph's own mastering (REQ-MST-08, 10)
    | {"bench/shape.py"}  # ADR-0008: what a master is short of (REQ-MST-11)
    | MATCHING
    | {"match/search.py", "match/commands.py"},  # ADR-0014 (commands: only for its types)
    "pyloudnorm": {"catalogue/analysis.py", "bench/audio.py", "bench/levels.py"},  # ADR-0008
    "scipy": {"match/search.py"}  # ADR-0014: differential evolution
    | {"bench/mastering.py", "bench/shape.py"},  # ADR-0008: their filters
    "soundfile": AUDIO_IO,  # ADR-0008
    "soxr": {"bench/audio.py", "deliver.py"}  # ADR-0003: libsoxr does the one SRC
    | {"bench/limiter.py", "bench/mastering.py"},  # and 4x oversampling (REQ-MST-08, 10)
    "starlette": {"app/server.py"},  # ADR-0015: Booth's server, its only module (REQ-APP-02)
    "uvicorn": {"app/server.py"},  # ADR-0015
    "jinja2": {"app/pages.py"},  # ADR-0015: Booth's pages, its only module (REQ-APP-02)
}


@pytest.mark.req("REQ-ENG-05")
def test_third_party_imports_are_justified_and_contained() -> None:
    allowed = set(sys.stdlib_module_names) | {"mph", "__future__"}
    for path in SRC.rglob("*.py"):
        rel = path.relative_to(SRC).as_posix()
        for module in imported_modules(path) - allowed:
            assert rel in JUSTIFIED.get(module, set()), f"{rel} imports {module}"


# What reaches the network. Parsing a URL (urllib.parse) or naming an HTTP
# status (http.HTTPStatus) doesn't.
NETWORK = ("urllib.request", "http.client", "http.server", "socket", "ssl")
NETWORK_CLIENTS = ("requests", "httpx", "httpx2", "urllib3", "aiohttp")


def talks_to_the_network(path: Path) -> bool:
    return any(
        name == net or name.startswith(f"{net}.")
        for name in imported_names(path)
        for net in NETWORK + NETWORK_CLIENTS
    )


@pytest.mark.req("REQ-ENG-03")
def test_only_net_talks_to_the_network() -> None:
    allowed = {
        "net.py",
        "catalogue/browse.py",  # serves localhost only (REQ-BRW-01)
        "app/server.py",  # Booth: serves 127.0.0.1 only (REQ-APP-16)
    }
    offenders = [
        p.relative_to(SRC).as_posix()
        for p in SRC.rglob("*.py")
        if p.relative_to(SRC).as_posix() not in allowed and talks_to_the_network(p)
    ]
    assert offenders == []


@pytest.mark.req("REQ-ENG-09")
def test_a_passing_tests_temporary_folder_is_deleted(pytestconfig: pytest.Config) -> None:
    # The setting pytest actually loaded, wherever it was configured.
    assert pytestconfig.getini("tmp_path_retention_policy") == "failed"
