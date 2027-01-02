"""``mph`` command line. Spec: spec/components/cli.md.

Thin layer: parse arguments, build dependencies, call a module, render. No
business logic lives here.
"""

from __future__ import annotations

import argparse
import getpass
import json
import sys
from collections.abc import Sequence
from pathlib import Path

from mph import __version__, components, config, doctor, retention, secrets, speccheck
from mph.app import commands as app_commands
from mph.bench import commands as bench_commands
from mph.bench import covers, handover, project_commands, projects
from mph.brief import commands as brief_commands
from mph.catalogue import commands as catalogue_commands
from mph.catalogue import provenance
from mph.components import Context, Stage
from mph.match import commands as match_commands
from mph.parts import commands as parts_commands
from mph.platform_info import current_host
from mph.proc import SubprocessRunner
from mph.query import commands as query_commands
from mph.query import tools as query_tools
from mph.query.answers import Library
from mph.renoise import commands as renoise_commands

RENDER_TIMEOUT_S = 900.0
JOB_TIMEOUT_S = 4 * 3600.0  # a whole release, asked for in Booth (REQ-APP-26)
RECIPE_TIMEOUT_S = 3600.0  # separating a track's stems on the CPU takes minutes (REQ-CAT-11)

SYMBOL = {
    doctor.Status.OK: "✓",
    doctor.Status.WARN: "!",
    doctor.Status.FAIL: "✗",
    doctor.Status.SKIP: "-",
}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="mph", description="Music Production Harness")
    parser.add_argument("--version", action="version", version=f"mph {__version__}")
    parser.add_argument("--config", type=Path, help="config file (default ~/.config/mph/...)")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("status", help="one-screen summary of config and health")

    prune = sub.add_parser(
        "prune",
        help="free disk space: old renders, work files, unused cache (shows the list first)",
        description="Deletes only what mph can make again. Without --yes nothing is deleted.",
    )
    prune.add_argument("--yes", action="store_true", help="delete what the list shows")
    prune.add_argument(
        "--keep",
        type=int,
        metavar="N",
        help="newest renders kept whole per benchmark variant (default: retention.keep_renders)",
    )
    prune.add_argument("--list", action="store_true", help="name every file or folder")

    doc = sub.add_parser("doctor", help="diagnose installation and configuration")
    doc.add_argument("--stage", action="append", choices=[s.value for s in Stage], default=[])
    doc.add_argument("--json", action="store_true", help="machine-readable output")

    inst = sub.add_parser("install", help="show (or run) the install plan for a component")
    inst.add_argument("component", choices=[c.id for c in components.REGISTRY])
    inst.add_argument("--yes", action="store_true", help="run the automatable steps")

    sec = sub.add_parser("secrets", help="manage third-party credentials in the Keychain")
    sec_sub = sec.add_subparsers(dest="action", required=True)
    sec_sub.add_parser("list", help="show which credentials are set (never their values)")
    names = [c.name for c in secrets.CREDENTIALS]
    sec_sub.add_parser("set", help="guided entry of every field").add_argument(
        "name", choices=names
    )
    sec_sub.add_parser("delete", help="remove all fields").add_argument("name", choices=names)

    cat = sub.add_parser("catalogue", help="sample catalogue")
    cat_sub = cat.add_subparsers(dest="action", required=True)
    scan = cat_sub.add_parser("scan", help="index local sources (read-only, incremental)")
    scan.add_argument("--source", action="append", default=[], help="source id (repeatable)")
    scan.add_argument(
        "--workers",
        type=int,
        default=4,
        choices=range(1, 17),
        metavar="1-16",
        help="parallel hashing/probing (default 4)",
    )
    cat_sub.add_parser("stats", help="summarise what's in the catalogue")
    ana = cat_sub.add_parser("analyse", help="measure BPM, key, loudness... (cached)")
    ana.add_argument("--role", action="append", default=[], help="only this role (repeatable)")
    ana.add_argument("--pack", action="append", default=[], help="only this pack (repeatable)")
    ana.add_argument("--limit", type=int, help="at most this many sounds")
    ana.add_argument("--workers", type=int, default=4, choices=range(1, 17), metavar="1-16")
    ana.add_argument("--force", action="store_true", help="re-analyse even if cached")

    _add_search(cat_sub)
    _add_provenance(cat_sub)
    _add_bench(sub)
    _add_match(sub)
    _add_projects(sub)
    _add_briefs(sub)
    _add_app(sub)
    _add_mcp(sub)
    renoise = sub.add_parser("renoise", help="the Renoise bridge tool")
    renoise_sub = renoise.add_subparsers(dest="action", required=True)
    renoise_sub.add_parser("install", help="copy the bridge tool into Renoise's Tools folder")
    renoise_sub.add_parser("status", help="is the bridge tool installed and up to date?")

    spec = sub.add_parser("spec", help="spec tooling")
    spec_sub = spec.add_subparsers(dest="action", required=True)
    chk = spec_sub.add_parser("check", help="deterministic spec gate")
    chk.add_argument("--repo", type=Path, default=Path.cwd())
    chk.add_argument("--strict", action="store_true", help="untested requirements are errors")
    return parser


