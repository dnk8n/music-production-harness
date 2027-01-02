"""`mph mcp ...`: the query channel's commands (spec/components/query-channel.md).

- ``serve`` is what Claude Code runs: MCP on stdin and stdout (REQ-QRY-01).
- ``install`` registers ``serve`` for every Claude Code session on this Mac
  (REQ-QRY-07).
- ``call`` runs one tool and prints what Claude would see (REQ-QRY-08).

``mph catalogue sound`` is here too: the ``sound`` tool's answer, laid out
for people (REQ-CAT-09), so Dean and Claude see the same facts (REQ-QRY-03).
Its words for a sound's format and chunks are ``sound_words``', which Booth's
Sound page says too.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shlex
import sys
import textwrap
from pathlib import Path
from typing import IO, Any

from mph import config
from mph.proc import Runner
from mph.query import Unanswerable, answers, mcp, tools
from mph.query.answers import Library
from mph.query.sound_words import CHUNK_NAMES, chunk_lines, described, value

SERVER_NAME = "mph"
SHOWN_VALUE = 80  # characters of a label or tag shown; --json has them whole
NAME_WIDTH = 9  # room for most label names; longer ones (catalogue_number) widen it
CHECKOUT = Path(__file__).resolve().parents[3]  # src/mph/query/commands.py -> the repo
SERVE_HINT = (
    "mph mcp serve speaks MCP on stdin and stdout, for Claude Code to start. "
    "Register it once with `uv run mph mcp install`. "
    "To see a tool's answer here, try `uv run mph mcp call overview`. Ctrl-D stops."
)


def dispatch(args: argparse.Namespace, library: Library, runner: Runner) -> int:
    if args.action == "serve":
        return cmd_serve(library)
    if args.action == "install":
        return cmd_install(runner, config_file=pinned_config(args.config))
    return cmd_call(library, args.tool, args.arguments)


def pinned_config(explicit: Path | None) -> Path | None:
    """The config file to name in the registration: --config, else $MPH_CONFIG if
    it exists, since Claude Code may start without this shell's environment. The
    default file needs no naming."""
    if explicit is not None:
        return explicit
    from_env = Path(os.environ.get(config.ENV_CONFIG, ""))
    return from_env if from_env.name and from_env.is_file() else None


def cmd_serve(
    library: Library, reader: IO[bytes] | None = None, writer: IO[bytes] | None = None
) -> int:
    reader = reader or sys.stdin.buffer
    writer = writer or sys.stdout.buffer
    if reader.isatty():
        print(SERVE_HINT, file=sys.stderr)
    server = mcp.Server(library)
    # Only protocol messages may reach stdout: anything else printed goes to stderr.
    with contextlib.redirect_stdout(sys.stderr), contextlib.suppress(KeyboardInterrupt):
        try:
            mcp.serve(server, reader, writer)
        except BrokenPipeError:  # the client went away mid-answer
            return 0
    return 0


def server_command(uv: str, checkout: Path, config_file: Path | None = None) -> list[str]:
    """How Claude Code starts the server: this checkout, through uv, by absolute paths."""
    command = [uv, "--directory", str(checkout), "run", "--quiet", "mph"]
    if config_file is not None:
        command += ["--config", str(config_file.expanduser().resolve())]
    return [*command, "mcp", "serve"]


def cmd_install(
    runner: Runner, *, config_file: Path | None = None, checkout: Path = CHECKOUT
) -> int:
    claude, uv = runner.which("claude"), runner.which("uv")
    if claude is None:
        print("Claude Code isn't installed here (no `claude` on PATH)", file=sys.stderr)
        return 1
    if uv is None:
        print("uv isn't on PATH: `brew install uv`", file=sys.stderr)
        return 1
    if not (checkout / "pyproject.toml").is_file():
        print(f"{checkout} isn't an mph checkout: run this from one", file=sys.stderr)
        return 1
    command = server_command(uv, checkout, config_file)
    runner.run([claude, "mcp", "remove", "--scope", "user", SERVER_NAME])  # an older one, if any
    added = runner.run([claude, "mcp", "add", "--scope", "user", SERVER_NAME, "--", *command])
    if not added.ok:
        reason = added.stderr.strip() or added.stdout.strip() or f"exit {added.code}"
        print(f"`claude mcp add` failed: {reason}", file=sys.stderr)
        return 1
    print(f"Claude Code sessions on this Mac now have the read-only `{SERVER_NAME}` tools.")
    print(f"  server: {shlex.join(command)}")
    print("Sessions started from now on pick it up; `claude mcp list` should show it connected.")
    print("Other MCP clients, such as Claude Desktop, can run the same command.")
    print(f"To remove it: claude mcp remove --scope user {SERVER_NAME}")
    return 0


def cmd_call(library: Library, name: str, raw: str) -> int:
    try:
        arguments = json.loads(raw)
    except ValueError as exc:
        print(f"arguments must be a JSON object: {exc}", file=sys.stderr)
        return 2
    if not isinstance(arguments, dict):
        print("arguments must be a JSON object, such as '{\"limit\": 5}'", file=sys.stderr)
        return 2
    try:
        answer = tools.run(tools.by_name(name), library, arguments)
    except Unanswerable as exc:
        print(exc, file=sys.stderr)
        return 1
    print(json.dumps(json.loads(answer), indent=2, ensure_ascii=False))
    return 0


def cmd_sound(library: Library, ref: str, *, as_json: bool = False) -> int:
    """`mph catalogue sound REF`: everything mph knows about one sound (REQ-CAT-09)."""
    try:
        answer = answers.sound(library, ref)
    except Unanswerable as exc:
        print(str(exc).replace("`search_sounds`", "`mph catalogue search`"), file=sys.stderr)
        return 1
    print(json.dumps(answer, indent=2, ensure_ascii=False) if as_json else render_sound(answer))
    return 0


def render_sound(answer: dict[str, Any]) -> str:
    """The ``sound`` answer as text: every label with where it came from and how
    sure it is, then files, what the file says about itself, analysis, download
    and renders."""
    lines = [answer["hash"], f"  {described(answer)}"]
    if answer["probe_error"]:
        lines.append(f"  unreadable: {answer['probe_error']}")
    lines.append("files:")
    lines += [f"  {f['source']}: {f['path']} ({f['source_licence']})" for f in answer["files"]]
    lines.append("labels:" if answer["tags"] else "labels: none")
    named = max([NAME_WIDTH, *(len(str(t["name"])) for t in answer["tags"])])
    width = min(max((len(str(t["value"])) for t in answer["tags"]), default=0), SHOWN_VALUE)
    lines += [
        f"  {t['name']:{named}} {_clip(str(t['value'])):{width}}  {t['origin']:8}  "
        f"{t['confidence']:g}"
        for t in answer["tags"]
    ]
    if answer["origin"] != "derivative" or answer.get("embedded"):
        lines += _inside(answer.get("embedded"))  # mph writes derivatives without tags
    for found in answer["analysis"]:
        head = f"analysis {found['analyser']} v{found['version']}, {found['analysed_at']}: "
        if found["error"]:
            lines.append(f"{head}failed: {found['error']}")
            continue
        facts = ", ".join(f"{k} {value(v)}" for k, v in sorted(found["features"].items()))
        lines += textwrap.wrap(head + facts, width=100, subsequent_indent="    ")
    lines += _provenance(answer)
    return "\n".join(lines)


def _clip(text: str) -> str:
    return text if len(text) <= SHOWN_VALUE else text[: SHOWN_VALUE - 3] + "..."


def _inside(found: dict[str, Any] | None) -> list[str]:
    """What the file says about itself (REQ-CAT-12): its tags, then its chunks."""
    if found is None:
        return ["inside the file: not read yet (the next `mph catalogue scan` reads it)"]
    head = f"inside the file (read {found['read_at']}, reader v{found['version']})"
    if found["error"]:
        return [f"{head}: couldn't be read: {found['error']}"]
    tags = found.get("tags") or {}
    lines = [f"{head}:" if tags or any(k in found for k in CHUNK_NAMES) else f"{head}: nothing"]
    width = max((len(key) for key in tags), default=0)
    lines += [f"  {key:{width}}  {_clip(' '.join(str(v).split()))}" for key, v in tags.items()]
    lines += [f"  {line}" for line in chunk_lines(found)]
    return lines


def _provenance(answer: dict[str, Any]) -> list[str]:
    lines = []
    if found := answer["download"]:
        lines.append(
            f"download: {found['source_id']} {found['remote_id']}, {found['title']!r} by "
            f"{found['creator']}, {found['licence']}, {found['page_url']}"
        )
    if answer["made_from"]:
        lines.append(f"made from: {json.dumps(answer['made_from'])}")
        since = answer["share"] and f"yes, since {answer['share']['agreed_at']}"
        lines.append(f"yours to share: {since or 'no (see `mph catalogue share`)'}")
    if answer["stashes"]:
        lines.append(f"stashes: {', '.join(answer['stashes'])}")
    disk = answer["on_disk"]
    lines.append(f"on disk: {disk['path']}" if disk["present"] else "on disk: no")
    used = answer["used_in_renders"]
    lines.append(f"used in {used['count']} renders" + (", newest:" if used["count"] else ""))
    lines += [
        f"  {r['benchmark']} {r['take']} ({r['voice']}), {r['rendered_at']}" for r in used["newest"]
    ]
    if note := answer.get("note"):
        lines.append(note)
    return lines
