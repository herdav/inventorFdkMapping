"""
Kommandozeile von fdkMapping.

    python -m fdkMapping model.ifc --plant projects/X/config/plant.yaml --dry-run
    python -m fdkMapping model.ifc --plant projects/X/config/plant.yaml
    python -m fdkMapping model.ifc --plant ... --mapping other/mapping.csv
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.variant import default_variant, load_variant
from fdkMapping.conventions import Conventions
from fdkMapping.pipeline import DEFAULT_OUT, run_mapping


def resolve_variant(variant_arg: str | None):
    """Die Variante aus --variant, sonst die erste unter variants/; None, wenn sie nicht lesbar ist."""
    try:
        return load_variant(variant_arg) if variant_arg else default_variant()
    except Exception as exc:                          # noqa: BLE001
        print(f"Variante nicht lesbar: {exc}")
        return None


def main(argv: list[str] | None = None) -> int:
    """Prüft die Eingaben und führt das Mapping aus; 1 bei Fehlern im Bericht."""
    # Der Bericht enthält Umlaute, und eine umgeleitete Standardausgabe würde
    # sonst an der Windows-Standard-Codepage scheitern.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:                            # noqa: BLE001
            pass

    parser = argparse.ArgumentParser(
        prog="fdkMapping",
        description="Enrich an IFC with SBB FDK traction power semantics")
    parser.add_argument("input", type=Path, help="the IFC from Revit")
    parser.add_argument("--plant", type=Path, required=True, metavar="YAML",
                        help="plant.yaml of this plant")
    parser.add_argument("--mapping", type=Path, metavar="CSV",
                        help="mapping.csv; default: the one of the variant")
    parser.add_argument("--variant", type=Path, metavar="FOLDER",
                        help="variant folder with variant.yaml; default: the "
                             "first under variants/")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--dry-run", action="store_true",
                        help="run every step and check, but write nothing")
    args = parser.parse_args(argv)

    if not args.input.exists():
        print(f"Datei nicht gefunden: {args.input}")
        return 1
    if not args.plant.exists():
        print(f"plant.yaml nicht gefunden: {args.plant}")
        return 1
    variant = resolve_variant(args.variant)
    mapping = args.mapping or (variant.file("mapping", "table") if variant else None)
    if mapping is None or not Path(mapping).exists():
        print(f"mapping.csv nicht gefunden: {mapping or '(keine Variante)'}")
        return 1

    print()
    result = run_mapping(args.input, mapping, args.plant, args.out_dir,
                         args.dry_run, conv=Conventions.from_variant(variant))
    return 1 if result.report.errors else 0
