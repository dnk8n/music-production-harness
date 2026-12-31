"""An assembled project's files, as text (spec/components/briefs.md: REQ-ASM-01).

The whole track is a score like any other, its form and voices laid out as
Dean's scores are, with a comment over each voice that names the parts it
plays by their hashes, where they came from and their stars, and says how
they were fitted or what they stand in for. The first block is an excerpt of
it. ``texts`` loads both as score files before it gives them back, so what
``mph assemble`` writes always renders.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from typing import Any

from mph.bench import projects
from mph.brief.assemble import spoken
from mph.brief.assembly import Assembly, Voice, scored
from mph.brief.choose import Choice
from mph.parts.write import key, value

WIDTH = 88  # columns a comment wraps at
# Tables written on lines of their own, in a voice, a send or the master.
SUBTABLES = frozenset({"renoise", "phrases", "knobs", "automate"})
LAID_OUT = ("sections", "voices", "sends", "sidechain", "master")  # written after the rest
NEEDS = {
    "synth": "Nothing the repo can't hold: every sound is synthesised.",
    "free": "A few free recordings, which `mph projects fill` fetches: until then mph's own "
    "synths play their parts. Every other sound is synthesised.",
    "library": "The sounds its parts name, from the catalogue (`mph catalogue scan`).",
}


def texts(found: Assembly) -> dict[str, str]:
    """Each file's name and what it holds, once the scores have loaded."""
    written = {
        projects.PROJECT_FILE: project_text(found),
        f"{found.track_id}.toml": track_text(found),
        f"{found.block_id}.toml": block_text(found),
    }
    scored(found.brief, tomllib.loads(written[f"{found.track_id}.toml"]), found.block)
    return written


def comment(text: str) -> list[str]:
    """A comment's lines, wrapped."""
    lines = []
    current = "#"
    for word in text.split():
        if len(current) + 1 + len(word) > WIDTH:
            lines.append(current)
            current = "#"
        current += f" {word}"
    return [*lines, current]


def _table(name: str, table: Mapping[str, Any]) -> list[str]:
    """A table: its values first, then the tables that get lines of their own."""
    own = [k for k, v in table.items() if k in SUBTABLES and isinstance(v, Mapping)]
    lines = [f"[{name}]", *(f"{key(k)} = {value(v)}" for k, v in table.items() if k not in own)]
    for k in own:
        inner = table[k]
        if k == "phrases":
            for line, rows in inner.items():
                lines += ["", *_table(f"{name}.{k}.{key(line)}", rows)]
        else:
            lines += ["", *_table(f"{name}.{key(k)}", inner)]
    return lines


def came_from(choice: Choice) -> str:
    """'pattern/kick/x (3f2a..., 5 stars, from BM-DRUM-01's supercollider take)', or who
    made it, for one that somebody did."""
    part = choice.part
    stars = "not rated yet" if choice.stars is None else f"{choice.stars} stars"
    if part.sources and not part.made:
        first = part.sources[0]
        others = len(part.sources) - 1
        more = f" and {others} more {'take' if others == 1 else 'takes'}" if others else ""
        where = f"from {first.benchmark}'s {first.variant or 'plain'} take{more}"
    else:
        where = f"made: {part.made}" if part.made else "with no take of its own"
    return f"{part.id} ({part.digest}, {stars}, {where})"


def _voice_comment(voice: Voice) -> list[str]:
    says = [f"{voice.name}: {came_from(voice.pattern)}"]
    if voice.sound is None:
        says.append("its sound is a stand-in, mph's own synth for its role")
    else:
        says.append(f"its sound is {came_from(voice.sound)}")
        if credit := voice.sound.part.credit:
            says.append(f"the recording is {credit} ({voice.sound.part.licence})")
    for choice, kind in ((voice.pattern, "pattern"), (voice.sound, "sound")):
        if choice is not None and choice.stand_in:
            says.append(f"its {kind} is a stand-in, since no {kind} fits the brief's styles")
    if voice.fitted:
        says.append(f"fitted: {', '.join(voice.fitted)}")
    return comment("; ".join(says) + ".")


