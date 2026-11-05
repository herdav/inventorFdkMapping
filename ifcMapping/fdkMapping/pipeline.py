"""
run_mapping(): das ganze Mapping in zehn Schritten, gemeinsam genutzt von der
Kommandozeile, dem eigenständigen Fenster und der ifcMapping-App.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from common.report import Report
from fdkMapping.assembly import build_assembly
from fdkMapping.checks import run_checks
from fdkMapping.config import load_mapping, load_plant
from fdkMapping.conventions import Conventions
from fdkMapping.ifc import open_ifc
from fdkMapping.modeljson import build_model_json
from fdkMapping.ports import build_ports
from fdkMapping.reclassify import detach_zones, reclassify_occurrences, reclassify_types
from fdkMapping.systems import build_drive_systems, build_root_system, build_sectors

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
DEFAULT_OUT = HERE / "out"
DEFAULT_INPUT = ROOT / "projects"


@dataclass
class MappingResult:
    """Was ein Lauf ergibt: Bericht, Schema, Zielpfade, geschriebene Dateien und Prüfergebnisse."""
    report: Report
    dry_run: bool
    schema: str = ""
    products: int = 0
    targets: dict[str, Path] = field(default_factory=dict)
    written: list[Path] = field(default_factory=list)
    checks: dict = field(default_factory=dict)


def output_targets(input_path: Path, out_dir: Path) -> dict[str, Path]:
    """Die drei Ausgabedateien eines Laufs: angereichertes IFC, model.json, bericht.md."""
    out_dir = Path(out_dir)
    return {
        "ifc": out_dir / f"{Path(input_path).stem}_fdk.ifc",
        "json": out_dir / "model.json",
        "report": out_dir / "bericht.md",
    }


def run_mapping(input_path: Path, mapping_path: Path, plant_path: Path,
                out_dir: Path = DEFAULT_OUT, dry_run: bool = False,
                report: Report | None = None,
                conv: Conventions | None = None) -> MappingResult:
    """
    Führt das Mapping aus und schreibt, ausser im Probelauf, die drei Dateien.
    Der Aufrufer liefert den Report, damit ein Fenster die Meldungen eintreffen
    sehen kann, statt sie danach von stdout abzulesen.
    """
    r = report or Report()
    conv = conv or Conventions()
    input_path = Path(input_path)
    result = MappingResult(report=r, dry_run=dry_run)

    mapping = load_mapping(mapping_path)
    plant = load_plant(plant_path)

    r.info(f"Lese {input_path.name}")
    f = open_ifc(input_path)
    result.schema = f.schema
    result.products = len(f.by_type("IfcProduct"))
    r.info(f"Schema {f.schema}, {result.products} Produkte")
    r.info("")
    if not f.schema.startswith("IFC4X3"):
        r.warn(f"Schema ist {f.schema}, erwartet IFC4X3. Die bahnspezifischen "
               f"Klassen und Enumerationen des FDK gibt es erst ab IFC4.3. "
               f"In Revit als IFC4X3_ADD2 exportieren, sonst bleibt das "
               f"Mapping unvollständig")

    # Die Schritte 1 bis 9, in der Reihenfolge, in der sie aufeinander aufbauen
    by_designation, rows = reclassify_occurrences(f, mapping, conv, r)
    reclassify_types(f, mapping, r)
    detach_zones(f, by_designation, rows, r)
    ports, ports_per_component, port_system = build_ports(
        f, by_designation, plant, conv, r)
    systems, perimeters = build_sectors(f, by_designation, rows, plant,
                                        ports, conv, r)
    drives = build_drive_systems(f, by_designation, plant, conv, r)
    root, _ = build_root_system(f, by_designation, rows, plant, ports, ports_per_component,
                                port_system, systems, perimeters, conv, r)
    build_assembly(f, by_designation, rows, plant, conv, r)
    result.checks = run_checks(f, rows, plant, ports, ports_per_component,
                               port_system, systems, conv, r, by_designation)

    targets = output_targets(input_path, out_dir)
    result.targets = targets

    if dry_run:
        r.info("")
        r.info("- Probelauf, nichts geschrieben -")
    else:
        for path in targets.values():
            path.parent.mkdir(parents=True, exist_ok=True)
        f.write(str(targets["ifc"]))
        model = build_model_json(f, by_designation, rows, plant, ports,
                                 port_system, systems, perimeters, drives,
                                 str(input_path), conv, root)
        targets["json"].write_text(
            json.dumps(model, indent=2, ensure_ascii=False), encoding="utf-8")
        targets["report"].write_text(
            r.as_markdown("FDK-Mappingbericht", input_path.name,
                          "Keine Warnungen. Das Modell trägt die Anlagenlogik "
                          "vollständig."),
            encoding="utf-8")
        result.written = list(targets.values())
        r.info("")
        for path in targets.values():
            r.info(f"-> {path}")

    r.info("")
    r.info(f"{len(r.warnings)} Warnungen, {len(r.errors)} Fehler")
    return result
