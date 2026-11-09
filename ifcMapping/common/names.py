"""
Bezeichnungen, wie Inventor sie übergibt.  Inventor zählt weitere Vorkommen
desselben Teils mit Doppelpunkt (FD_Blau:2).  Eine Anlage kann Stücke auch von
Hand nummerieren (FD_Blau_2).  Oft trägt jedes Stück eine Nummer.  Dann fehlt
der blosse Familienname (FD_Blau) im Modell.  plant.yaml spricht von der
Familie; diese Hilfsfunktionen finden das Teil im Modell dazu.  Genutzt von
dxfSchema für den Modellabgleich und von fdkMapping für Ports und model.json.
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
