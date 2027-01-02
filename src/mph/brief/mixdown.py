"""An assembled track's mix and master (spec/components/briefs.md: REQ-ASM-11,
REQ-ASM-15).

A mix part gives the track channel strips, sends and a sidechain, fitted to
the voices it has: a strip goes to every voice of its role, a role it has none for
borrows one from another mix, and a sidechain ducks its targets, or every line
when none of them is here. One that is there to
be heard pumping also ducks the lines in roles that the mix hasn't got, and what
keeps time over the hats.
A track's mix is one made for production (the tag ``PRODUCTION``), unless
the brief pins one or asks for other tags. One that doesn't fit the styles
stands in before one that was only a trial.

A mix's automation, and the knobs of a synth that it turns, count the bars of
its own track. In a track with that form, at its own length or shorter, they
move as they did there; in any other they move with the track's sections
(``follow.py``). A background that plays all the way through grows instead
(``backgrounds.py``).

The brief's knobs go in last (REQ-ASM-13): on the strips, the sends and the
master, in the sections they are for. Only a bassline waits after them, in each bar
where a sub drop falls (``drops.py``).

The master is the brief's: the club's or streaming's targets from the config
(REQ-MST-06), as loud as the limiter goes without saturating (REQ-MST-08),
with a mono low end and the stages before the limiter (``STAGES``), and the
mix part's own strip, stages and Maximizer where it has them.
"""

from __future__ import annotations

from collections.abc import Collection, Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

from mph.bench import mix as mixing
from mph.brief import backgrounds, choose, drops, figures, harmony, knobs, together
from mph.brief.assembly import Voice, Work
from mph.brief.choose import Choice
from mph.brief.follow import Moves
from mph.brief.forms import Section
from mph.brief.turns import plain, written
from mph.parts.registry import MIX, PRODUCTION

MAXIMIZER = {"boost": 10.0, "ceiling": -1.0}  # a start for Renoise's: SuperCollider's limiter
# finds its own boost (REQ-MST-08)
MASTERING = frozenset({"maximizer", "loudness", "true_peak", "settle"})
VOCAL = "vocal"  # the role of a sound that is a voice (REQ-BEN-09)
STRIP = "strip"  # the slot of a strip that another mix lends
SWELLS = frozenset({"ride", "shaker", "tamb"})  # they swell between the kicks of a pumping mix
THROWN = 0  # dB: how much of a stroke goes to what it is thrown to, unless its strip says
STAGES = {"mono_below": 120.0, "warmth": 1.5, "glue": 2.0, "clipper": 2.0}  # REQ-MST-09, -10


def chosen(work: Work, roles: Collection[str]) -> Choice | None:
    """The mix the brief pins, or one drawn from those made for production, or with
    the tags it asks for, by the roles it has a strip for (REQ-ASM-17); None when
    there isn't a mix at all."""
    if pins := work.brief.parts.get(MIX):
        part = work.registry.get(pins[0])
        return None if part is None else choose.pinned(part, work.stars_of)
    tags = work.tagged(MIX, work.brief.tags.get(MIX, ())) or (PRODUCTION,)
    found = work.draw(
        work.registry.of(MIX), MIX, tags=tags, worth=lambda mix: together.mixes(mix, roles)
    )
    if found is None:
        work.gap("there is no mix part at all", "each voice plays at its role's level")
    elif found.stand_in:
        work.gap(f"no mix fits {work.blend()}", f"{found.part.id} stands in")
    return found


@dataclass(frozen=True, slots=True)
class Strip:
    """What a role's voices go through, and the mix that lent it, if one did."""

    table: Mapping[str, Any]
    lent: Choice | None = None


@dataclass(slots=True)
class Mixed:
    """The voices as a mix plays them, and how it was fitted, in words."""

    voices: tuple[Voice, ...]
    moves: tuple[str, ...] = ()  # how its automation was read, when it isn't as it was written
    turned: list[str] = field(default_factory=list)  # the sends' and master's the brief turns

    @property
    def fitted(self) -> tuple[str, ...]:
        return (*self.moves, *_turned("it is", self.turned))


