"""
Designations as Inventor hands them over.  A further occurrence of the same
part is counted with a colon (FD_Blau:2), a plant may number pieces by hand
(FD_Blau_2), and often every piece carries a number so the plain family
name (FD_Blau) exists in no model at all.  plant.yaml speaks of the family;
these helpers say which part of the model that is.  Used by dxfSchema for
the model check and by fdkMapping for ports and model.json.
"""

from __future__ import annotations

import re
from typing import Iterable


def piece_names(name: str, candidates: Iterable[str]) -> list[str]:
    """The counted pieces of a designation among the candidates, in numbered
    order: 'FD_Blau' -> ['FD_Blau:1', 'FD_Blau:2']."""
    pattern = re.compile(rf"{re.escape(name)}[:_](\d+)")
    found = []
    for candidate in candidates:
        match = pattern.fullmatch(candidate)
        if match:
            found.append((int(match.group(1)), candidate))
    return [candidate for _, candidate in sorted(found)]


def known_as(name: str, candidates: Iterable[str]) -> str | None:
    """What a plant name stands for in the model: itself when the model has
    it, else its first counted piece, else nothing."""
    candidates = list(candidates)
    if name in candidates:
        return name
    pieces = piece_names(name, candidates)
    return pieces[0] if pieces else None
