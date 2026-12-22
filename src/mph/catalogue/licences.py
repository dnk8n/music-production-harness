"""Licences by their short names (REQ-CAT-07).

``CLEAR`` lists the ones that allow publishing a track (attribution is fine;
non-commercial and share-alike are not), which is what the reserved
``licence:clear`` label depends on.
"""

from __future__ import annotations

import re

CLEAR = frozenset({"cc0", "public-domain", "cc-by"})


def short_licence(text: str) -> str:
    """'http://creativecommons.org/licenses/by/4.0/' -> 'cc-by', and so on."""
    t = text.lower()
    if "publicdomain/zero" in t or "creative commons 0" in t:
        return "cc0"
    if "publicdomain" in t or "public domain" in t:
        return "public-domain"
    if "sampling+" in t or "sampling-plus" in t:
        return "sampling-plus"
    match = re.search(r"licenses/(by(?:-nc)?(?:-sa|-nd)?)/", t)
    if match:
        return f"cc-{match.group(1)}"
    words = {"attribution noncommercial": "cc-by-nc", "attribution": "cc-by"}
    return next((short for word, short in words.items() if word in t), "unknown")
