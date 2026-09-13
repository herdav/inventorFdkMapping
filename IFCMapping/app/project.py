"""
Project: one plant in one folder.

    <project>/
      project.json        name, variant, inputs, the IDS of step 3, step status
      input/              the drawing (DXF) and the Revit export (IFC)
      config/             everything that configures this project:
        edits.json          manual settings of step 1
        plant.yaml          written by step 1, hand-edited in step 2
        variant/            the project's own copy of the variant, only when
                            the configuration was adapted (see app.config)
        ids/                IDS files step 3 chose, changed or wrote, only
                            when it did (see app.config.projectids)
      out/schema/         schema.json, schema.svg, bericht.md
      out/mapping/        <name>_fdk.ifc, model.json, bericht.md
      out/simulation/     szenario.json, pruefung.json, pruefbericht.md
      history/            snapshots, see history.py

The variant named in project.json is the default of the plant type under
variants/.  While config/variant/ exists, the project runs on that copy
instead; the default is never written.  Step 3 checks against the IDS of
that configuration unless project.json names one of the project's own.

A step is "done" when it was completed on the files it recorded.  It turns
"stale" when one of those files changed afterwards (plant.yaml edited after
the mapping ran, mapping.csv changed), when an earlier step turned stale (a
change upstream reaches every step below it), or when the page itself says
so (the model was reloaded and the check is pending).  It is "open" when
its own output is gone or it never ran.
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

# Which files of the variant each step's result depends on.
VARIANT_FILES_OF = {"schema": ("variant",),
                    "mapping": ("variant", "table"),
                    "simulation": ("variant", "ids")}


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def slug(text: str) -> str:
    text = re.sub(r"[^\w\-]+", "-", text.strip(), flags=re.UNICODE).strip("-")
    return text or "projekt"


def file_hash(path: Path) -> str | None:
    path = Path(path)
    if not path.is_file():
        return None
    return hashlib.sha1(path.read_bytes()).hexdigest()[:16]


@dataclass
class StepState:
    status: str = "open"                 # open | done | stale
    at: str | None = None
    summary: str = ""
    fingerprint: dict[str, str | None] = field(default_factory=dict)

    def as_json(self) -> dict:
        return asdict(self)

    @classmethod
    def from_json(cls, data: dict | None) -> "StepState":
        data = data or {}
        return cls(status=data.get("status", "open"), at=data.get("at"),
                   summary=data.get("summary", ""),
                   fingerprint=dict(data.get("fingerprint") or {}))


class Project:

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
        self.ids = ids or None               # the project's own IDS for step 3, relative

    # ── files ──────────────────────────────────────────────────────────────

    @property
    def file(self) -> Path:
        return self.folder / PROJECT_FILE

    def path(self, relative: str) -> Path:
        return self.folder / relative

    def input_path(self, kind: str) -> Path | None:
        rel = self.inputs.get(kind)
        return self.folder / rel if rel else None

    def set_input(self, kind: str, source: Path | None, copy: bool = True) -> Path | None:
        """Registers an input; a file outside the project is copied into
        input/ so the project stays self-contained."""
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

    # ── the variant: the default, or the project's own copy ────────────────

    @property
    def own_variant_dir(self) -> Path:
        return self.path(VARIANT_DIR)

    @property
    def has_own_variant(self) -> bool:
        return (self.own_variant_dir / VARIANT_FILE).exists()

    @property
    def default_variant_dir(self) -> Path:
        return VARIANTS_DIR / self.variant

    def variant_folder(self) -> Path:
        """Where the configuration in force lives."""
        return self.own_variant_dir if self.has_own_variant else self.default_variant_dir

    def load_variant(self) -> Variant:
        """The configuration in force.  Raises FileNotFoundError when the
        default the project names is not under variants/."""
        return load_variant(self.variant_folder())

    def variant_files(self) -> dict[str, Path]:
        """variant.yaml, mapping.csv and the IDS in force, for the
        fingerprints.  A variant that cannot be read still names its yaml."""
        try:
            return self.load_variant().files()
        except (OSError, RuntimeError, ValueError):
            return {"variant": self.variant_folder() / VARIANT_FILE}

    # ── the IDS of step 3: the configuration's, or one of the project ──────

    @property
    def ids_dir(self) -> Path:
        return self.path(IDS_DIR)

    def ids_in_force(self) -> Path | None:
        """The IDS step 3 checks against: the one the project chose, else
        the one the configuration in force names."""
        if self.ids:
            return self.path(self.ids)
        return self.variant_files().get("ids")

    # ── status ─────────────────────────────────────────────────────────────

    def watched_files(self, step: str) -> dict[str, Path | None]:
        """The files a step's result depends on, for the staleness check:
        its inputs and the parts of the variant it reads, with the
        project's own IDS in place of the variant's."""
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
        """A hash of the configuration in force, not of its file: a copy
        with a comment header or another name is the same configuration."""
        try:
            data = self.load_variant().effective()
        except (OSError, RuntimeError, ValueError):
            return None
        text = json.dumps(data, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha1(text.encode("utf-8")).hexdigest()[:16]

    def fingerprint(self, step: str) -> dict[str, str | None]:
        out = {}
        for key, path in self.watched_files(step).items():
            if key == "variant":
                out[key] = self.variant_digest()
            else:
                out[key] = file_hash(path) if path else None
        return out

    def complete_step(self, step: str, summary: str) -> None:
        self.steps[step] = StepState(status="done", at=now(), summary=summary,
                                     fingerprint=self.fingerprint(step))
        self.touch()

    def invalidate_step(self, step: str, summary: str | None = None) -> None:
        """The page declares its result outdated although no file changed
        (the model was reloaded, the check is pending).  The step stays
        stale until it completes again."""
        state = self.steps[step]
        if state.status == "open":
            return
        state.status = "stale"
        state.fingerprint = {}
        if summary:
            state.summary = summary
        self.touch()

    def reset_step(self, step: str) -> None:
        self.steps[step] = StepState()
        self.touch()

    def produced_files(self, step: str) -> list[Path]:
        """What a completed step leaves behind; gone means the step is open."""
        if step == "schema":
            return [self.plant_path]
        if step == "mapping":
            return [p for p in (self.enriched_ifc,) if p is not None]
        return [self.check_report_path]

    def refresh_status(self) -> None:
        """Marks a done step stale when the files it was completed on
        changed or an earlier step is stale, and open when its own output
        is gone."""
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
        self.modified = now()

    # ── persistence ────────────────────────────────────────────────────────

    def as_json(self) -> dict:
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
        self.folder.mkdir(parents=True, exist_ok=True)
        self.file.write_text(json.dumps(self.as_json(), indent=2, ensure_ascii=False) + "\n",
                             encoding="utf-8")

    @classmethod
    def load(cls, folder: Path) -> "Project":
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
        return (Path(folder) / PROJECT_FILE).exists()


def find_projects(root: Path = PROJECTS_DIR) -> list[Path]:
    root = Path(root)
    if not root.exists():
        return []
    return sorted(p for p in root.iterdir() if p.is_dir() and Project.is_project(p))
