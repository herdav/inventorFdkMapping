"""
Wo ifcSimulation sucht, wenn niemand etwas vorgibt: im Ordner projects von
IFCMapping nach Modellen, im eigenen out/ für das, was die Kommandozeile schreibt.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_INPUT = ROOT / "projects"
DEFAULT_OUT = HERE / "out"


def newest_model(folder: Path = DEFAULT_INPUT) -> Path | None:
    """Das neueste angereicherte IFC unter dem Ordner, sonst die neueste model.json."""
    folder = Path(folder)
    if not folder.exists():
        return None
    for pattern in ("*_fdk.ifc", "model.json"):
        found = sorted(folder.rglob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        if found:
            return found[0]
    return None
