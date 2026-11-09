"""
Kommandozeile von dxfSchema.

    python -m dxfSchema input/plan.dxf
    python -m dxfSchema input/plan.dxf --export projects/X/config
    python -m dxfSchema input/plan.dxf --variant variants/schaltposten
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from common.variant import default_variant, load_variant
from dxfSchema.conventions import Conventions
from dxfSchema.modelcheck import newest_ifc
from dxfSchema.pipeline import DEFAULT_INPUT, DEFAULT_OUT, newest_dxf, run
from dxfSchema.export.plantyaml import template_candidates


def conventions_for(variant_arg: str | None) -> Conventions:
    """--variant gewinnt; sonst die erste Variante auf der Platte, sonst die Vorgaben."""
    try:
        variant = load_variant(variant_arg) if variant_arg else default_variant()
    except Exception as exc:                          # noqa: BLE001
        print(f"Variante nicht lesbar: {exc}")
        return Conventions()
    return Conventions.from_variant(variant)


def main(argv: list[str] | None = None) -> int:
    """Liest die Zeichnung, leitet das Schema ab und schreibt die Ausgaben; 1 bei Fehlern."""
    # Umlaute auch in einer Windows-Konsole mit Codepage 1252 ausgeben
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:                            # noqa: BLE001
            pass

    parser = argparse.ArgumentParser(
        prog="dxfSchema",
        description="Derive the plant topology from a single-line diagram in DXF")
    parser.add_argument("input", type=Path, nargs="?",
                        help="DXF file; default: newest under projects/")
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    parser.add_argument("--edits", type=Path, metavar="JSON",
                        help="manual settings; default: <input>.edits.json")
    parser.add_argument("--export", type=Path, metavar="TARGET",
                        help="also write plant.yaml there (a folder or a file), "
                             "keeping its hand-written sections")
    parser.add_argument("--keep-from", type=Path, metavar="YAML",
                        help="with --export: take control/drives/assembly from "
                             "this file; default: the plant.yaml being replaced, "
                             "else the newest other YAML in its folder")
    parser.add_argument("--no-keep", action="store_true",
                        help="with --export: derive control/drives/assembly "
                             "instead of taking them from a template")
    parser.add_argument("--model", type=Path, metavar="IFC",
                        help="IFC or model.json to check the designations "
                             "against; default: newest input IFC under projects/")
    parser.add_argument("--no-model", action="store_true",
                        help="skip the designation check")
    parser.add_argument("--variant", type=Path, metavar="FOLDER",
                        help="variant folder with variant.yaml; default: the "
                             "first under variants/")
    args = parser.parse_args(argv)

    input_path = args.input or newest_dxf()
    if input_path is None or not input_path.exists():
        print(f"Keine DXF-Datei: {input_path or DEFAULT_INPUT}")
        return 1
    model = None if args.no_model else (args.model or newest_ifc(DEFAULT_INPUT))
    if model is not None and not model.exists():
        print(f"Modell nicht gefunden: {model}")
        return 1
    # Vorlage für die Handabschnitte: --keep-from, sonst die passendste YAML im Zielordner
    keep_from = None
    if args.export is not None and not args.no_keep:
        keep_from = args.keep_from
        if keep_from is None:
            folder = args.export if args.export.is_dir() else args.export.parent
            candidates = template_candidates(folder)
            keep_from = candidates[0] if candidates else None
    print()
    result = run(input_path, args.out_dir, args.export,
                 keep_from if not args.no_keep else None, model,
                 edits_path=args.edits, conv=conventions_for(args.variant))
    return 1 if result["report"].errors else 0
