"""Check a brief: what it asks of mph that the parts can't supply yet
(spec/components/briefs.md: REQ-BRF-03).

``check`` lists each gap and what would fill it: a style no part fits, a role
the brief's forms ask for with no pattern or no sound it allows, or none that
fits its styles, a form or a mix that fits none, a tag no part of its role carries, a pinned
part that doesn't exist, is for something else or is pinned beside another of
its kind, a source the catalogue hasn't got, an engine that isn't installed. A
gap that stops the brief from being assembled at all is ``blocking``; any
other gets a stand-in or leaves a role out when it is assembled (REQ-ASM-05).

It calls no model, makes no network request and writes nothing: it reads the
brief, the parts, and what it is told about the catalogue and the engines.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any

from mph.bench.score import CUE
from mph.brief import choose, figures, forms
from mph.brief.brief import Brief
from mph.parts.registry import FORM, METER, MIX, PATTERN, ROLED, SOUND, Part, Registry

MAKES = {
    2: "at level 2 a local agent loop may make it",
    3: "at level 3 Claude makes it, as a part",
}
BACKFILL = "Dean passing a take that has it, then `mph parts backfill`"
OWN_SYNTH = "mph's own synth stands in"
# What a brief's ``sounds`` asks of a sound, in words.
SOUND_RULES = {
    "synth": "synthesised",
    "free": "synthesised or free",
    "library": "from the catalogue",
}


@dataclass(frozen=True, slots=True)
class Gap:
    what: str  # what the brief asks for that mph can't supply
    fill: str  # what would fill it
    blocking: bool = False  # the brief can't be assembled at all until it is filled

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass(frozen=True, slots=True)
class Checked:
    brief: Brief
    gaps: tuple[Gap, ...]
    forms: tuple[str, ...]  # the form parts it could take
    roles: tuple[str, ...]  # the roles those forms ask for

    @property
    def blocked(self) -> bool:
        return any(g.blocking for g in self.gaps)

    def to_dict(self) -> dict[str, Any]:
        return {
            "project": self.brief.project,
            "level": self.brief.level,
            "styles": dict(self.brief.styles),
            "forms": list(self.forms),
            "roles": list(self.roles),
            "gaps": [g.to_dict() for g in self.gaps],
            "blocked": self.blocked,
        }


def check(
    brief: Brief,
    registry: Registry,
    *,
    has_sound: Callable[[str], bool] | None,
    installed: Callable[[str], bool],
    stars_of: choose.StarsOf = choose.recorded_stars,
) -> Checked:
    """The brief's gaps. ``has_sound`` says whether the catalogue has a sound by
    its hash (None: there is no catalogue yet); ``installed`` whether an engine is;
    ``stars_of`` what a part is rated now."""
    found = _forms(brief, registry, stars_of)
    roles = sorted(_form_roles(brief, found) | _pinned_roles(brief))
    gaps = [
        *_nothing_to_play(registry),
        *_pins(brief, registry),
        *_styles(brief, registry),
        *_form(brief, found),
        *_mix(brief, registry),
        *(gap for role in roles for gap in _role(brief, registry, role)),
        *_tags(brief, registry),
        *_source(brief, has_sound),
        *_engines(brief, installed),
    ]
    return Checked(brief, tuple(gaps), tuple(f.id for f in found), tuple(roles))


def _later(brief: Brief, instead: str = "the nearest part it has stands in") -> str:
    """Who may make what is missing, or at level 1 what happens instead (REQ-ASM-05)."""
    return MAKES.get(brief.level) or f"at level 1 {instead}"


def _nothing_to_play(registry: Registry) -> Iterable[Gap]:
    if not registry.of(PATTERN):
        yield Gap(
            "there isn't a single pattern to play",
            f"parts: {BACKFILL}, or a level-3 brief that makes some",
            blocking=True,
        )


def _form_roles(brief: Brief, parts: list[Part]) -> set[str]:
    """The roles the brief's form asks for: a written-out form's, or its form parts'."""
    if isinstance(brief.form, tuple):
        return set(forms.roles(forms.written(brief.form)))
    return {name.partition(CUE)[0] for part in parts for name in part.roles()}


def _pinned_roles(brief: Brief) -> set[str]:
    return {key.rpartition(".")[2] for key in brief.parts} - {MIX, FORM}


def _pins(brief: Brief, registry: Registry) -> Iterable[Gap]:
    pins = dict(brief.parts)
    if brief.form_part:
        pins[FORM] = (brief.form_part,)
    for key, ids in sorted(pins.items()):
        seen: set[tuple[str, str]] = set()
        for part_id in ids:
            part = registry.get(part_id)
            yield from _pin(key, part_id, part)
            if part is None:
                continue
            if (part.kind, part.role) in seen:
                yield Gap(
                    f"the brief pins more than one {part.kind} for {key}",
                    f"one {part.kind} for {key}",
                    blocking=True,
                )
            seen.add((part.kind, part.role))


