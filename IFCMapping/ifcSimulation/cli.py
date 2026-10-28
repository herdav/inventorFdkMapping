"""
Kommandozeile von ifcSimulation.

    python -m ifcSimulation model_fdk.ifc                       # jeder Schalter in Grundstellung
    python -m ifcSimulation model_fdk.ifc --open S_2 S_3        # mit diesen Schaltern offen
    python -m ifcSimulation model_fdk.ifc --ids rules.ids --report pruefbericht.md
    python -m ifcSimulation model_fdk.ifc --dump model.json     # der Graph, wie ifcSimulation ihn liest
    python -m ifcSimulation model.json                          # ohne IFC und Geometrie

Exit-Code 1, wenn das Modell nicht lesbar ist oder ein genannter Schalter
nicht existiert, 2, wenn die IDS-Prüfung Verletzungen findet.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from common.variant import default_variant, load_variant
from ifcSimulation.conventions import Conventions
from ifcSimulation.graph import default_state, is_open
from ifcSimulation.ids import parse_ids, result_markdown, run_ids
from ifcSimulation.ifc import read_ifc
from ifcSimulation.model import Index, natural_key
from ifcSimulation.modeljson import adopt_default_state, load_model_json
from ifcSimulation.simulate import LIVE, islands, simulate, switches_feeding

MARK = {"pass": "ok ", "fail": "x  ", "untested": "?  "}


def resolve_variant(variant_arg: str | None):
    """Die Variante aus --variant, sonst die erste unter variants/; None, wenn sie nicht lesbar ist."""
    try:
        return load_variant(variant_arg) if variant_arg else default_variant()
    except Exception as exc:                          # noqa: BLE001
        print(f"Variante nicht lesbar: {exc}")
        return None


def main(argv: list[str] | None = None) -> int:
    # Umlaute auch in einer Windows-Konsole mit Codepage 1252 ausgeben
    """Liest das Modell, simuliert, druckt Schaltgeräte und Sektoren, prüft optional die IDS."""
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except Exception:                            # noqa: BLE001
            pass

    parser = argparse.ArgumentParser(
        prog="ifcSimulation",
        description="Switching simulation and IDS check on an enriched IFC")
    parser.add_argument("model", type=Path, help="the enriched IFC, or a model.json")
    parser.add_argument("--open", nargs="*", default=[], metavar="NAME",
                        help="switches to open, by designation (S_2 ST_AB …)")
    parser.add_argument("--ids", type=Path, metavar="IDS",
                        help="check against this IDS; default: the one of the variant")
    parser.add_argument("--no-ids", action="store_true", help="skip the check")
    parser.add_argument("--report", type=Path, metavar="MD",
                        help="write the check result as Markdown there")
    parser.add_argument("--dump", type=Path, metavar="JSON",
                        help="write the model as ifcSimulation reads it (ifcSimulation-model/1)")
    parser.add_argument("--variant", type=Path, metavar="FOLDER",
                        help="variant folder with variant.yaml; default: the first under variants/")
    args = parser.parse_args(argv)

    if not args.model.exists():
        print(f"Datei nicht gefunden: {args.model}")
        return 1
    conv = Conventions.from_variant(resolve_variant(args.variant))
    print()
    try:
        if args.model.suffix.lower() == ".json":
            loaded = load_model_json(args.model)
        else:
            loaded = read_ifc(args.model, conv, with_geometry=False, progress=print)
            opened = adopt_default_state(loaded, args.model)
            if opened:
                print(f"Grundstellung aus model.json: offen sind {', '.join(opened)}")
    except Exception as exc:                          # noqa: BLE001
        print(f"{args.model.name} konnte nicht gelesen werden: {exc}")
        return 1

    # Zustand aufbauen: Grundstellung des Modells, dazu die mit --open genannten Schalter
    index = Index(loaded.model)
    state = default_state(loaded.model)
    for name in args.open:
        el = index.by_name.get(name)
        if el is None or not el.get("switchable"):
            print(f"Kein Schaltgerät mit der Bezeichnung {name}")
            return 1
        state[el["gid"]] = "open"
    sim = simulate(index, state)

    print(f"{index.name}: {len(index.model['elements'])} Bauteile, "
          f"{len(index.sectors)} Sektoren, {len(index.switchable())} Schaltgeräte")
    print()
    print("Schaltgeräte")
    for el in sorted(index.switchable(), key=lambda e: natural_key(e["name"])):
        position = "offen" if is_open(state, el["gid"]) else "geschlossen"
        print(f"  {el['name']:<12} {position:<12} {sim.element_state.get(el['gid'], '')}")
    print()
    print("Sektoren")
    for s in sorted(index.sectors, key=lambda g: natural_key(g["name"])):
        on = sim.sector_state.get(s["gid"]) == LIVE
        feeders = sorted(index.element_name(g) for g in switches_feeding(index, state, s["gid"]))
        tail = f"  haengt an {', '.join(feeders)}" if on and feeders else ""
        print(f"  {s['name']:<12} {'LIVE' if on else 'DEAD':<6}{tail}")
    stranded = islands(index)
    if stranded:
        print()
        print("Nie erreichbar, auch mit jedem Schalter zu: "
              + ", ".join(index.element_name(g) for g in stranded))
    for warning in loaded.warnings:
        print(f"  ! {warning}")

    if args.dump:
        args.dump.parent.mkdir(parents=True, exist_ok=True)
        args.dump.write_text(json.dumps(loaded.model, indent=2, ensure_ascii=False),
                             encoding="utf-8")
        print(f"-> {args.dump}")

    # IDS-Prüfung: nur mit IFC, weil sie die flachen Entities braucht
    ids_path = None if args.no_ids else (args.ids or conv.ids_path)
    if ids_path is None:
        return 0
    if not Path(ids_path).exists():
        print(f"IDS nicht gefunden: {ids_path}")
        return 1
    if loaded.entities is None:
        print()
        print("Die IDS-Prüfung braucht das IFC, ein model.json reicht nicht.")
        return 1
    ids = parse_ids(Path(ids_path).read_text(encoding="utf-8"), Path(ids_path).stem)
    result = run_ids(ids, loaded.entities)
    print()
    print(f"IDS {ids.title}: {result.passed} von {result.total} Regeln erfuellt"
          + (f", {result.failed} verletzt" if result.failed else "")
          + (f", {result.untested} ungeprueft" if result.untested else ""))
    for spec in result.specs:
        counts = "ungeprueft" if spec.status == "untested" else f"{spec.passed}/{spec.applicable}"
        print(f"  {MARK[spec.status]} {spec.name}  ({counts})")
        for bad in spec.failures[:5]:
            print(f"        {bad['name']}: {bad['reason']}")
        if len(spec.failures) > 5:
            print(f"        … {len(spec.failures) - 5} weitere")
    if args.report:
        args.report.parent.mkdir(parents=True, exist_ok=True)
        args.report.write_text(result_markdown(result, index.name), encoding="utf-8")
        print(f"-> {args.report}")
    return 2 if result.failed else 0
