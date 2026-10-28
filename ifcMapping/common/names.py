"""
Bezeichnungen, wie Inventor sie übergibt.  Ein weiteres Vorkommen desselben
Teils wird mit einem Doppelpunkt gezählt (FD_Blau:2), eine Anlage kann Stücke
von Hand nummerieren (FD_Blau_2), und oft trägt jedes Stück eine Nummer, so
dass der blosse Familienname (FD_Blau) in keinem Modell vorkommt.  plant.yaml
spricht von der Familie; diese Hilfsfunktionen sagen, welches Teil des Modells
das ist.  Genutzt von dxfSchema für den Modellabgleich und von fdkMapping für
Ports und model.json.
"""

from __future__ import annotations

import re
from typing import Iterable


def piece_names(name: str, candidates: Iterable[str]) -> list[str]:
    """Die gezählten Stücke einer Bezeichnung unter den Kandidaten, in
    Nummernfolge: 'FD_Blau' -> ['FD_Blau:1', 'FD_Blau:2']."""
    pattern = re.compile(rf"{re.escape(name)}[:_](\d+)")
    found = []
    for candidate in candidates:
        match = pattern.fullmatch(candidate)
        if match:
            found.append((int(match.group(1)), candidate))
    return [candidate for _, candidate in sorted(found)]


def known_as(name: str, candidates: Iterable[str]) -> str | None:
    """Wofür ein Anlagenname im Modell steht: er selbst, wenn das Modell ihn hat,
    sonst sein erstes gezähltes Stück, sonst nichts."""
    candidates = list(candidates)
    if name in candidates:
        return name
    pieces = piece_names(name, candidates)
    return pieces[0] if pieces else None