def track_text(found: Assembly) -> str:
    """The whole track's score."""
    track, brief = found.track, found.brief
    form = "written out in the brief" if found.form is None else came_from(found.form)
    lines = [
        *comment(
            f"Assembled by `mph assemble` from brief.toml at level {brief.level}, seed "
            f"{brief.seed} (REQ-ASM-01). Each part is named with its hash and stars. To "
            "change it, change the brief or a part and assemble again: a file someone "
            "edited is kept as it is (REQ-ASM-07)."
        ),
        *(f"{key(k)} = {value(v)}" for k, v in track.items() if k not in LAID_OUT),
        "",
        *comment(f"The form is {form}."),
        "sections = [",
        *(f"  {value(section)}," for section in track["sections"]),
        "]",
    ]
    for voice in found.voices:
        lines += ["", *_voice_comment(voice), *_table(f"voices.{key(voice.name)}", voice.table)]
    if found.mix is not None:
        says = "; ".join((f"The mix is {came_from(found.mix)}", *found.mix_fitted))
        lines += ["", *comment(f"{says}.")]
    for name, send in track.get("sends", {}).items():
        lines += ["", *_table(f"sends.{key(name)}", send)]
    if "sidechain" in track:
        lines += ["", *_table("sidechain", track["sidechain"])]
    target = "club" if brief.master == "club" else "streaming"
    lines += ["", *comment(f"Mastered at the config's {target} targets (REQ-MST-06).")]
    lines += _table("master", track["master"])
    return "\n".join(lines) + "\n"


def block_text(found: Assembly) -> str:
    """The first block: an excerpt of the whole track (REQ-TRK-03)."""
    first, last = found.block
    names = dict.fromkeys(s.name for s in found.sections if s.first <= last and s.last >= first)
    fields = {
        "id": found.block_id,
        "title": f"{found.brief.name}, bars {first} to {last}: {', '.join(names)}",
        "hear": found.track["hear"],
        "project": found.brief.name,
        "excerpt": {"of": found.track_id, "bars": [first, last]},
    }
    lines = comment(
        f"Assembled by `mph assemble` from brief.toml: {found.track_id}'s first block (REQ-ASM-01)."
    )
    return "\n".join([*lines, *(f"{k} = {value(v)}" for k, v in fields.items())]) + "\n"


def project_text(found: Assembly) -> str:
    """The project's own file (REQ-PRJ-01)."""
    brief = found.brief
    about = brief.about or (
        f"Assembled by mph from a level-{brief.level} brief and the parts it knows: "
        f"{found.track['hear']}"
    )
    fields = {
        "name": brief.name,
        "about": about,
        "spec": projects.BRIEF_FILE,  # it describes the project's benchmarks (REQ-PRC-01)
        "needs": NEEDS[brief.sounds],
    }
    lines = comment("Assembled by `mph assemble` from brief.toml (REQ-ASM-01).")
    lines += [f"{k} = {value(v)}" for k, v in fields.items()]
    lines += ["", *comment("What the finished track says about itself (REQ-MST-12).")]
    lines += _table("release", _release(found))
    return "\n".join(lines) + "\n"


def _release(found: Assembly) -> dict[str, Any]:
    """The brief's own words, and what mph knows where it has none."""
    brief = found.brief
    styles = sorted(brief.styles, key=lambda style: brief.styles[style], reverse=True)
    known = {
        "title": brief.name,
        "genre": spoken(styles[0]) if styles else "",
        "key": found.key or "",
        "tags": ", ".join(style.replace("-", " ") for style in styles),
    }
    # With no words of the brief's own, the project's say how it was made: not for a page.
    about = {} if brief.about else {"about": ""}
    return {**{k: v for k, v in known.items() if v}, **about, **brief.release}
