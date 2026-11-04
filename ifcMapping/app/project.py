"""
Project: eine Anlage in einem Ordner.

    <projekt>/
      project.json        Name, Variante, Eingaben, die IDS von Schritt 3, Schrittstatus
      input/              die Zeichnung (DXF) und der Revit-Export (IFC)
      config/             alles, was dieses Projekt konfiguriert:
        edits.json          manuelle Setzungen von Schritt 1
        plant.yaml          von Schritt 1 geschrieben, in Schritt 2 von Hand ergänzt
        variant/            die eigene Kopie der Variante, nur wenn die
                            Konfiguration angepasst wurde (siehe app.config)
        ids/                IDS-Dateien, die Schritt 3 gewählt, geändert oder
                            geschrieben hat, nur wenn er das tat (siehe app.config.projectids)
      out/schema/         schema.json, schema.svg, bericht.md
      out/mapping/        <name>_fdk.ifc, model.json, bericht.md
      out/simulation/     szenario.json, pruefung.json, pruefbericht.md,
                          vorschau.png (das Bild der 3D-Ansicht auf der Startseite)
      history/            Stände, siehe history.py

Die in project.json genannte Variante ist die Vorgabe des Anlagentyps unter
variants/.  Solange config/variant/ existiert, läuft das Projekt stattdessen
mit dieser Kopie; die Vorgabe wird nie geschrieben.  Schritt 3 prüft gegen
die IDS dieser Konfiguration, ausser project.json nennt eine eigene des Projekts.

Ein Schritt ist «erledigt» (done), wenn er auf den Dateien abgeschlossen
wurde, die er festgehalten hat.  Er wird «veraltet» (stale), wenn sich eine
dieser Dateien danach geändert hat (plant.yaml nach dem Mapping bearbeitet,
mapping.csv geändert), wenn ein früherer Schritt veraltet ist (eine Änderung
weiter oben erreicht jeden Schritt darunter) oder wenn die Seite selbst es
sagt (das Modell wurde neu geladen, die Prüfung steht aus).  Er ist «offen»
(open), wenn seine eigene Ausgabe fehlt oder er nie lief.
"""

from __future__ import annotations

import hashlib
import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from common.variant import ROOT, VARIANT_FILE, VARIANTS_DIR, Variant, load_variant

PROJECTS_DIR = ROOT / "projects"
PROJECT_FILE = "project.json"

STEPS = ("schema", "mapping", "simulation")
STEP_TITLES = {"schema": "Schema aus DXF",
               "mapping": "FDK-Mapping",
               "simulation": "Simulation und Prüfung"}
STEP_SUBTITLES = {"schema": "Topologie aus der Zeichnung, Verknüpfungen setzen, plant.yaml",
                  "mapping": "IFC nach FDK anreichern, Ports, Sektoren, Baugruppe",
                  "simulation": "Schaltzustände im 3D-Modell, Prüfung gegen die IDS"}
STATUS_WORDS = {"open": "offen", "done": "erledigt", "stale": "veraltet"}

INPUT_DIR, CONFIG_DIR, OUT_DIR, HISTORY_DIR = "input", "config", "out", "history"
EDITS_FILE = "config/edits.json"
PLANT_FILE = "config/plant.yaml"
VARIANT_DIR = "config/variant"
IDS_DIR = "config/ids"
OUT_DIRS = {"schema": "out/schema", "mapping": "out/mapping", "simulation": "out/simulation"}
SCENARIO_FILE = "out/simulation/szenario.json"
CHECK_RESULT_FILE = "out/simulation/pruefung.json"
CHECK_REPORT_FILE = "out/simulation/pruefbericht.md"
PREVIEW_FILE = "out/simulation/vorschau.png"
PREVIEW_SIZE = (256, 160)     # Pixel des Vorschaubilds; die Startseite zeigt es halb so gross

# Von welchen Dateien der Variante das Ergebnis jedes Schritts abhängt.
VARIANT_FILES_OF = {"schema": ("variant",),
                    "mapping": ("variant", "table"),
                    "simulation": ("variant", "ids")}


def now() -> str:
    """Jetzt als ISO-Zeitstempel auf die Sekunde."""
    return datetime.now().isoformat(timespec="seconds")


