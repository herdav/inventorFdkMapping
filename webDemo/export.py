"""Exportiert die Projekte von ifcMapping für die Web-Demo.

Liest jedes Projekt unter ifcMapping/projects/ so, wie die App es liest, und
schreibt pro Projekt eine Datei site/data/<id>.js.  Dazu kommt site/data/index.js
mit der Liste der Projekte und der Konfiguration.  Die Dateien sind JavaScript,
damit die Seite auch per Doppelklick (file://) läuft.

    python webDemo/export.py            (aus dem Repo-Wurzelordner)
"""
from __future__ import annotations

import base64
import json
import os
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
APP = ROOT.parent / "ifcMapping"
SITE = ROOT / "site"
DATA = SITE / "data"
sys.path.insert(0, str(APP))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import numpy as np  # noqa: E402

from app.flowtexts import DETAILS, KIND_WORDS  # noqa: E402
from app.project import Project  # noqa: E402
from ifcSimulation.conventions import Conventions  # noqa: E402
from ifcSimulation.ids import describe_facet, ifc_spelling, parse_ids, result_to_json, run_ids  # noqa: E402
from ifcSimulation.ifc import read_ifc  # noqa: E402
from ifcSimulation.lenses import PALETTES, Context, type_key  # noqa: E402
from ifcSimulation.model import Index  # noqa: E402
from ifcSimulation.modeljson import adopt_default_state  # noqa: E402
from ifcSimulation.simulate import simulate  # noqa: E402
from ifcSimulation.gui.dialogs import documentation  # noqa: E402

import scrape  # noqa: E402


def text_of(path: Path | None) -> str | None:
    """Der Inhalt einer Textdatei; None, wenn es sie nicht gibt."""
    if path is None or not Path(path).is_file():
        return None
    return Path(path).read_text(encoding="utf-8", errors="replace")


def markdown_html(text: str | None) -> str | None:
    """Ein Bericht in Markdown als HTML, mit dem Parser der Hilfe."""
    from app.help.docs import markdown
    return markdown().render(text) if text else None


def js_file(path: Path, call: str, payload) -> None:
    """Schreibt payload als Aufruf einer Funktion der Seite in eine .js-Datei."""
    path.parent.mkdir(parents=True, exist_ok=True)
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    path.write_text(f"{call}({body});\n", encoding="utf-8")


# ── Konfiguration ─────────────────────────────────────────────────────────────

def ids_rules(ids) -> dict:
    """Die IDS so, wie der Regeldialog sie zeigt: jede Regel mit ihren Facets in Worten."""
    schema = ids.schema

    def facet_entry(entry, with_cardinality: bool) -> dict:
        facet = entry.facet
        d = describe_facet(facet)
        values = []
        pattern = d["type"] == "pattern"
        entities = facet.kind == "entity" and not pattern
        for value in d["values"]:
            shown = ifc_spelling(value, schema) if entities else value
            values.append({"text": shown, "mono": pattern,
                           "link": documentation(shown, schema) if entities else None})
        predefined = None
        if facet.kind == "entity" and facet.predefined_type is not None:
            predefined = {"values": list(facet.predefined_type.values),
                          "wanted": facet.predefined_type.wanted}
        return {"subject": d["subject"], "type": d["type"], "constraint": d["constraint"],
                "values": values, "predefined": predefined,
                "cardinality": entry.cardinality if with_cardinality else None,
                "instructions": ifc_spelling(entry.instructions, schema) if entry.instructions else None}

    def occurrence(spec) -> str | None:
        parts = []
        if spec.min_occurs > 0:
            parts.append(f"mindestens {spec.min_occurs}")
        if spec.max_occurs != "unbounded":
            parts.append(f"höchstens {spec.max_occurs}")
        return "Anzahl: " + ", ".join(parts) if parts else None

    return {
        "title": ifc_spelling(ids.title, schema),
        "description": ifc_spelling(ids.description or "", schema),
        "meta": [[k, v] for k, v in (("Version", ids.version), ("Datum", ids.date),
                                     ("Autor", ids.author), ("Zweck", ids.purpose),
                                     ("Meilenstein", ids.milestone),
                                     ("IFC", ", ".join(ids.ifc_versions) if ids.ifc_versions else None),
                                     ("Regeln", str(len(ids.specs)))) if v],
        "schema": schema,
        "specs": [{"name": ifc_spelling(s.name, schema),
                   "description": ifc_spelling(s.description, schema) if s.description else None,
                   "instructions": ifc_spelling(s.instructions, schema) if s.instructions else None,
                   "occurrence": occurrence(s),
                   "applicability": [facet_entry(e, False) for e in s.applicability],
                   "requirements": [facet_entry(e, True) for e in s.requirements]}
                  for s in ids.specs],
    }


# ── Schritt 3 ─────────────────────────────────────────────────────────────────

def node_json(node) -> dict:
    """Ein Knoten des Strukturbaums als kleines dict."""
    out = {"g": node.gid, "n": node.name, "l": node.label, "k": node.kind}
    if node.children:
        out["c"] = [node_json(c) for c in node.children]
    return out


def mesh_b64(mesh) -> str:
    """Die Eckpunkte eines Netzes als Float32 in base64 (drei pro Dreieck)."""
    data = np.round(np.asarray(mesh.positions, dtype=np.float64), 4).astype("<f4")
    return base64.b64encode(data.tobytes()).decode("ascii")


