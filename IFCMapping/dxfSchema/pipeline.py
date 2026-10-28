"""
Die Einstiegspunkte, gemeinsam genutzt von Kommandozeile, eigenständigem
Fenster und ifcMapping-App: eine Zeichnung in ein Schema lesen und das Ganze
ausführen.
"""

from __future__ import annotations

from pathlib import Path

from common.report import Report, silent_sink
from dxfSchema.checks import check
from dxfSchema.conventions import Conventions
from dxfSchema.derive import derive
from dxfSchema.edits import apply_edits, edits_path_for, load_edits
from dxfSchema.dxf.extract import extract
from dxfSchema.model import Schema
from dxfSchema.modelcheck import attach_model
from dxfSchema.export.outputs import write_outputs
from dxfSchema.export.plantyaml import export_plant_yaml
from dxfSchema.simulate import reset_states
from dxfSchema.status import open_items

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_INPUT = ROOT / "projects"          # newest_dxf() sucht hier rekursiv
DEFAULT_OUT = HERE / "out"


def load_schema(input_path: Path, edits_path: Path | None = None,
                r: Report | None = None, model: Path | None = None,
                conv: Conventions | None = None) -> Schema:
    """Liest die Zeichnung, leitet das Schema her, wendet die gespeicherten
    Bearbeitungen an, hängt die Bezeichnungen des Modells an und führt die
    Prüfungen aus.  edits_path None heisst «neben der Zeichnung»."""
    r = r or Report(sink=silent_sink)
    conv = conv or Conventions()
    input_path = Path(input_path)
    r.info(f"Lese {input_path.name}")
    schema = derive(extract(input_path, conv), input_path.name, conv)
    reset_states(schema)
    edits_path = edits_path_for(input_path) if edits_path is None else Path(edits_path)
    edits = load_edits(edits_path)
    if edits:
        origin = edits.get("source")
        if origin and origin != input_path.name:
            r.note(f"Die Setzungen in {edits_path.name} stammen von {origin}, die "
                   f"Zeichnung heisst {input_path.name}; sie gelten, soweit die "
                   f"Namen noch passen")
        n = apply_edits(schema, edits, r)
        r.step(f"{n} manuelle Setzungen aus {edits_path.name} uebernommen")
    if model is not None:
        attach_model(schema, model, r)
    check(schema, r)
    return schema


def newest_dxf(folder: Path = DEFAULT_INPUT) -> Path | None:
    """Die neueste DXF unter dem Ordner, oder None."""
    candidates = sorted(Path(folder).rglob("*.dxf"),
                        key=lambda p: p.stat().st_mtime, reverse=True)
    return candidates[0] if candidates else None


def run(input_path: Path, out_dir: Path = DEFAULT_OUT,
        export_to: Path | None = None, keep_from: Path | None = None,
        model: Path | None = None, report: Report | None = None,
        edits_path: Path | None = None, conv: Conventions | None = None) -> dict:
    """Liest die Zeichnung und schreibt alle Ausgaben, auf Wunsch auch plant.yaml
    ins Projekt.  Gibt Schema, Bericht und geschriebene Dateien zurück.
    """
    r = report or Report()
    schema = load_schema(input_path, edits_path, r, model, conv)
    edits_name = (Path(edits_path) if edits_path else edits_path_for(input_path)).name
    r.info("")
    written = write_outputs(schema, out_dir, r, edits_name)
    if export_to is not None:
        r.info("")
        written.append(export_plant_yaml(schema, export_to, r, keep_from, edits_name))
    r.info("")
    pending = open_items(schema)
    if pending:
        r.warn(f"{len(pending)} offene Verknuepfungen, in der Oberflaeche setzen")
    r.info(f"{len(r.warnings)} Warnungen, {len(r.errors)} Fehler")
    return {"schema": schema, "report": r, "written": written}