def mix_into(
    track: dict[str, Any],
    work: Work,
    mix: Choice | None,
    form: Choice | None,
    voices: tuple[Voice, ...],
    *,
    sections: Sequence[Section],
) -> Mixed:
    """Write a mix and the brief's master into the track, and return the voices
    as they play in it."""
    body: Mapping[str, Any] = {} if mix is None else mix.part.body
    here = None if form is None else form.part
    moves = None if mix is None else Moves.of(mix.part, here, tuple(sections), work.registry)
    tables, strips = track["voices"], _strips(work, mix, voices)
    synths = {v.name: _on_voice(tables, v, strips[v.role].table, moves) for v in voices}
    thrown = {v.name: _thrown(tables, v.name, body.get("sends", {})) for v in voices}
    as_written = moves is not None and moves.as_written
    grows = backgrounds.grown(tables, voices, sections, as_written=as_written)
    turned = knobs.on_voices(tables, work, voices, list(body.get("sends", {})))
    if backgrounds.ringing_out(tables, voices, sections):
        track["tail_s"] = backgrounds.tail_s(track["bpm"])
    waits = drops.alone(tables, voices, sections)
    if sends := _sends(body.get("sends", {}), tables, moves):
        track["sends"] = sends
    fullest = max(range(len(track["sections"])), key=lambda n: len(track["sections"][n]["play"]))
    if chain := _sidechain(body, voices, fullest):
        track["sidechain"] = chain
    track["master"] = _master(work, _over_all(body.get("master", {}), moves))
    return Mixed(
        turned=knobs.on_mix(track, work, sections),
        moves=_read(body, moves, voices, sends, grows),
        voices=tuple(
            replace(
                v,
                table=tables[v.name],
                strip=strips[v.role].lent,
                fitted=(
                    *v.fitted,
                    *synths[v.name],
                    *thrown[v.name],
                    *([grows[v.name]] if v.name in grows else ()),
                    *_turned("its strip", turned.get(v.name, ())),
                    *([waits[v.name]] if v.name in waits else ()),
                ),
            )
            for v in voices
        ),
    )


def _strips(work: Work, mix: Choice | None, voices: Sequence[Voice]) -> Mapping[str, Strip]:
    """A strip for each role: the mix's own, or one that another mix lends."""
    body: Mapping[str, Any] = {} if mix is None else mix.part.body
    roles = dict.fromkeys(v.role for v in voices)
    found = {role: Strip(_strip(body, role)) for role in roles}
    without = [role for role in roles if role not in body.get("voices", {})]
    for role in without if mix else ():
        if lender := _lender(work, role, without):
            theirs = _strip(lender.part.body, role).get("mix", {})
            found[role] = Strip({"mix": _lent(theirs, body.get("sends", {}))}, lender)
    return found


def _strip(body: Mapping[str, Any], role: str) -> Mapping[str, Any]:
    found: Mapping[str, Any] = body.get("voices", {}).get(role, {})
    return found


def _lender(work: Work, role: str, without: Collection[str]) -> Choice | None:
    """A mix made for production that has a place for a role which the track's has none
    for. One that has more of those roles is likelier, so that they share a room."""
    having = [m for m in work.registry.of(MIX) if PRODUCTION in m.tags and _strip(m.body, role)]
    return work.draw(having, STRIP, role, worth=lambda mix: together.mixes(mix, without))


def _lent(strip: Mapping[str, Any], sends: Collection[str]) -> dict[str, Any]:
    """Another mix's strip as it stands, with those of its sends that this mix has too."""
    send = {name: level for name, level in strip.get("send", {}).items() if name in sends}
    settings = {name: value for name, value in strip.items() if name != "send"}
    return {**settings, **({"send": send} if send else {})}


def _turned(what: str, said: Sequence[str]) -> tuple[str, ...]:
    return (f"{what} as the brief turns it: {', '.join(said)}",) if said else ()


