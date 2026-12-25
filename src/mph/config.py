"""Layered configuration. Spec: spec/components/config.md.

Precedence (lowest to highest): packaged defaults, the user config file, then
an explicit ``--config`` path. Config is validated once at load time and is
immutable afterwards, so every component sees the same answer.
"""

from __future__ import annotations

import os
import re
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from importlib import resources
from pathlib import Path
from typing import Any

from mph import release

USER_CONFIG = Path("~/.config/mph/config.toml")
ENV_CONFIG = "MPH_CONFIG"
SOURCE_KINDS = frozenset({"local", "remote"})
DELIVERY_FORMATS = frozenset({"aiff", "wav"})
STANDARD_RATES = frozenset({44100, 48000, 88200, 96000, 176400, 192000})


class ConfigError(ValueError):
    """Raised with every problem found, not just the first."""

    def __init__(self, problems: list[str]) -> None:
        self.problems = problems
        super().__init__("invalid configuration:\n  - " + "\n  - ".join(problems))


@dataclass(frozen=True, slots=True)
class Source:
    id: str
    kind: str
    location: str
    license: str

    @property
    def local_path(self) -> Path | None:
        return Path(self.location).expanduser() if self.kind == "local" else None


@dataclass(frozen=True, slots=True)
class AudioPolicy:
    production_sample_rate: int
    delivery_sample_rate: int
    delivery_bit_depth: int
    delivery_format: str


@dataclass(frozen=True, slots=True)
class MasterTargets:
    """The club master's targets, a track's main master, then the streaming
    master's, made only for a track that goes to streaming services (REQ-MST-06)."""

    target_lufs_integrated: float
    max_true_peak_dbtp: float
    streaming_lufs_integrated: float = -14.0
    streaming_true_peak_dbtp: float = -1.0


@dataclass(frozen=True, slots=True)
class Retention:
    """What mph keeps of what it can make again (spec/components/retention.md)."""

    keep_renders: int
    keep_work: bool
    prune_after_render: bool
    keep_chance: int = 3  # renders that played by chance keeping their delivered file (REQ-RET-08)


@dataclass(frozen=True, slots=True)
class Projects:
    """Which projects mph works with (spec/components/projects.md, REQ-CFG-08):
    Dean's examples (all, none, or the ids listed) and folders of the user's own."""

    examples: bool | tuple[str, ...] = True
    folders: tuple[Path, ...] = ()


@dataclass(frozen=True, slots=True)
class Parts:
    """Folders of the user's own parts (spec/components/briefs.md, REQ-CFG-10)."""

    folders: tuple[Path, ...] = ()


@dataclass(frozen=True, slots=True)
class App:
    """Booth, the companion app (spec/components/companion-app.md, REQ-CFG-09)."""

    port: int = 8765  # on 127.0.0.1 (REQ-APP-01, REQ-APP-16)
    decode_cache_mb: int = 512  # AIFF decodes kept in memory (REQ-APP-19)


@dataclass(frozen=True, slots=True)
class Artwork:
    """Where covers are drawn (spec/components/release.md, REQ-CFG-12)."""

    setart: str = "dnk8n/setart"  # a repository on GitHub: owner/name
    ref: str = ""  # a branch, tag or commit of it; its newest when empty


@dataclass(frozen=True, slots=True)
class Config:
    data_dir: Path
    audio: AudioPolicy
    master: MasterTargets
    keychain_service: str
    llm_providers: tuple[str, ...]
    ollama_model: str
    sources: tuple[Source, ...]
    retention: Retention
    loaded_from: tuple[Path, ...]
    projects: Projects = Projects()
    app: App = App()
    parts: Parts = Parts()
    release: Mapping[str, Any] = field(default_factory=dict)  # what the user's finished tracks
    # say about themselves (REQ-CFG-11)
    artwork: Artwork = Artwork()


def deep_merge(base: dict[str, Any], override: dict[str, Any]) -> dict[str, Any]:
    """Merge tables recursively; arrays (like ``sources``) are replaced whole."""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, dict) and isinstance(merged.get(key), dict):
            merged[key] = deep_merge(merged[key], value)
        else:
            merged[key] = value
    return merged


def defaults() -> dict[str, Any]:
    """The settings of somebody who changed none."""
    text = resources.files("mph").joinpath("default_config.toml").read_text("utf-8")
    return tomllib.loads(text)


def candidate_files(explicit: Path | None) -> list[Path]:
    if explicit is not None:
        return [explicit]
    env = os.environ.get(ENV_CONFIG)
    return [Path(env)] if env else [USER_CONFIG.expanduser()]


