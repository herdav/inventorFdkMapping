"""
Where ifcSimulation looks for things when nobody tells it: the projects folder
of IFCMapping for models, its own out/ for what the command line writes.
"""

from __future__ import annotations

from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_INPUT = ROOT / "projects"
DEFAULT_OUT = HERE / "out"


def newest_model(folder: Path = DEFAULT_INPUT) -> Path | None:
    """The newest enriched IFC under the folder, else the newest model.json."""
    folder = Path(folder)
    if not folder.exists():
        return None
    for pattern in ("*_fdk.ifc", "model.json"):
        found = sorted(folder.rglob(pattern), key=lambda p: p.stat().st_mtime, reverse=True)
        if found:
            return found[0]
    return None
