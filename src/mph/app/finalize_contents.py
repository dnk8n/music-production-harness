"""The two tables of the Finalize view: what goes into a release, and what its last one left
out (spec/components/companion-app.md, REQ-UX-18, steps 7 and 9).

Both go by mph's own list of what a release can hold (``mph.bench.contents``). The form has a
choice for each of its rows, in the bundle or excluded, and ``chosen`` reads back what the
user made of them. The page has the rows of both versions, mph's render and one that the user
finished by hand, and shows those of the one that is picked.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import groupby
from pathlib import Path
from typing import Any

from mph import release
from mph.app.desk import Desk
from mph.bench import contents, ideas, packing, stems
from mph.bench.contents import Choice, Row
from mph.bench.excluded import Excluded
from mph.bench.releases import Release
from mph.catalogue import shares
from mph.release import Said

RENDER, OWN = "render", "own"  # the versions: mph's own render, and one that the user finished
IN, OUT = "in", "out"  # what is chosen for a row
SHORT = 8  # rows under a heading that isn't folded at first,
FEW = 2  # and those that are as quickly chosen one by one
RENDERED_FIRST = "They are rendered first, which takes a while."
NOT_YET = "What made it and the recordings that it plays are listed here once it is rendered."
UNSAID = "Say that you may pass on what is private in it, or exclude that"
CHANGED = "What is private in it has changed since you said so: look at the table again"


@dataclass(frozen=True, slots=True)
class Line:
    """A row of mph's list on the page."""

    row: Row
    only: str = ""  # the version that it goes with, unless that is both
    there: bool = False  # whether it is in the bundle

    @property
    def goes(self) -> str:
        """The name of its choice in the form. The song that a version of the user's own came
        from can be called the same as mph's."""
        return f"{'came' if self.only == OWN else 'goes'}:{self.row.name}"

    @property
    def offered(self) -> bool:
        """Whether there is anything to choose: some of it is always in, and a recording that
        isn't on this computer can't be."""
        return not (self.row.fixed or self.row.gone)

    @property
    def is_cover(self) -> bool:
        return self.row.name == contents.COVER


@dataclass(frozen=True, slots=True)
class Group:
    """The rows under one heading."""

    name: str
    lines: tuple[Line, ...]
    note: str = ""  # what the user should know of them first

    @property
    def key(self) -> str:
        return ideas.slug(self.name)

    @property
    def only(self) -> str:
        return self.lines[0].only

    @property
    def there(self) -> int:
        return sum(line.there for line in self.lines)

    @property
    def short(self) -> bool:
        return len(self.lines) <= SHORT

    @property
    def many(self) -> bool:
        """Whether there are enough of them to choose for all at once."""
        return sum(line.offered for line in self.lines) > FEW

    @property
    def mixed(self) -> bool:
        """Whether some of what can be chosen is private and some isn't."""
        return len({line.row.private for line in self.lines if line.offered}) > 1


@dataclass(frozen=True, slots=True)
class Table:
    """What goes into the next release, and the words to confirm for what is private."""

    groups: tuple[Group, ...]
    version: str  # the one that is picked
    pictured: bool  # whether it has a cover
    word: str  # stands for all that is private among its rows, as the page shows them
    allowed: bool  # whether the user has said so already: while a release couldn't start
    error: str = ""
    note: str = ""
    terms: str = shares.WORD

    @property
    def private(self) -> list[Line]:
        return [line for group in self.groups for line in group.lines if line.row.private]

    def goes_out(self, line: Line) -> bool:
        """Whether it goes out with the version that is picked."""
        return line.there and line.only in ("", self.version)

    @property
    def asks(self) -> bool:
        return any(self.goes_out(line) for line in self.private)