def load(explicit: Path | None = None) -> Config:
    raw = defaults()
    loaded: list[Path] = []
    for path in candidate_files(explicit):
        if path.is_file():
            raw = deep_merge(raw, tomllib.loads(path.read_text("utf-8")))
            loaded.append(path)
        elif explicit is not None:
            raise ConfigError([f"config file not found: {path}"])
    return parse(raw, tuple(loaded))


def parse(raw: dict[str, Any], loaded_from: tuple[Path, ...] = ()) -> Config:
    problems: list[str] = []
    sources = tuple(_parse_sources(raw.get("sources", []), problems))
    audio = _table(AudioPolicy, raw, "audio", problems)
    master = _table(MasterTargets, raw, "master", problems)
    retention = _table(Retention, raw, "retention", problems)
    projects = _parse_projects(raw.get("projects", {}), problems)
    app = _table(App, raw, "app", problems)
    parts = _parse_parts(raw.get("parts", {}), problems)
    said = _parse_release(raw.get("release", {}), problems)
    artwork = _table(Artwork, raw, "artwork", problems)
    if (
        audio is None
        or master is None
        or retention is None
        or projects is None
        or app is None
        or parts is None
        or artwork is None
    ):
        raise ConfigError(problems)
    config = Config(
        data_dir=Path(raw["paths"]["data_dir"]).expanduser(),
        audio=audio,
        master=master,
        keychain_service=raw["secrets"]["keychain_service"],
        llm_providers=tuple(raw["llm"]["providers"]),
        ollama_model=raw["llm"]["ollama_model"],
        sources=sources,
        retention=retention,
        loaded_from=loaded_from,
        projects=projects,
        app=app,
        parts=parts,
        release=said,
        artwork=artwork,
    )
    problems.extend(_validate(config))
    if problems:
        raise ConfigError(problems)
    return config


def _table[T](cls: type[T], raw: dict[str, Any], name: str, problems: list[str]) -> T | None:
    """Build a dataclass from a TOML table, reporting unknown or missing keys."""
    try:
        return cls(**raw.get(name, {}))
    except TypeError as exc:
        problems.append(f"[{name}]: {exc}")
        return None


def _parse_projects(raw: Any, problems: list[str]) -> Projects | None:
    """``[projects]``: examples is true, false or a list of example ids; folders
    is a list of paths (REQ-CFG-08)."""
    if not isinstance(raw, dict):
        problems.append("[projects] must be a table")
        return None
    unknown = sorted(set(raw) - {"examples", "folders"})
    if unknown:
        problems.append(f"[projects]: unknown keys {unknown} (it takes examples and folders)")
    examples = raw.get("examples", True)
    folders = raw.get("folders", [])
    found: list[str] = []
    if not isinstance(examples, bool) and not _strings(examples):
        found.append("projects.examples must be true, false or a list of project ids")
    if not _strings(folders):
        found.append("projects.folders must be a list of paths")
    problems.extend(found)
    if found or unknown:
        return None
    chosen = examples if isinstance(examples, bool) else tuple(examples)
    return Projects(chosen, tuple(Path(f).expanduser() for f in folders))


def _parse_parts(raw: Any, problems: list[str]) -> Parts | None:
    """``[parts]``: folders is a list of paths (REQ-CFG-10)."""
    if not isinstance(raw, dict):
        problems.append("[parts] must be a table")
        return None
    unknown = sorted(set(raw) - {"folders"})
    if unknown:
        problems.append(f"[parts]: unknown keys {unknown} (it takes folders)")
    folders = raw.get("folders", [])
    if not _strings(folders):
        problems.append("parts.folders must be a list of paths")
        return None
    return None if unknown else Parts(tuple(Path(f).expanduser() for f in folders))


def _parse_release(raw: Any, problems: list[str]) -> Mapping[str, Any]:
    """``[release]``: what the user's finished tracks say about themselves (REQ-CFG-11).
    Its artwork isn't in any project's folder, so its path is a whole one."""
    if found := release.problems(raw):
        problems += found
        return {}
    artwork = raw.get(release.ARTWORK)
    if artwork and not Path(artwork).expanduser().is_absolute():
        problems.append(f"[release]: artwork is a whole path, or one from ~, not {artwork!r}")
    return dict(raw)


def _strings(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) and item for item in value)


def _parse_sources(items: list[dict[str, Any]], problems: list[str]) -> list[Source]:
    sources: list[Source] = []
    for index, item in enumerate(items):
        missing = {"id", "kind"} - item.keys()
        if missing:
            problems.append(f"sources[{index}] missing {sorted(missing)}")
            continue
        location = item.get("path") or item.get("url") or ""
        sources.append(Source(item["id"], item["kind"], location, item.get("license", "unknown")))
    return sources