def _pin(key: str, part_id: str, part: Part | None) -> Iterable[Gap]:
    """What is wrong with one pinned part."""
    where = f"the part pinned for {key}"
    role = key.rpartition(".")[2]
    if part is None:
        yield Gap(
            f"{where}, {part_id}, doesn't exist",
            "the id of a part that does (`mph brief check` lists the forms and roles "
            "it found), or that part written under parts/",
            blocking=True,
        )
    elif part.kind in ROLED and part.role != role and not figures.for_line(part, role):
        yield Gap(
            f"{where}, {part_id}, is a {part.kind} for {part.role}, not {role}",
            f"a {part.kind} part for {role}",
            blocking=True,
        )
    elif part.kind not in ROLED and role != part.kind:
        yield Gap(
            f"{where}, {part_id}, is a {part.kind}, so it is pinned as {part.kind}",
            f'{part.kind} = "{part_id}" in the brief\'s [parts]',
            blocking=True,
        )


def _styles(brief: Brief, registry: Registry) -> Iterable[Gap]:
    known = registry.styles()
    for style in brief.styles:
        if style not in known:
            yield Gap(
                f"no part fits the style {style}",
                f"parts tagged {style}: {BACKFILL}; {_later(brief)}",
            )


def _forms(brief: Brief, registry: Registry, stars_of: choose.StarsOf) -> list[Part]:
    """The form parts the brief could take: the one it pins, or those a seed would
    draw. A form written out in the brief asks for no parts."""
    if brief.form_part:
        found = registry.get(brief.form_part)
        return [found] if found is not None and found.kind == FORM else []
    if brief.form is not None:
        return []
    return choose.forms(registry, brief, stars_of)


def _form(brief: Brief, forms: list[Part]) -> Iterable[Gap]:
    if brief.form is None and not forms:
        styles = ", ".join(brief.styles) or "its source's"
        yield Gap(
            f"no form fits {styles}",
            f"a form part: a whole track in one of them, passed and backfilled; or the "
            f'form written out in the brief, such as ["intro 16", "groove 32"]; '
            f"{_later(brief)}",
        )


def _mix(brief: Brief, registry: Registry) -> Iterable[Gap]:
    fitting = any(m.fit(s) > 0 for m in registry.of(MIX) for s in brief.styles)
    if brief.styles and MIX not in brief.parts and not fitting:
        yield Gap(
            f"no mix fits {', '.join(brief.styles)}",
            f"a mix part: a whole track in one of them, passed and backfilled; {_later(brief)}",
        )


def _tags(brief: Brief, registry: Registry) -> Iterable[Gap]:
    for key, words in sorted(brief.tags.items()):
        role = key.rpartition(".")[2]
        carried = choose.carried(choose.of_role(registry, role), words)
        for word in (w for w in words if w not in carried):
            yield Gap(
                f"no {role} part carries the tag {word}",
                f"a {role} part tagged {word}, or the tag taken out; "
                f"{_later(brief, 'the part is chosen without it')}",
            )


def _role(brief: Brief, registry: Registry, role: str) -> Iterable[Gap]:
    silent = OWN_SYNTH
    patterns, allowed = choose.patterns(registry, role), choose.sounds(registry, role, brief)
    if not patterns:
        silent = f"{role} is left out"
        yield Gap(
            f"no pattern for {role} in {METER}",
            f"a pattern part for {role}: {BACKFILL}; {_later(brief, silent)}",
        )
    sounds = registry.of(SOUND, role)
    if not allowed:
        rule = SOUND_RULES[brief.sounds]
        had = f" (it has {len(sounds)} the brief's sounds rule out)" if sounds else ""
        yield Gap(
            f"no sound for {role} {rule}{had}",
            f"a sound part for {role}: {BACKFILL}; {_later(brief, silent)}",
        )
    yield from _strange(brief, registry, role, {PATTERN: patterns, SOUND: allowed})


def _strange(
    brief: Brief, registry: Registry, role: str, found: Mapping[str, Sequence[Part]]
) -> Iterable[Gap]:
    """A role whose patterns or sounds are all for other styles than the brief's."""
    ids = [i for key, pins in brief.parts.items() if key.rpartition(".")[2] == role for i in pins]
    pinned = {part.kind for i in ids if (part := registry.get(i)) is not None}
    kinds = [
        kind
        for kind, parts in found.items()
        if parts and kind not in pinned and not any(choose.fit(p, brief.styles) > 0 for p in parts)
    ]
    if brief.styles and kinds:
        yield Gap(
            f"no {role} {' and no '.join(kinds)} fits {', '.join(brief.styles)}",
            f"a {' and a '.join(kinds)} part for {role}: {BACKFILL}; {_later(brief)}",
        )


def _source(brief: Brief, has_sound: Callable[[str], bool] | None) -> Iterable[Gap]:
    if brief.source is None:
        return
    if has_sound is None:
        yield Gap(
            "the brief remixes a song, and there is no catalogue yet",
            "`mph catalogue scan` over the folder that holds the song",
            blocking=True,
        )
    elif not has_sound(brief.source.hash):
        yield Gap(
            f"the catalogue hasn't got the song {brief.source.hash[:12]}",
            "the song added to a source and `mph catalogue scan`, or the hash corrected",
            blocking=True,
        )


def _engines(brief: Brief, installed: Callable[[str], bool]) -> Iterable[Gap]:
    missing = [e for e in brief.engines if not installed(e)]
    every = len(missing) == len(brief.engines)
    for engine in missing:
        yield Gap(
            f"{engine} isn't installed",
            f"`mph install {engine}`, or {engine} taken out of the brief's engines",
            blocking=every,
        )