def slug(text: str) -> str:
    """Ein Ordnername aus einem Text; leer ergibt «projekt»."""
    text = re.sub(r"[^\w\-]+", "-", text.strip(), flags=re.UNICODE).strip("-")
    return text or "projekt"


def file_hash(path: Path) -> str | None:
    """Ein kurzer Hash des Dateiinhalts; None, wenn es die Datei nicht gibt."""
    path = Path(path)
    if not path.is_file():
        return None
    return hashlib.sha1(path.read_bytes()).hexdigest()[:16]


@dataclass
class StepState:
    """Status eines Schritts mit Zeitpunkt, Zusammenfassung und Fingerabdruck der Dateien."""
    status: str = "open"                 # open | done | stale
    at: str | None = None
    summary: str = ""
    fingerprint: dict[str, str | None] = field(default_factory=dict)

    def as_json(self) -> dict:
        """Der Status als einfache Daten für project.json."""
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict | None) -> "StepState":
        """Das Gegenstück zu as_json; fehlende Felder bekommen Vorgaben."""
        data = data or {}
        return cls(status=data.get("status", "open"), at=data.get("at"),
                   summary=data.get("summary", ""),
                   fingerprint=dict(data.get("fingerprint") or {}))


class Project:
    """Ein Projekt: Ordner, Eingaben, Konfiguration und Status der drei Schritte."""

    def __init__(self, folder: Path, name: str, variant: str,
                 inputs: dict[str, str] | None = None,
                 steps: dict[str, StepState] | None = None,
                 created: str | None = None, modified: str | None = None,
                 current_step: str = "schema", ids: str | None = None) -> None:
        self.folder = Path(folder)
        self.name = name
        self.variant = variant
        self.inputs = dict(inputs or {})
        self.steps = {s: (steps or {}).get(s, StepState()) for s in STEPS}
        self.created = created or now()
        self.modified = modified or self.created
        self.current_step = current_step if current_step in STEPS else "schema"
        self.ids = ids or None               # die eigene IDS des Projekts für Schritt 3, relativ

    # ── Dateien ───────────────────────────────────────────────────────────────

    @property
    def file(self) -> Path:
        return self.folder / PROJECT_FILE

    def path(self, relative: str) -> Path:
        return self.folder / relative

    def input_path(self, kind: str) -> Path | None:
        """Der Pfad einer Eingabe ("dxf", "ifc"), oder None."""
        rel = self.inputs.get(kind)
        return self.folder / rel if rel else None

    def set_input(self, kind: str, source: Path | None, copy: bool = True) -> Path | None:
        """Registriert eine Eingabe; eine Datei ausserhalb des Projekts wird nach
        input/ kopiert, damit das Projekt in sich geschlossen bleibt."""
        if source is None:
            self.inputs.pop(kind, None)
            return None
        source = Path(source)
        try:
            inside = source.resolve().is_relative_to(self.folder.resolve())
        except AttributeError:                            # pragma: no cover
            inside = str(source.resolve()).startswith(str(self.folder.resolve()))
        if inside:
            target = source
        else:
            target = self.folder / INPUT_DIR / source.name
            if copy:
                target.parent.mkdir(parents=True, exist_ok=True)
                if not (target.exists() and target.samefile(source)):
                    shutil.copy2(source, target)
        self.inputs[kind] = target.resolve().relative_to(self.folder.resolve()).as_posix()
        return target

    @property
    def edits_path(self) -> Path:
        return self.path(EDITS_FILE)

    @property
    def plant_path(self) -> Path:
        return self.path(PLANT_FILE)

    def out_dir(self, step: str) -> Path:
        return self.path(OUT_DIRS[step])

    @property
    def history_dir(self) -> Path:
        return self.path(HISTORY_DIR)

    @property
    def enriched_ifc(self) -> Path | None:
        """Wohin Schritt 2 das angereicherte IFC schreibt; None ohne IFC-Eingabe."""
        ifc = self.input_path("ifc")
        if ifc is None:
            return None
        return self.out_dir("mapping") / f"{ifc.stem}_fdk.ifc"

    @property
    def model_json(self) -> Path:
        return self.out_dir("mapping") / "model.json"

    @property
    def scenario_path(self) -> Path:
        return self.path(SCENARIO_FILE)

    @property
    def check_result_path(self) -> Path:
        return self.path(CHECK_RESULT_FILE)

    @property
    def check_report_path(self) -> Path:
        return self.path(CHECK_REPORT_FILE)

    @property
    def preview_path(self) -> Path:
        """Das Vorschaubild für die Startseite; kein Schritt hängt davon ab."""
        return self.path(PREVIEW_FILE)

    # ── die Variante: die Vorgabe oder die eigene Kopie des Projekts ──────────

    @property
    def own_variant_dir(self) -> Path:
        return self.path(VARIANT_DIR)

    @property
    def has_own_variant(self) -> bool:
        """True, solange config/variant/ eine variant.yaml enthält."""
        return (self.own_variant_dir / VARIANT_FILE).exists()

    @property
    def default_variant_dir(self) -> Path:
        return VARIANTS_DIR / self.variant

    def variant_folder(self) -> Path:
        """Wo die geltende Konfiguration liegt."""
        return self.own_variant_dir if self.has_own_variant else self.default_variant_dir

    def load_variant(self) -> Variant:
        """Die geltende Konfiguration.  Wirft FileNotFoundError, wenn die Vorgabe, die
        das Projekt nennt, nicht unter variants/ liegt."""
        return load_variant(self.variant_folder())

    def variant_files(self) -> dict[str, Path]:
        """variant.yaml, mapping.csv und die geltende IDS, für die Fingerabdrücke.
        Eine Variante, die sich nicht lesen lässt, nennt trotzdem ihre YAML."""
        try:
            return self.load_variant().files()
        except (OSError, RuntimeError, ValueError):
            return {"variant": self.variant_folder() / VARIANT_FILE}

    # ── die IDS von Schritt 3: die der Konfiguration oder eine des Projekts ───

    @property
    def ids_dir(self) -> Path:
        return self.path(IDS_DIR)

    def ids_in_force(self) -> Path | None:
        """Die IDS, gegen die Schritt 3 prüft: die vom Projekt gewählte, sonst die,
        die die geltende Konfiguration nennt."""
        if self.ids:
            return self.path(self.ids)
        return self.variant_files().get("ids")

    # ── Status ────────────────────────────────────────────────────────────────

    def watched_files(self, step: str) -> dict[str, Path | None]:
        """Die Dateien, von denen das Ergebnis eines Schritts abhängt, für die Prüfung
        auf «veraltet»: seine Eingaben und die Teile der Variante, die er liest, mit
        der eigenen IDS des Projekts anstelle der IDS der Variante."""
        if step == "schema":
            own = {"dxf": self.input_path("dxf"), "edits": self.edits_path}
        elif step == "mapping":
            own = {"plant": self.plant_path, "ifc": self.input_path("ifc")}
        else:
            own = {"enriched": self.enriched_ifc}
        variant = self.variant_files()
        for key in VARIANT_FILES_OF[step]:
            own[key] = variant.get(key)
        if "ids" in own and self.ids:
            own["ids"] = self.path(self.ids)
        return own

    def variant_digest(self) -> str | None:
        """Ein Hash der geltenden Konfiguration, nicht ihrer Datei: Eine Kopie mit
        Kommentarkopf oder anderem Namen ist dieselbe Konfiguration."""
        try:
            data = self.load_variant().effective()
        except (OSError, RuntimeError, ValueError):
            return None
        text = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]

    def fingerprint(self, step: str) -> dict[str, str | None]:
        """Der Fingerabdruck eines Schritts: Hash jeder beobachteten Datei."""
        out = {}
        for key, path in self.watched_files(step).items():
            if key == "variant":
                out[key] = self.variant_digest()
            else:
                out[key] = file_hash(path) if path else None
        return out

    def complete_step(self, step: str, summary: str) -> None:
        """Setzt einen Schritt auf erledigt und hält den Fingerabdruck seiner Dateien fest."""
        self.steps[step] = StepState(status="done", at=now(), summary=summary,
                                     fingerprint=self.fingerprint(step))
        self.touch()

    def invalidate_step(self, step: str, summary: str | None = None) -> None:
        """Die Seite erklärt ihr Ergebnis für veraltet, obwohl sich keine Datei
        geändert hat (das Modell wurde neu geladen, die Prüfung steht aus).  Der
        Schritt bleibt veraltet, bis er wieder abgeschlossen wird."""
        state = self.steps[step]
        if state.status == "open":
            return
        state.status = "stale"
        state.fingerprint = {}
        if summary:
            state.summary = summary
        self.touch()

    def reset_step(self, step: str) -> None:
        """Setzt einen Schritt zurück auf offen."""
        self.steps[step] = StepState()
        self.touch()

    def produced_files(self, step: str) -> list[Path]:
        """Was ein abgeschlossener Schritt hinterlässt; fehlt es, ist der Schritt offen."""
        if step == "schema":
            return [self.plant_path]
        if step == "mapping":
            return [p for p in (self.enriched_ifc,) if p is not None]
        return [self.check_report_path]

    def refresh_status(self) -> None:
        """Setzt einen erledigten Schritt auf veraltet, wenn sich die Dateien geändert
        haben, auf denen er abgeschlossen wurde, oder ein früherer Schritt veraltet
        ist, und auf offen, wenn seine eigene Ausgabe fehlt."""
        upstream_fresh = True
        for step in STEPS:
            state = self.steps[step]
            if state.status != "open":
                if not all(p.exists() for p in self.produced_files(step)):
                    state.status = "open"
                else:
                    fresh = self.fingerprint(step)
                    state.status = "done" if fresh == state.fingerprint else "stale"
                    if state.status == "done" and not upstream_fresh:
                        state.status = "stale"
            upstream_fresh = upstream_fresh and state.status != "stale"

    def status_of(self, step: str) -> str:
        return self.steps[step].status

    def touch(self) -> None:
        """Merkt die Änderungszeit des Projekts."""
        self.modified = now()

    # ── Speichern ─────────────────────────────────────────────────────────────

    def as_json(self) -> dict:
        """Das Projekt als dict für project.json."""
        return {
            "name": self.name,
            "variant": self.variant,
            "created": self.created,
            "modified": self.modified,
            "current_step": self.current_step,
            "inputs": self.inputs,
            "ids": self.ids,
            "steps": {s: st.as_json() for s, st in self.steps.items()},
        }

    def save(self) -> None:
        """Schreibt project.json."""
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.as_json(), indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "Project":
        """Liest ein Projekt aus seinem Ordner und frischt den Schrittstatus auf."""
        folder = Path(folder)
        file = folder / PROJECT_FILE
        if not file.exists():
            raise FileNotFoundError(f"Kein Projekt: {file} fehlt")
        data = json.loads(file.read_text(encoding="utf-8"))
        project = cls(folder, data.get("name") or folder.name,
                      data.get("variant") or "schaltposten",
                      data.get("inputs") or {},
                      {s: StepState.from_json((data.get("steps") or {}).get(s)) for s in STEPS},
                      data.get("created"), data.get("modified"),
                      data.get("current_step", "schema"), data.get("ids"))
        project.refresh_status()
        return project

    @classmethod
    def create(cls, folder: Path, name: str, variant: str,
               dxf: Path | None = None, ifc: Path | None = None) -> "Project":
        """Legt ein neues Projekt mit seinen Ordnern an; die Eingaben werden nach input/ kopiert."""
        folder = Path(folder)
        if (folder / PROJECT_FILE).exists():
            raise FileExistsError(f"Im Ordner gibt es schon ein Projekt: {folder}")
        project = cls(folder, name, variant)
        for sub in (INPUT_DIR, CONFIG_DIR, OUT_DIR, HISTORY_DIR):
            (folder / sub).mkdir(parents=True, exist_ok=True)
        if dxf:
            project.set_input("dxf", dxf)
        if ifc:
            project.set_input("ifc", ifc)
        project.save()
        return project

    @staticmethod
    def is_project(folder: Path) -> bool:
        """True, wenn der Ordner eine project.json enthält."""
        return (Path(folder) / PROJECT_FILE).exists()


def find_projects(root: Path = PROJECTS_DIR) -> list[Path]:
    """Die Projektordner unter root, nach Name sortiert."""
    root = Path(root)
    if not root.exists():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and Project.is_project(p))
