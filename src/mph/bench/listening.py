"""How loud each take plays when Dean compares them (spec/components/feedback.md,
REQ-FBK-01).

"Match loudness" plays every take at the loudness of the quietest rendered
take, by turning the player down, never by changing the files. The loudness
is that of the file the player plays: the master's integrated LUFS (ITU-R
BS.1770), plus the trim the delivered file needed to stay under the ceiling
(REQ-BEN-06). A take's stem plays at the level it has in its matched take;
stems aren't trimmed, so the trim is applied to them as well.

Booth's views give the browser these numbers (REQ-APP-02): the page only
picks the matched or the plain level, by the player's switch.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Mapping
from typing import Any

LOUDEST = 1.0  # a player's volume can only turn a file down


def trim_db(report: Mapping[str, Any]) -> float:
    """The trim the delivered file got to stay under the ceiling, in dB."""
    trim = report.get("delivery_gain_db")
    return float(trim) if isinstance(trim, int | float) and not isinstance(trim, bool) else 0.0


def played_lufs(report: Mapping[str, Any]) -> float | None:
    """The integrated loudness of the file a take plays, or None if unmeasured."""
    levels = report.get("levels")
    value = levels.get("integrated_lufs") if isinstance(levels, Mapping) else None
    if not isinstance(value, int | float) or isinstance(value, bool):
        return None
    if not math.isfinite(value):  # NaN, or silence's minus infinity
        return None
    return float(value) + trim_db(report)


def quietest(reports: Iterable[Mapping[str, Any]]) -> float | None:
    """The loudness every take is matched to: the quietest of them."""
    found = [lufs for report in reports if (lufs := played_lufs(report)) is not None]
    return min(found, default=None)


def volume(report: Mapping[str, Any], to: float | None) -> float:
    """The player's volume for a take, matched to the loudness ``to``."""
    lufs = played_lufs(report)
    if lufs is None or to is None:
        return LOUDEST
    return round(min(LOUDEST, 10 ** ((to - lufs) / 20)), 4)


def stem_volume(report: Mapping[str, Any], to: float | None, *, matched: bool) -> float:
    """The player's volume for one of a take's stems: where it sits in the take
    as delivered, matched or not."""
    take = volume(report, to) if matched else LOUDEST
    return round(min(LOUDEST, take * 10 ** (trim_db(report) / 20)), 4)