def _read(
    body: Mapping[str, Any],
    moves: Moves | None,
    voices: Sequence[Voice],
    sends: Mapping[str, Any],
    grows: Collection[str],
) -> tuple[str, ...]:
    """How the mix's automation was read, unless it is as it was written, but for what
    moves of a background that ``grows`` instead."""
    if moves is None or moves.as_written:
        return ()
    tables = [(v.name, _strip(body, v.role)) for v in voices]
    tables += [(name, body["sends"][name]) for name in sends]
    tables += [("the master", body.get("master", {}))]
    moving = []
    for name, table in tables:
        controls = (*table.get("automate", {}), *table.get("knobs", {}))
        others = [c for c in controls if name not in grows or c not in backgrounds.GROWS]
        moving += [f"{name}'s {' and '.join(others)}"] if others else []
    return (moves.said(moving),) if moving else ()


# --- its automation, over this track's sections ------------------------------------------


def _on_voice(
    tables: dict[str, dict[str, Any]],
    voice: Voice,
    strip: Mapping[str, Any],
    moves: Moves | None,
) -> tuple[str, ...]:
    """Put a voice through its role's strip, and turn the knobs of its synth as the
    mix does when it is the one they were turned on; and what that turned, in words."""
    if moves is None:
        return ()
    table, automate = tables[voice.name], strip.get("automate", {})
    among = moves.heard_in(voice.role, automate)
    own = _moving(strip.get("mix", {}), automate, moves, voice.sections, among)
    table.update(
        {name: found for name, found in zip(("mix", "automate"), own, strict=True) if found}
    )
    if not strip.get("knobs") or knobs.player(table, voice.role) != strip["synth"]:
        return ()
    lanes = [mixing.turned(name, raw, voice.name) for name, raw in strip["knobs"].items()]
    turning = {lane.target: moves.over(lane, voice.sections, among) for lane in lanes}
    found = knobs.on_synth(table, turning, voice.turns)
    tables[voice.name] = found.table
    return (f"its synth as the mix turns it: {', '.join(found.said)}",)


def _thrown(
    tables: dict[str, dict[str, Any]], name: str, sends: Collection[str]
) -> tuple[str, ...]:
    """Give a voice whose pattern throws some of its strokes to a send (REQ-MIX-07) a level
    there, where the mix gives it none; what it throws to a send that the mix hasn't got, or
    moves by itself, goes nowhere. How, in words."""
    table = tables[name]
    if not (throws := table.get("throws")):
        return ()
    moving, strip = table.get("automate", {}), table.get("mix", {})
    kept = {to: row for to, row in throws.items() if to in sends and to not in moving}
    levels = {**dict.fromkeys(kept, THROWN), **strip.get("send", {})}
    tables[name] = {k: v for k, v in table.items() if k != "throws"}
    if kept:
        tables[name] |= {"throws": kept, "mix": {**strip, "send": levels}}
    new, lost = [to for to in kept if to not in strip.get("send", {})], [*(throws - kept.keys())]
    said = [f"thrown to the mix's own {' and '.join(new)}"] if new else []
    return (*said, *([f"without its throws to {' and '.join(sorted(lost))}"] if lost else []))


def _over_all(table: Mapping[str, Any], moves: Moves | None) -> dict[str, Any]:
    """A send's or the master's table, with its automation over the whole track."""
    settings = {name: found for name, found in table.items() if name != "automate"}
    automate = table.get("automate", {})
    if moves is None or not automate:
        return dict(table)
    found, lanes = _moving(settings, automate, moves, range(len(moves.here)))
    return {**found, **({"automate": lanes} if lanes else {})}


def _moving(
    settings: Mapping[str, Any],
    automate: Mapping[str, Any],
    moves: Moves,
    sections: Iterable[int],
    among: Iterable[int] | None = None,
) -> tuple[dict[str, Any], dict[str, Any]]:
    """A strip's settings, or a send's with its effect's, and its lanes, over some of
    the track's sections. A control that holds one value there is a setting."""
    if moves.as_written:
        return dict(settings), dict(automate)
    found, lanes = dict(settings), dict[str, Any]()
    own = (*mixing.MOVABLE, *mixing.EFFECT_MOVES.get(str(settings.get("kind")), ()))
    strip = mixing.strip(None, automate, "a mix part")
    for lane in strip.lanes if strip is not None else ():
        knob = moves.over(lane, sections, among)
        if not isinstance(knob, float):
            lanes[lane.target] = written(knob)
        elif lane.target in own:
            found[lane.target] = plain(knob)
        else:
            found["send"] = {**found.get("send", {}), lane.target: plain(knob)}
    return found, lanes