def simulation_data(project: Project, variant) -> dict | None:
    """Was Schritt 3 zeigt: Modell, Netze, Struktur, Sektorfarben, IDS und Ergebnis."""
    ifc = project.enriched_ifc
    if ifc is None or not Path(ifc).is_file():
        return None
    conv = Conventions.from_variant(variant)
    loaded = read_ifc(Path(ifc), conv)
    opened = adopt_default_state(loaded, Path(ifc))
    model = loaded.model
    index = Index(model)
    state = dict(model.get("defaultState") or {})
    ctx = Context(index, state, simulate(index, state), conv)
    sector_of = {}
    for el in model.get("elements", []):
        s = ctx.sector_of(el["gid"])
        if s is not None:
            sector_of[el["gid"]] = s["gid"]
    counts: dict[str, int] = {}
    names: dict[str, str] = {}
    for e in model.get("elements", []):
        key = type_key(e)
        if key:
            counts[key] = counts.get(key, 0) + 1
            names.setdefault(key, e.get("type") or key)

    ids_path = project.ids_in_force()
    ids = parse_ids(text_of(ids_path), Path(ids_path).stem) if ids_path else None
    result = run_ids(ids, loaded.entities) if ids is not None else None
    return {
        "file": Path(ifc).name,
        "modelName": index.name,
        "schema": (model.get("model") or {}).get("ifcSchema"),
        "model": model,
        "opened": opened,
        "geometry": {gid: mesh_b64(m) for gid, m in loaded.geometry.items()},
        "structure": [node_json(n) for n in loaded.structure],
        "sectorOf": sector_of,
        "types": ctx.types(),
        "typeNames": names,
        "typeCounts": counts,
        "colours": {"live": conv.colour_live, "dead": conv.colour_dead,
                    "outside": conv.colour_outside},
        "warnings": loaded.warnings,
        "ids": {"file": Path(ids_path).name if ids_path else None,
                "own": bool(project.ids),
                "rules": ids_rules(ids) if ids is not None else None},
        "result": result_to_json(result) if result is not None else None,
    }


# ── Projekt ───────────────────────────────────────────────────────────────────

def project_data(folder: Path) -> dict:
    """Alles, was die Demo über ein Projekt zeigt."""
    project = Project.load(folder)
    variant = project.load_variant()
    out_dir = {step: folder / sub for step, sub in
               (("schema", "out/schema"), ("mapping", "out/mapping"), ("simulation", "out/simulation"))}
    data = {
        "id": folder.name,
        "name": project.name,
        "variant": project.variant,
        "variantName": variant.name,
        "ownVariant": project.has_own_variant,
        "created": project.created,
        "modified": project.modified,
        "currentStep": project.current_step,
        "inputs": dict(project.inputs),
        "steps": {s: {"status": project.status_of(s), "at": st.at, "summary": st.summary}
                  for s, st in project.steps.items()},
        "files": {
            "plantYaml": text_of(project.plant_path),
            "editsJson": text_of(project.edits_path),
            "schemaReport": text_of(out_dir["schema"] / "bericht.md"),
            "mappingReport": text_of(out_dir["mapping"] / "bericht.md"),
            "modelJson": text_of(out_dir["mapping"] / "model.json"),
            "checkReport": text_of(out_dir["simulation"] / "pruefbericht.md"),
        },
    }
    data["reports"] = {key: markdown_html(data["files"][key])
                       for key in ("schemaReport", "mappingReport", "checkReport")}
    data["simulation"] = simulation_data(project, variant)
    data.update(scrape.project_pages(folder))
    return data


def preview(folder: Path) -> str | None:
    """Kopiert das Vorschaubild der Startseite; gibt seinen Pfad in der Seite zurück."""
    png = folder / "out/simulation/vorschau.png"
    if not png.is_file():
        return None
    target = DATA / "previews" / f"{folder.name}.png"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(png, target)
    return f"data/previews/{folder.name}.png"


def main() -> int:
    projects_dir = APP / "projects"
    folders = sorted((p for p in projects_dir.iterdir() if (p / "project.json").is_file()),
                     key=lambda p: (p.name.split("_")[0], p.name))
    # Nur die Dateien löschen: OneDrive hält leere Ordner gern fest
    for old in DATA.rglob("*") if DATA.exists() else ():
        if old.is_file():
            old.unlink()
    entries = []
    for folder in folders:
        print("export", folder.name)
        data = project_data(folder)
        js_file(DATA / "projects" / f"{folder.name}.js", "DEMO.project", data)
        entries.append({"id": data["id"], "name": data["name"], "variantName": data["variantName"],
                        "ownVariant": data["ownVariant"], "steps": data["steps"],
                        "preview": preview(folder)})
    js_file(DATA / "index.js", "DEMO.index", {
        "projects": entries,
        "palettes": {k: {"name": v[0], "colours": v[1]} for k, v in PALETTES.items()},
        "help": scrape.help_documents(),
        "flow": {"kinds": KIND_WORDS, "details": DETAILS},
    })
    print(len(entries), "Projekte exportiert nach", DATA)
    return 0


if __name__ == "__main__":
    sys.exit(main())