def lines(
    desk: Desk, report: Mapping[str, Any], typed: Release, says: Mapping[str, Said]
) -> list[Line]:
    """Everything that a release of a take can hold, in the order of the page, by the take's
    newest ``report`` and what the finished file ``says`` about itself."""
    file = packing.will_be(desk.cfg, says, by_hand=bool(typed.own))
    image = says.get(release.ARTWORK)
    cover = contents.the_cover(Path(image.value) if image and image.value else None)
    take = packing.of_the_take(desk.cfg, desk.runner, report)
    folder = packing.rendered_in(desk.cfg, report) if report else None
    came = contents.by_hand(desk.path(typed.project_file), take, folder)
    return [
        *(Line(row) for row in (*contents.of_the_track(file), cover)),
        *(Line(row, OWN) for row in came if row.group == contents.OWN),
        *(Line(row, RENDER) for row in take if row.group != contents.RECORDINGS),
        *(Line(row) for row in take if row.group == contents.RECORDINGS),
    ]


def choice(typed: Release) -> Choice:
    """What the user made of the list before."""
    return Choice(typed.with_stems, typed.put_in, typed.left_out)


def chosen(held: Iterable[Line], before: Choice, version: str, sent: Mapping[str, str]) -> Choice:
    """What the form says of the list. What has come to that since the page was made is left
    as it was. Of two things by the same name, the one of the ``version`` picked counts."""
    asked = sorted(
        (line for line in held if line.offered and line.goes in sent),
        key=lambda line: line.only in ("", version),
    )
    by_name = {line.row.name: line for line in asked}
    wanted = {name: sent[line.goes] == IN for name, line in by_name.items()}
    return before.with_([line.row for line in by_name.values()], wanted)


def of(held: Iterable[Line], version: str) -> list[Row]:
    """The list of one version."""
    return [line.row for line in held if line.only in ("", version)]


def word(held: Iterable[Line]) -> str:
    """Stands for all that is private on a page, whichever of it goes in."""
    return contents.word(line.row for line in held)


def table(
    held: Sequence[Line], now: Choice, asked: Mapping[str, str], *, first: bool, error: str = ""
) -> Table:
    """The table with what is chosen ``now``, or what the form was ``asked`` when it wasn't
    saved. The stems have to be rendered ``first``, or are there."""
    there = [replace(line, there=_is_in(line, now, asked)) for line in held]
    notes = {contents.STEMS: RENDERED_FIRST if first else ""}
    said = word(held)
    return Table(
        tuple(
            Group(name, tuple(group), notes.get(name, ""))
            for name, group in groupby(there, key=lambda line: line.row.group)
        ),
        asked.get("version", RENDER),
        asked.get("cover_from") != "none",
        said,
        bool(said) and asked.get("allowed") == said,
        error,
        NOT_YET if any(line.row.name == contents.ALL_STEMS for line in held) else "",
    )


def _is_in(line: Line, now: Choice, asked: Mapping[str, str]) -> bool:
    if line.offered and line.goes in asked:
        return asked[line.goes] == IN
    return now.takes(line.row)


def stems_first(desk: Desk, benchmark_id: str, variant: str) -> bool:
    """Whether a take's stems have to be rendered before they can go into a release."""
    with desk.lib.connect() as conn:
        return stems.wanted(desk.cfg, conn, benchmark_id, variant, desk.home) is not None


# --- what the last release left out ----------------------------------------------------------


@dataclass(frozen=True, slots=True)
class LeftOut:
    """A row of the table of what isn't in a release."""

    name: str
    title: str
    says: str
    licence: str
    link: str
    where: str  # its place on this computer as people write it, or "" when it has none,
    path: str  # and in full
    there: bool  # whether it is there still

    @property
    def terms(self) -> str:
        """Its licence and its page, as one text to copy."""
        return ", ".join(filter(None, (self.licence, self.link)))


def left_out(desk: Desk, found: Iterable[Excluded]) -> tuple[tuple[str, tuple[LeftOut, ...]], ...]:
    """What a release left out, under the headings of the form's table."""
    return tuple(
        (name, tuple(_left_out(desk, one) for one in group))
        for name, group in groupby(found, key=lambda one: one.group)
    )


def _left_out(desk: Desk, one: Excluded) -> LeftOut:
    return LeftOut(
        one.name,
        " ".join(filter(None, (one.title, one.whose))),
        one.says,
        one.licence,
        one.link,
        desk.written(Path(one.where)) if one.where else "",
        one.where,
        bool(one.where) and Path(one.where).exists(),
    )