def _validate(config: Config) -> list[str]:
    problems = (
        _validate_audio(config.audio)
        + _validate_retention(config.retention)
        + _validate_app(config.app)
        + _validate_artwork(config.artwork)
    )
    seen: set[str] = set()
    for source in config.sources:
        if source.id in seen:
            problems.append(f"duplicate source id: {source.id}")
        seen.add(source.id)
        if source.kind not in SOURCE_KINDS:
            problems.append(f"source {source.id}: kind must be one of {sorted(SOURCE_KINDS)}")
        if not source.location:
            problems.append(f"source {source.id}: needs a path (local) or url (remote)")
        problems.extend(_validate_isolation(config.data_dir, source))
        problems.extend(_inside(source, "projects.folders", config.projects.folders))
        problems.extend(_inside(source, "parts.folders", config.parts.folders))
    return problems


def _inside(source: Source, key: str, folders: tuple[Path, ...]) -> list[str]:
    """`mph projects copy` writes into a project folder and `mph parts backfill`
    into a parts folder, so none may be inside a read-only source (REQ-CFG-08,
    REQ-CFG-10, REQ-CAT-01)."""
    root = source.local_path
    if root is None:
        return []
    src = root.resolve()
    return [
        f"{key}: {folder} is inside read-only source {source.id} ({src})"
        for folder in folders
        if folder.resolve() == src or folder.resolve().is_relative_to(src)
    ]


def _validate_audio(audio: AudioPolicy) -> list[str]:
    problems: list[str] = []
    for name in ("production_sample_rate", "delivery_sample_rate"):
        if getattr(audio, name) not in STANDARD_RATES:
            problems.append(f"audio.{name} must be one of {sorted(STANDARD_RATES)}")
    if audio.production_sample_rate < audio.delivery_sample_rate:
        problems.append("audio.production_sample_rate must be >= delivery_sample_rate")
    if audio.delivery_bit_depth not in (16, 24):
        problems.append("audio.delivery_bit_depth must be 16 or 24")
    if audio.delivery_format not in DELIVERY_FORMATS:
        problems.append(f"audio.delivery_format must be one of {sorted(DELIVERY_FORMATS)}")
    return problems


def _validate_retention(retention: Retention) -> list[str]:
    problems = []
    for name in ("keep_renders", "keep_chance"):
        keep = getattr(retention, name)
        if isinstance(keep, bool) or not isinstance(keep, int) or keep < 0:
            problems.append(f"retention.{name} must be a whole number, 0 or more")
    for name in ("keep_work", "prune_after_render"):
        if not isinstance(getattr(retention, name), bool):
            problems.append(f"retention.{name} must be true or false")
    return problems


APP_RANGES = {"port": (1024, 65535), "decode_cache_mb": (64, 65536)}  # REQ-CFG-09


def _validate_app(app: App) -> list[str]:
    """REQ-CFG-09: a port Booth may listen on, and a decode cache it can use."""
    problems = []
    for name, (low, high) in APP_RANGES.items():
        value = getattr(app, name)
        if isinstance(value, bool) or not isinstance(value, int) or not low <= value <= high:
            problems.append(f"app.{name} must be a whole number from {low} to {high}")
    return problems


ON_GITHUB = re.compile(r"[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?/(?!\.+$)[A-Za-z0-9._-]+")
GIT_REF = re.compile(r"(?:[A-Za-z0-9_](?!.*\.\.)[A-Za-z0-9._/-]*)?")


def _validate_artwork(artwork: Artwork) -> list[str]:
    """REQ-CFG-12: a repository and a ref by their form, so that neither can be an option
    or an address to git."""
    problems = []
    if not isinstance(artwork.setart, str) or not ON_GITHUB.fullmatch(artwork.setart):
        problems.append('artwork.setart must be a GitHub repository, such as "dnk8n/setart"')
    if not isinstance(artwork.ref, str) or not GIT_REF.fullmatch(artwork.ref):
        problems.append("artwork.ref must be a branch, a tag or a commit, or empty")
    return problems


def _validate_isolation(data_dir: Path, source: Source) -> list[str]:
    """Sources are read-only: the writable data_dir may never overlap one (REQ-CAT-01)."""
    root = source.local_path
    if root is None:
        return []
    data, src = data_dir.resolve(), root.resolve()
    if data == src or data.is_relative_to(src) or src.is_relative_to(data):
        return [f"source {source.id}: data_dir {data} overlaps read-only source {src}"]
    return []
