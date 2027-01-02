from __future__ import annotations

import os
import plistlib
import time
from collections.abc import Iterator
from pathlib import Path

import pytest

from mph.bench import projects
from mph.platform_info import Host

# The libraries numpy and scipy do their sums with, as each is told how many
# threads to start (OpenBLAS, OpenMP, Intel's MKL, Apple's Accelerate).
MATHS_THREADS = (
    "OPENBLAS_NUM_THREADS",
    "OMP_NUM_THREADS",
    "MKL_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
)


def pytest_configure(config: pytest.Config) -> None:
    """Side by side (``-n``), each worker's sums keep to one core (REQ-ENG-12):
    OpenBLAS started a thread for every core in every worker, and its threads
    wait for work by spinning, so the tests ran twice as slow side by side as
    they should have (#109). It is set before numpy loads, which reads it once."""
    if os.environ.get("PYTEST_XDIST_WORKER"):
        for name in MATHS_THREADS:
            os.environ.setdefault(name, "1")
    # One time zone on every machine, and not UTC, which Linux in the cloud is on: a time
    # shown in the machine's own zone by mistake shows there too (REQ-ENG-03).
    os.environ["TZ"] = "Asia/Kathmandu"  # 5:45 ahead of UTC, all year
    time.tzset()


@pytest.fixture
def mac_host(tmp_path: Path) -> Host:
    root = tmp_path / "root"
    home = tmp_path / "home"
    root.mkdir()
    home.mkdir()
    return Host("Darwin", "arm64", home, (root,))


def make_bundle(root: Path, relative: str, version: str | None) -> Path:
    bundle = root / relative.lstrip("/")
    (bundle / "Contents").mkdir(parents=True)
    info = {"CFBundleShortVersionString": version} if version else {}
    with (bundle / "Contents" / "Info.plist").open("wb") as fh:
        plistlib.dump(info, fh)
    return bundle


@pytest.fixture(scope="session")
def _settings(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return tmp_path_factory.mktemp("settings")


@pytest.fixture(autouse=True)
def _isolate_user_config(monkeypatch: pytest.MonkeyPatch, tmp_path: Path, _settings: Path) -> None:
    """Never read Dean's real ~/.config/mph during tests, and never open Dean's library:
    each test has settings with a data folder of its own, which an mph that it starts
    reads too (REQ-ENG-03)."""
    file = _settings / f"{tmp_path.name}.toml"
    file.write_text(f'[paths]\ndata_dir = "{tmp_path / "library"}"\n', "utf-8")
    monkeypatch.setenv("MPH_CONFIG", str(file))


@pytest.fixture(autouse=True)
def _isolate_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never look in Dean's real home folder (REQ-ENG-03). On Dean's Mac the Renoise
    bridge is installed there, so a render left to pick its engine would pick
    Renoise and wait for it, and so is the library that settings without a data
    folder open. Tools the tests start still get the real home."""
    home = tmp_path / "home"

    def elsewhere(cls: type[Path]) -> Path:
        return home

    def expanded(path: Path) -> Path:
        return home.joinpath(*path.parts[1:]) if path.parts[:1] == ("~",) else path

    monkeypatch.setattr(Path, "home", classmethod(elsewhere))
    monkeypatch.setattr(Path, "expanduser", expanded)


@pytest.fixture(autouse=True)
def _restore_projects() -> Iterator[None]:
    """A test that chooses projects (as ``mph`` does from the config at start)
    leaves the default, every example on, for the next one."""
    before = projects.chosen()
    yield
    projects.use(before)


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    """``tools`` tests need SuperCollider and ``lua`` tests need Lua 5.1; skip them
    quietly where those aren't installed."""
    from mph.bench.sc import find_tools  # noqa: PLC0415 - only when collecting
    from mph.proc import SubprocessRunner  # noqa: PLC0415
    from tests.renoise import lua  # noqa: PLC0415

    runner = SubprocessRunner()
    missing = {
        "tools": find_tools(runner) is None and "SuperCollider isn't installed",
        "lua": lua.interpreter() is None and "no LuaJIT or Lua 5.1 (luajit, lua5.1)",
    }
    for item in items:
        for marker, reason in missing.items():
            if reason and marker in item.keywords:
                item.add_marker(pytest.mark.skip(reason=str(reason)))
