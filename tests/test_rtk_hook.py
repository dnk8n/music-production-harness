"""scripts/rtk_hook.py: an agent's Bash commands go through rtk where it's installed
(spec/process/agent-workflow.md: REQ-PRC-09)."""

from __future__ import annotations

import ast
import importlib.util
import io
import json
import shutil
import sys
from collections.abc import Iterator
from pathlib import Path
from types import ModuleType

import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "rtk_hook.py"
SETTINGS = ROOT / ".claude" / "settings.json"
REWRITE = {
    "hookSpecificOutput": {
        "hookEventName": "PreToolUse",
        "updatedInput": {"command": "rtk git status"},
    }
}


@pytest.fixture(scope="module")
def hook() -> Iterator[ModuleType]:
    spec = importlib.util.spec_from_file_location("rtk_hook", SCRIPT)
    assert spec is not None and spec.loader is not None
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    yield module


def payload(command: str) -> str:
    return json.dumps(
        {
            "session_id": "s",
            "tool_use_id": "t",
            "hook_event_name": "PreToolUse",
            "tool_name": "Bash",
            "cwd": "/repo",
            "tool_input": {"command": command, "description": "d"},
        }
    )


def fake_rtk(folder: Path, body: str) -> Path:
    """An ``rtk`` that keeps what it was given in ``seen.json`` and then runs ``body``."""
    folder.mkdir(exist_ok=True)
    rtk = folder / "rtk"
    seen = folder / "seen.json"
    rtk.write_text(
        f"#!{sys.executable}\n"
        "import json, sys, time\n"
        f"open({str(seen)!r}, 'w').write(json.dumps([sys.argv[1:], sys.stdin.read()]))\n"
        f"{body}\n"
    )
    rtk.chmod(0o755)
    return seen


def run(
    hook: ModuleType, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], text: str
) -> str:
    monkeypatch.setattr(sys, "stdin", io.StringIO(text))
    assert hook.main() == 0
    return capsys.readouterr().out


@pytest.mark.req("REQ-PRC-09")
@pytest.mark.parametrize(
    ("command", "left_alone"),
    [
        ("uv run pytest -q tests/test_retention.py", False),
        ("git status", False),
        ("uv run pre-commit run --all-files", False),
        ("find src -name '*.py'", False),
        ("echo 'git diff'", False),
        ("git commit -m 'what the diff shows'", False),
        ("cat CLAUDE.md", True),
        ("head -50 README.md", True),
        ("grep -rn REQ-PRC src | head", True),
        ("rg -n REQ-PRC", True),
        ("ls -la", True),
        ("diff a.txt b.txt", True),
        ("git diff HEAD~1", True),
        ("git -C /tmp/repo log -3", True),
        ("git --no-pager show HEAD", True),
        ("cd src && git diff", True),
        ("git status; git log --oneline -5", True),
        ("FOO=1 time ls", True),
        ("timeout 60 git diff --stat", True),
        ("uv run --with x cat notes.txt", True),
        ("uv run pytest -q\ngit diff", True),
        ("echo 'unclosed", True),
    ],
)
def test_leaves_alone_what_rtk_saves_nothing_on_or_cuts_too_far(
    hook: ModuleType, command: str, left_alone: bool
) -> None:
    assert hook.leaves_alone(command) is left_alone


@pytest.mark.req("REQ-PRC-09")
def test_hands_the_call_to_rtk_and_gives_its_answer_back(
    hook: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    seen = fake_rtk(tmp_path / "bin", f"print(json.dumps({REWRITE!r}))")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.delenv("MPH_RTK", raising=False)
    call = payload("git status")
    assert json.loads(run(hook, monkeypatch, capsys, call)) == REWRITE
    assert json.loads(seen.read_text()) == [["hook", "claude"], call]


@pytest.mark.req("REQ-PRC-09")
@pytest.mark.parametrize(
    "call",
    [
        pytest.param((payload("git diff"), f"print(json.dumps({REWRITE!r}))"), id="left alone"),
        pytest.param(("not json", f"print(json.dumps({REWRITE!r}))"), id="unreadable call"),
        pytest.param((json.dumps({"tool_input": {}}), "print('{}')"), id="no command"),
        pytest.param((payload("git status"), "print('half'); sys.exit(1)"), id="rtk failing"),
        pytest.param((payload("git status"), "time.sleep(5)"), id="rtk hanging"),
    ],
)
def test_lets_the_command_run_as_written(
    hook: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    call: tuple[str, str],
) -> None:
    """``call`` is what Claude Code sends, and what the fake rtk does with it."""
    text, body = call
    fake_rtk(tmp_path / "bin", body)
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.delenv("MPH_RTK", raising=False)
    monkeypatch.setattr(hook, "TIMEOUT", 0.5)
    assert run(hook, monkeypatch, capsys, text) == ""


@pytest.mark.req("REQ-PRC-09")
def test_does_nothing_without_rtk_or_when_turned_off(
    hook: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    (tmp_path / "empty").mkdir()
    monkeypatch.setenv("PATH", str(tmp_path / "empty"))
    monkeypatch.delenv("MPH_RTK", raising=False)
    assert run(hook, monkeypatch, capsys, payload("git status")) == ""
    seen = fake_rtk(tmp_path / "bin", f"print(json.dumps({REWRITE!r}))")
    monkeypatch.setenv("PATH", str(tmp_path / "bin"))
    monkeypatch.setenv("MPH_RTK", "0")
    assert run(hook, monkeypatch, capsys, payload("git status")) == ""
    assert not seen.exists()


@pytest.mark.req("REQ-PRC-09")
def test_claude_code_runs_it_before_every_bash_call_only_where_rtk_is() -> None:
    settings = json.loads(SETTINGS.read_text())
    assert settings["env"]["RTK_TELEMETRY_DISABLED"] == "1"  # whichever build is installed
    assert settings["env"]["RTK_SUPPRESS_HOOK_WARNING"] == "1"  # no "run rtk init -g"
    hooks = settings["hooks"]["PreToolUse"]
    [entry] = [h for h in hooks if h["matcher"] == "Bash"]
    [command] = [h["command"] for h in entry["hooks"]]
    assert command.startswith("command -v rtk >/dev/null 2>&1 && ")
    assert '"$CLAUDE_PROJECT_DIR/scripts/rtk_hook.py"' in command
    assert command.endswith("; true")  # never stops a command


@pytest.mark.req("REQ-PRC-09")
def test_runs_under_macos_own_python() -> None:
    ast.parse(SCRIPT.read_text(), feature_version=(3, 9))


@pytest.mark.req("REQ-PRC-09")
@pytest.mark.skipif(shutil.which("rtk") is None, reason="rtk isn't installed")
def test_real_rtk_rewrites_a_test_run(
    hook: ModuleType,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv("MPH_RTK", raising=False)
    for name in ("HOME", "XDG_CONFIG_HOME", "XDG_DATA_HOME"):  # rtk's history stays in here
        monkeypatch.setenv(name, str(tmp_path))
    answer = json.loads(run(hook, monkeypatch, capsys, payload("uv run pytest -q tests")))
    rewrite = answer["hookSpecificOutput"]
    assert rewrite["hookEventName"] == "PreToolUse"
    assert rewrite["updatedInput"] == {"command": "uv run rtk pytest -q tests", "description": "d"}