def _add_search(cat_sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    find = cat_sub.add_parser(
        "search",
        help="find sounds by role, tempo, key, loudness, length or words",
        description="e.g. mph catalogue search --role hat --bpm 128 open",
    )
    find.add_argument("text", nargs="*", help="whole words that must appear in the path or labels")
    find.add_argument(
        "--role", action="append", default=[], help="kick, hat, bass ... (repeatable)"
    )
    find.add_argument("--bpm", type=float, help="target tempo; half and double time also match")
    find.add_argument("--bpm-tolerance", type=float, default=3.0, help="percent (default 3)")
    find.add_argument("--key", help="target key, e.g. Dm, F#, 'Ab minor'; neighbours also match")
    find.add_argument("--form", choices=["oneshot", "loop", "phrase", "track"])
    find.add_argument("--min-lufs", type=float, help="quietest integrated loudness")
    find.add_argument("--max-lufs", type=float, help="loudest integrated loudness")
    find.add_argument("--min-seconds", type=float)
    find.add_argument("--max-seconds", type=float)
    find.add_argument("--licence", help="e.g. commercial-pack, cc0")
    find.add_argument("--limit", type=int, default=20)
    find.add_argument("--json", action="store_true", help="machine-readable output")
    one = cat_sub.add_parser(
        "sound",
        help="everything mph knows about one sound: every label, its files, analysis, licence",
        description="e.g. mph catalogue sound e9313d",
    )
    one.add_argument("ref", help="a hash, a unique hash prefix of 6 or more characters, or a path")
    one.add_argument("--json", action="store_true", help="the answer the MCP `sound` tool gives")


def _add_provenance(cat_sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    der = cat_sub.add_parser(
        "derive",
        help="make a derivative (cached, with its recipe)",
        description="e.g. mph catalogue derive e9313d trim --end 2, "
        "or mph catalogue derive full_tracks/song.flac stems",
    )
    der.add_argument("sound", help="source-relative path or hash prefix")
    der.add_argument("recipe", choices=sorted(provenance.RECIPES))
    der.add_argument("--start", type=float, default=0.0, help="trim: seconds")
    der.add_argument("--end", type=float, help="trim: seconds (required)")
    der.add_argument(
        "--model",
        default=provenance.DEFAULT_MODEL,
        choices=sorted(provenance.DEMUCS_MODELS),
        help=f"stems: the Demucs model (default {provenance.DEFAULT_MODEL})",
    )
    der.add_argument("--stash", metavar="NAME", help="also keep it in this stash")
    keep = cat_sub.add_parser("stash", help="keep a derivative safe from cache purges")
    keep.add_argument("sound")
    keep.add_argument("name")
    cat_sub.add_parser("purge-cache", help="delete cached derivatives (stashes stay)")
    cat_sub.add_parser("refresh", help="rebuild missing derivatives from their recipes")
    cat_sub.add_parser("lineage", help="show how a sound was made").add_argument("sound")
    mine = cat_sub.add_parser(
        "share",
        help="mark a sound you edited in mph as yours to pass on",
        description="Shows how a sound was made, and the terms to agree to. Once it is marked, "
        "a release holds it, and the stem of a voice that plays it. Without a sound, it lists "
        "those that are marked, and what else you put into a release on your word.",
    )
    mine.add_argument("sound", nargs="?", help="source-relative path or hash prefix")
    ends = mine.add_mutually_exclusive_group()
    ends.add_argument("--agree", action="store_true", help="agree to the terms and mark the sound")
    ends.add_argument("--take-back", action="store_true", help="end its mark")
    get = cat_sub.add_parser("fetch", help="download sounds from a free source, with licences")
    get.add_argument("connector", choices=["freesound", "archive", "librivox"])
    get.add_argument("query", nargs="+", help="search words, e.g. djembe solo")
    get.add_argument("--limit", type=int, default=10)
    get.add_argument("--clear-only", action="store_true", help="only CC0, public domain, CC-BY")
    get.add_argument("--previews", action="store_true", help="Freesound MP3 previews, no sign-in")
    get.add_argument("--max-mb", type=int, default=200, help="skip files bigger than this")
    cat_sub.add_parser("auth", help="one-time sign-in for original files").add_argument(
        "connector", choices=["freesound"]
    )
    cat_sub.add_parser("credits", help="who made the downloaded sounds, and their licences")
    web = cat_sub.add_parser("browse", help="search, play, layer and trace sounds in a browser")
    web.add_argument("--port", type=int, default=8765)
    web.add_argument("--no-open", action="store_true", help="just print the address")


def _add_bench(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    bench = sub.add_parser("bench", help="render and check the benchmarks")
    bench_sub = bench.add_subparsers(dest="action", required=True)
    bench_sub.add_parser("list", help="every benchmark and its latest result")
    render = bench_sub.add_parser("render", help="render, measure and deliver benchmarks")
    render.add_argument("ids", nargs="*", metavar="BM-ID", help="e.g. BM-DRUM-02")
    render.add_argument("--all", action="store_true", help="every benchmark with a score")
    render.add_argument(
        "--engine",
        choices=["auto", "renoise", "supercollider"],
        default="auto",
        help="auto (default) uses Renoise when its bridge tool is installed",
    )
    render.add_argument(
        "--variant",
        action="append",
        default=[],
        help="render just this take (repeatable); default: every take",
    )
    render.add_argument(
        "--stems",
        action="store_true",
        help="render each voice alone too, and run the checks that need it; without this a "
        "render is a trial, the master alone, which takes a fraction of the time (REQ-BEN-26)",
    )
    render.add_argument(
        "--force-rerender",
        action="store_true",
        help="render takes that passed with nothing changed too (REQ-BEN-14)",
    )
    render.add_argument(
        "--variants", action="store_true", help=argparse.SUPPRESS
    )  # every take renders by default now; kept so old commands still work
    bench_sub.add_parser("report", help="the latest result for one benchmark").add_argument(
        "id", metavar="BM-ID"
    )
    serve = bench_sub.add_parser(
        "serve", help="listen to renders, rate them and add ideas in a browser"
    )
    serve.add_argument("--port", type=int, default=8765)
    serve.add_argument("--no-open", action="store_true", help="just print the address")
    export = bench_sub.add_parser(
        "export",
        help="save a benchmark's rendered takes to a folder of yours (REQ-FBK-09)",
        description="Saves the newest render of each take as a bundle: a folder named "
        "for its benchmark and take that holds the delivered file, its master and "
        "stems, its Renoise song or SuperCollider code, the sound files it played, its "
        "project, and a README. It renders nothing: run `mph bench render` first.",
    )
    export.add_argument("ids", nargs="+", metavar="BM-ID")
    which = export.add_mutually_exclusive_group()  # a render named by hash is one take already
    which.add_argument(
        "--variant",
        action="append",
        default=[],
        help="just this take (repeatable); default: every take rendered",
    )
    which.add_argument(
        "--render",
        action="append",
        default=[],
        metavar="HASH",
        help="just this render, by its score hash (repeatable): any take still on disk, "
        "an older or retired one too",
    )
    export.add_argument(
        "--to",
        type=Path,
        default=Path("~/Documents"),
        help="the folder to save into, made if it isn't there (default: ~/Documents)",
    )
    export.add_argument(
        "--audio-only",
        action="store_true",
        help="save just each take's delivered file, not its bundle",
    )
    _add_deliver(sub)
    _add_cover(sub)


def _add_deliver(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser(
        "deliver",
        help="hand over a finished track: checked, tagged and saved",
        description="Takes a mastered take's newest render, or makes one when something has "
        "changed since, needs every check to pass, writes what the track says about itself into "
        "its file for a DJ's player, and saves it with what made it. The recordings it plays "
        "are private, and so are their stems: they stay on this computer, and mph says where, "
        "unless you put them in and confirm that you may pass them on.",
    )
    what = found.add_mutually_exclusive_group(required=True)
    what.add_argument("id", nargs="?", metavar="BM-ID", help="a whole track, e.g. BM-LTFS-05")
    what.add_argument(
        "--check",
        type=Path,
        metavar="FILE",
        help="deliver nothing: show an AIFF's tag, and say whether a club player can take it",
    )
    found.add_argument("--variant", default="", help="this take (default: the score's first)")
    found.add_argument(
        "--to",
        type=Path,
        default=Path("~/Documents"),
        help="the folder to save into, made if it isn't there (default: ~/Documents)",
    )
    how = found.add_mutually_exclusive_group()
    how.add_argument(
        "--zip", action="store_true", help="save it all as one compressed file, named for the track"
    )
    how.add_argument(
        "--audio-only", action="store_true", help="save just the finished file, not what made it"
    )
    _add_contents(found)
    found.add_argument(
        "--own",
        type=Path,
        metavar="FILE",
        help="release this WAV, AIFF or FLAC, which you finished from the take, in its place",
    )
    found.add_argument(
        "--project-file", type=Path, metavar="FILE", help="with --own: the song or code it is from"
    )


def _add_contents(found: argparse.ArgumentParser) -> None:
    """What of its list goes into a release (REQ-REL-11 to REQ-REL-13)."""
    found.add_argument(
        "--contents",
        action="store_true",
        help="deliver nothing: list what the release can hold, and what of it goes in",
    )
    found.add_argument(
        "--stems",
        action="store_true",
        help="with each voice alone too, for those that aren't private (this renders every "
        "voice, unless its stems are there already)",
    )
    for option, done in (("--include", "put this in"), ("--exclude", "leave this out")):
        found.add_argument(
            option,
            action="append",
            default=[],
            metavar="NAME",
            help=f"{done}, by its name in --contents (as often as you like)",
        )
    found.add_argument(
        "--agree",
        default="",
        metavar="CODE",
        help="confirm that you may pass on what is private in it: without this, mph shows what "
        "that is, the terms, and the code to say so with",
    )
    found.add_argument(
        "--playlist", action="store_true", help="save a playlist of the audio that isn't in it too"
    )


def _add_cover(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser(
        "cover",
        help="draw a track's cover from the track itself, with Setart",
        description="Draws six covers to choose from with Setart, which mph fetches the first "
        "time from https://github.com/dnk8n/setart, or your fork (`[artwork]` in the config).",
    )
    found.add_argument("id", metavar="BM-ID", help="a track, e.g. BM-ACL-05")
    what = found.add_mutually_exclusive_group()
    what.add_argument(
        "--from",
        dest="start",
        type=_number,
        default=0,
        metavar="N",
        help="draw six more, from this one on (default: 0)",
    )
    what.add_argument(
        "--pick", type=_number, metavar="N", help="make cover N the track's artwork, at full size"
    )
    what.add_argument(
        "--offer",
        action="store_true",
        help="send the picked cover's album to Setart as a pull request, from your GitHub login",
    )


def _number(text: str) -> int:
    if not text.isdecimal():
        raise argparse.ArgumentTypeError(f"{text!r} isn't the number of a cover")
    return int(text)


def _add_match(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser(
        "match",
        help="fit a synth's knobs to a reference sound, such as a recorded horn",
        description="A match is a TOML file in a project's matches/ folder "
        "(spec/components/matching.md). Check a match before you run it.",
    )
    found_sub = found.add_subparsers(dest="action", required=True)
    found_sub.add_parser(
        "analyse",
        help="the reference's level, width, place and pitch over time, and its strongest partials",
    ).add_argument("file", type=Path, help="the match file")
    for action, text in (
        ("check", "hide a patch of the synth and search for it: is the search good enough?"),
        ("run", "search for the patch closest to the reference, and keep 3 to listen to"),
    ):
        one = found_sub.add_parser(action, help=text)
        one.add_argument("file", type=Path, help="the match file")
        one.add_argument(
            "--workers",
            type=int,
            default=0,
            metavar="N",
            help="SuperCollider runs at once (default: the computer's cores less one)",
        )


def _add_projects(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    found = sub.add_parser(
        "projects",
        help="Dean's example projects and your own: list, show, copy, fill",
        description="Projects are folders of scores (spec/components/projects.md). "
        "Turn Dean's examples on or off with [projects] in your config.",
    )
    found_sub = found.add_subparsers(dest="action", required=True)
    listed = found_sub.add_parser("list", help="every project, on or off, and its benchmarks")
    listed.add_argument("--json", action="store_true", help="machine-readable output")
    found_sub.add_parser("show", help="what a project is and needs").add_argument(
        "project", help="its id or name"
    )
    copy = found_sub.add_parser("copy", help="copy a project into a folder of your own")
    copy.add_argument("project", help="its id or name")
    copy.add_argument(
        "--to", type=Path, help="folder to copy into (default: the first in [projects].folders)"
    )
    fill = found_sub.add_parser(
        "fill",
        help="free placeholder sounds for what your catalogue lacks (shows the list first)",
        description="Lists the sounds the projects that are on need and the catalogue "
        "can't give. With --yes, downloads CC0, public domain or CC-BY placeholders.",
    )
    fill.add_argument("project", nargs="*", help="project ids or names (default: all that are on)")
    fill.add_argument("--yes", action="store_true", help="download what the list shows")
    fill.add_argument(
        "--from", dest="source", choices=["freesound", "archive"], default="freesound"
    )
    fill.add_argument("--limit", type=int, default=2, help="sounds per missing kind (default 2)")


def _add_briefs(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    brief_commands.add_parser(sub)
    parts_commands.add_parser(sub)


def _add_app(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    app = sub.add_parser(
        "app",
        help="Booth: hear, compare and rate takes in a browser",
        description="Starts Booth on 127.0.0.1 and opens it in the browser, at the view "
        "named, such as /benchmarks/BM-DRUM-02?take=renoise. Ctrl-C stops it.",
    )
    app.add_argument("view", nargs="?", default="/", help="the view to open (default: the first)")
    app.add_argument("--port", type=int, help="where to listen (default: [app] port, 8765)")
    app.add_argument("--no-open", action="store_true", help="just print the address")
    app.add_argument("--demo", action="store_true", help="show a made-up library instead of yours")


def _add_mcp(sub: argparse._SubParsersAction[argparse.ArgumentParser]) -> None:
    mcp = sub.add_parser(
        "mcp",
        help="let Claude query the catalogue, benchmarks and renders (read-only)",
        description="A read-only MCP server for Claude Code. See spec/components/query-channel.md.",
    )
    mcp_sub = mcp.add_subparsers(dest="action", required=True)
    mcp_sub.add_parser("serve", help="the MCP server on stdin/stdout (Claude Code starts it)")
    mcp_sub.add_parser("install", help="register it for every Claude Code session on this Mac")
    call = mcp_sub.add_parser("call", help="run one tool and print what Claude would see")
    call.add_argument("tool", choices=[t.name for t in query_tools.TOOLS])
    call.add_argument(
        "arguments", nargs="?", default="{}", help='a JSON object, e.g. \'{"roles": ["kick"]}\''
    )


def _timeout_s(args: argparse.Namespace) -> float:
    if args.command in ("bench", "cover", "deliver", "match"):
        return RENDER_TIMEOUT_S
    if args.command == "catalogue" and args.action in ("derive", "refresh"):
        return RECIPE_TIMEOUT_S
    return 30.0


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "spec":
        return cmd_spec_check(args.repo, strict=args.strict)
    try:
        cfg = config.load(args.config)
    except config.ConfigError as exc:
        print(exc, file=sys.stderr)
        return 2
    projects.use(projects.settings_of(cfg))  # the projects that are on (REQ-PRJ-03)
    # Renders, synth compiles and stem separation take minutes; the rest should be quick.
    runner = SubprocessRunner(_timeout_s(args))
    host = current_host()
    store: secrets.SecretStore | None = (
        secrets.KeychainStore(runner, cfg.keychain_service) if host.is_macos else None
    )
    return dispatch(args, cfg, Context(runner, host), store)


def dispatch(
    args: argparse.Namespace, cfg: config.Config, ctx: Context, store: secrets.SecretStore | None
) -> int:
    match args.command:
        case "status" | "doctor":
            return _health(args, cfg, ctx, store)
        case "install":
            return cmd_install(components.by_id(args.component), ctx, run=args.yes)
        case "app":
            return app_commands.cmd_app(
                cfg,
                ctx.runner,
                slow=SubprocessRunner(JOB_TIMEOUT_S),
                view=args.view,
                port=args.port,
                open_page=not args.no_open,
                made_up=args.demo,
                ctx=ctx,
                store=store,
            )
        case "catalogue" | "mcp" | "projects" | "brief" | "assemble" | "parts":
            return _library_commands(args, cfg, ctx, store)
        case "bench" | "cover" | "deliver" | "match" | "renoise" | "prune":
            return _audio_commands(args, cfg, ctx)
        case _:
            return cmd_secrets(store, args.action, getattr(args, "name", None))


def _health(
    args: argparse.Namespace, cfg: config.Config, ctx: Context, store: secrets.SecretStore | None
) -> int:
    if args.command == "status":
        return cmd_status(cfg, ctx, store)
    return cmd_doctor(cfg, ctx, store, [Stage(s) for s in args.stage], as_json=args.json)


def _library_commands(
    args: argparse.Namespace, cfg: config.Config, ctx: Context, store: secrets.SecretStore | None
) -> int:
    if args.command in ("brief", "assemble"):
        return brief_commands.dispatch(args, cfg, ctx)
    if args.command == "parts":
        return parts_commands.dispatch(args, cfg)
    if args.command == "mcp":
        return query_commands.dispatch(args, Library(cfg, ctx, store), ctx.runner)
    if args.command == "projects":
        return project_commands.dispatch(args, cfg, ctx.runner, store)
    if args.action == "sound":  # the query channel's answer, shown for people (REQ-QRY-03)
        return query_commands.cmd_sound(Library(cfg, ctx, store), args.ref, as_json=args.json)
    return catalogue_commands.dispatch(args, cfg, ctx.runner, store)


def _audio_commands(args: argparse.Namespace, cfg: config.Config, ctx: Context) -> int:
    if args.command == "prune":
        return cmd_prune(cfg, keep=args.keep, delete=args.yes, show_all=args.list)
    if args.command == "renoise":
        return renoise_commands.dispatch(args, cfg, ctx.host.home)
    if args.command == "match":
        return match_commands.dispatch(args, cfg, ctx.runner)
    if args.command == "deliver":
        return handover.dispatch(args, cfg, ctx.runner, ctx.host.home)
    if args.command == "cover":
        return covers.dispatch(args, cfg, ctx.runner)
    return bench_commands.dispatch(args, cfg, ctx.runner, ctx.host.home)


def cmd_status(cfg: config.Config, ctx: Context, store: secrets.SecretStore | None) -> int:
    report = doctor.run(cfg, ctx, store)
    a = cfg.audio
    files = ", ".join(map(str, cfg.loaded_from)) or "built-in defaults only"
    print(f"mph {__version__}   config: {files}")
    print(f"data dir     {cfg.data_dir}")
    print(
        f"sources      {len(cfg.sources)} configured: "
        + (", ".join(s.id for s in cfg.sources) or "none")
    )
    print(f"projects     {doctor.projects_line(projects.discover(projects.settings_of(cfg)))}")
    print(f"production   {a.production_sample_rate} Hz, 32-bit float")
    print(
        f"delivery     {a.delivery_sample_rate} Hz, {a.delivery_bit_depth}-bit "
        f"{a.delivery_format.upper()}  (single SRC + dither point)"
    )
    m = cfg.master
    print(
        f"master       club {m.target_lufs_integrated} LUFS, <= {m.max_true_peak_dbtp} dBTP; "
        f"streaming {m.streaming_lufs_integrated} LUFS, <= {m.streaming_true_peak_dbtp} dBTP"
    )
    tidy = retention.plan(cfg.data_dir, cfg.retention)
    more = retention.human(tidy.releases_size) if tidy.releases_size else ""
    print(
        f"disk         renders use {retention.human(tidy.renders_size)}"
        + (f", and the private files of releases {more} more" if more else "")
        + f"; {retention.human(tidy.size)} can be freed  -> `mph prune` shows what"
    )
    print(
        f"health       {report.count(doctor.Status.OK)} ok, "
        f"{report.count(doctor.Status.WARN)} warnings, {report.count(doctor.Status.FAIL)} "
        f"failures  -> run `mph doctor` for details"
    )
    return 0 if report.healthy else 1


def _show_prune(cfg: config.Config, chosen: retention.Plan, *, show_all: bool) -> None:
    for kind, count, size in chosen.by_kind():
        print(f"{retention.human(size):>10}  {count:>5} x {kind}")
    if show_all:
        for item in chosen.items:
            print(f"  {retention.human(item.size):>10}  {item.path}  ({item.why})")
    print(f"{retention.human(chosen.size):>10}  in total, from {cfg.data_dir}")
    if chosen.kept_chance:
        print(
            f"{chosen.kept_chance} pruned render(s) played by chance, so each keeps its "
            "delivered file: rendering again would give another performance (REQ-RET-08)."
        )


def _show_kept(cfg: config.Config, chosen: retention.Plan) -> None:
    if chosen.kept_private:
        print(
            f"Your releases keep {retention.human(chosen.kept_private)} of private files that "
            f"they left out, in {cfg.data_dir / retention.RELEASES} (REQ-RET-09)."
        )


def cmd_prune(cfg: config.Config, *, keep: int | None, delete: bool, show_all: bool) -> int:
    """REQ-RET-05: show what can go; delete it only with --yes."""
    if keep is not None and keep < 0:
        print("--keep must be 0 or more", file=sys.stderr)
        return 2
    chosen = retention.plan(cfg.data_dir, cfg.retention, keep=keep)
    if not chosen.items:
        print(f"nothing to prune in {cfg.data_dir}")
        _show_kept(cfg, chosen)
        return 0
    _show_prune(cfg, chosen, show_all=show_all)
    _show_kept(cfg, chosen)
    if not delete:
        print("Nothing deleted. Run `mph prune --yes` to delete this (--list names every item).")
        return 0
    try:
        freed = retention.apply(cfg.data_dir, chosen)
    except retention.PruneError as exc:
        print(exc, file=sys.stderr)
        return 1
    print(
        f"freed {retention.human(freed)}. The listening page renders pruned takes again on demand."
    )
    return 0


def cmd_doctor(
    cfg: config.Config,
    ctx: Context,
    store: secrets.SecretStore | None,
    stages: Sequence[Stage],
    *,
    as_json: bool,
) -> int:
    report = doctor.run(cfg, ctx, store, stages)
    if as_json:
        print(json.dumps([f.to_dict() for f in report.findings], indent=2))
    else:
        for f in report.findings:
            print(f"{SYMBOL[f.status]} {f.check:<26} {f.detail}")
            if f.fix and f.status is not doctor.Status.OK:
                print(f"  {'':<26} fix: {f.fix}")
    return 0 if report.healthy else 1


def _plan_header(component: components.Component, detection: components.Detection) -> str:
    broken = f"{component.name} is installed but {detection.problem}\n" if detection.problem else ""
    return f"{broken}Install plan for {component.name}: {component.purpose}"


def cmd_install(component: components.Component, ctx: Context, *, run: bool) -> int:
    detection = component.detector.detect(ctx)
    if component.ready(detection):
        print(f"{component.name} already installed ({detection.version or 'version unknown'})")
        return 0
    print(_plan_header(component, detection))
    for number, step in enumerate(component.steps, start=1):
        kind = " ".join(step.argv) if step.automatable else "manual"
        print(f"  {number}. {step.description}  [{kind}]")
    if component.docs:
        print(f"  docs: {component.docs}")
    if not run:
        print("Dry run. Re-run with --yes to execute the automatable steps.")
        return 0
    for step in component.steps:
        if not step.automatable:
            print(f"-> manual step, do this yourself: {step.description}")
            continue
        print(f"-> {' '.join(step.argv)}")
        if not ctx.runner.run(step.argv, interactive=True).ok:
            print(f"step failed: {step.description}", file=sys.stderr)
            return 1
    return 0


class TerminalPrompter:
    """Prompts on the terminal; secret fields are not echoed."""

    def say(self, text: str) -> None:
        print(text)

    def ask(self, label: str, *, secret: bool) -> str:
        return getpass.getpass(f"  {label}: ") if secret else input(f"  {label}: ")


def cmd_secrets(
    store: secrets.SecretStore | None,
    action: str,
    name: str | None,
    prompter: secrets.Prompter | None = None,
) -> int:
    if store is None:
        print("secrets need the macOS Keychain", file=sys.stderr)
        return 2
    if action == "list":
        for credential in secrets.CREDENTIALS:
            missing = secrets.missing_fields(store, credential)
            state = (
                "set"
                if not missing
                else "missing"
                if len(missing) == len(credential.fields)
                else "partial"
            )
            print(f"{credential.name:<12} {state:<8} {credential.provider}: {credential.purpose}")
        return 0
    try:
        credential = secrets.credential_for(name or "")
    except secrets.UnknownCredentialError as exc:
        print(exc, file=sys.stderr)
        return 2
    if action == "set":
        ok = secrets.setup(store, credential, prompter or TerminalPrompter())
    else:
        ok = secrets.remove(store, credential)
        print(f"{'removed' if ok else 'nothing to remove for'} {credential.name}")
    return 0 if ok else 1


def cmd_spec_check(repo: Path, *, strict: bool) -> int:
    report = speccheck.check(repo)
    for error in report.errors:
        print(f"✗ {error}")
    for item_id in report.untested:
        print(f"{'✗' if strict else '!'} {item_id} says Verify: test but no test links it")
    print(
        f"{len(report.items)} items, {len(report.adrs)} ADRs, {len(report.errors)} errors, "
        f"{len(report.untested)} untested"
    )
    return 0 if report.ok and not (strict and report.untested) else 1


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