def _sends(
    sends: Mapping[str, Mapping[str, Any]],
    tables: Mapping[str, Mapping[str, Any]],
    moves: Moves | None,
) -> dict[str, Any]:
    """The sends something here feeds: a voice, or a send that a voice feeds.
    A send only feeds those after it (REQ-MIX-02), so one pass finds them all."""
    fed = {name for table in tables.values() for name in _fed_by(table.get("mix", {}), table)}
    kept: dict[str, Any] = {}
    for name, send in sends.items():
        if name in fed:
            kept[name] = _over_all(send, moves)
            fed |= set(_fed_by(send, send))
    return kept


def _fed_by(strip: Mapping[str, Any], table: Mapping[str, Any]) -> tuple[str, ...]:
    return (*strip.get("send", {}), *table.get("automate", {}))


def _sidechain(
    body: Mapping[str, Any], voices: tuple[Voice, ...], fullest: int
) -> dict[str, Any] | None:
    """The mix's sidechain on this track's voices: its trigger is the trigger role's
    voice in the fullest section. What it ducks is there to be heard pumping, with the
    ride, shaker and tambourine (``SWELLS``), unless the mix or the lines say it isn't."""
    chain: Mapping[str, Any] = body.get("sidechain") or {}
    triggers = [v for v in voices if v.role == str(chain.get("trigger"))]
    ducked = [v for v in _ducked(body, chain, voices) if v not in triggers]
    if not triggers or not ducked:
        return None
    trigger = next((v for v in triggers if fullest in v.sections), triggers[0])
    settings = {k: v for k, v in chain.items() if k not in ("trigger", "targets")}
    if not _pumps(chain):
        swelling = []
    elif any(_sounds_under(v, trigger) for v in ducked):
        swelling = [v for v in voices if v.role in SWELLS and v not in ducked]
    else:
        settings["pumps"], swelling = False, []
    names = [v.name for v in (*ducked, *swelling)]
    return {"trigger": trigger.name, "targets": names, **settings}


def _ducked(
    body: Mapping[str, Any], chain: Mapping[str, Any], voices: Sequence[Voice]
) -> list[Voice]:
    """The voices a sidechain ducks: its targets, or every line when none of them is
    here. One that pumps also ducks a line in a role that its mix hasn't got. A voice
    that sings rides on top of the pump, unless it is a target (REQ-BEN-12)."""
    named = set(map(str, chain.get("targets", ())))
    lines = [v for v in voices if harmony.pitched(v.pattern.part.body) and not _sings(v)]
    if not any(v.role in named for v in voices):
        named |= {v.role for v in lines}
    elif _pumps(chain):
        named |= {v.role for v in lines} - set(body.get("voices", {}))
    return [v for v in voices if v.role in named]


def _pumps(chain: Mapping[str, Any]) -> bool:
    return bool(chain.get("pumps", True))


def _sounds_under(line: Voice, trigger: Voice) -> bool:
    """Whether the duck is still down on some note of a line: right after a hit."""
    together = set(line.sections) & set(trigger.sections)
    return bool(together) and figures.sounds_after(line.table, trigger.table)


def _sings(voice: Voice) -> bool:
    return "syllables" in voice.table or voice.table["sound"].get("role") == VOCAL


def _master(work: Work, strip: Mapping[str, Any]) -> dict[str, Any]:
    club = work.brief.master == "club"
    targets = work.targets
    return {
        **STAGES,
        **{k: v for k, v in strip.items() if k not in MASTERING},
        "maximizer": dict(strip.get("maximizer", MAXIMIZER)),
        "loudness": targets.target_lufs_integrated if club else targets.streaming_lufs_integrated,
        "true_peak": targets.max_true_peak_dbtp if club else targets.streaming_true_peak_dbtp,
        "settle": True,
    }
