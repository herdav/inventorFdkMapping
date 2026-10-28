"""
Mit welcher Konfiguration ein Projekt läuft und wie sie den Besitzer wechselt.

Die Ordner unter variants/ sind die Vorgaben der Anlagentypen.  Die Anwendung
schreibt nie hinein.  Ein Projekt, das etwas anderes will, nimmt zuerst eine
Kopie (adopt): variant.yaml, mapping.csv und die IDS kommen nach
config/variant/, die YAML bekommt oben `based_on: <Vorgabe>`, und von da an
läuft das Projekt mit dieser Kopie.  Die Kopie wird auf der Seite
Konfiguration bearbeitet, mit jedem Stand gesichert und kann wieder
verworfen (zurück zur Vorgabe) oder als neue Vorgabe unter variants/
abgelegt werden, damit andere Projekte sie wählen können (publish).
"""

from __future__ import annotations

import re
import shutil
from datetime import datetime
from pathlib import Path

from app.project import Project
from common.variant import BASED_ON, VARIANT_FILE, VARIANTS_DIR, Variant, find_variants, load_variant

COPIED = (("mapping", "table"), ("simulation", "ids"))
ID_PATTERN = re.compile(r"^[a-z0-9][a-z0-9_-]*$")


def resolve_variant(project: Project) -> Variant:
    """Die geltende Konfiguration.  Liegt die Vorgabe, die das Projekt nennt, nicht
    auf der Platte, springt die erste vorhandene ein; der Aufrufer sagt es."""
    try:
        return project.load_variant()
    except FileNotFoundError:
        found = find_variants()
        if not found:
            raise
        return found[0]


def base_name(project: Project, variant: Variant) -> str:
    """Der Anzeigename der Vorgabe, aus der diese Konfiguration stammt."""
    if variant.base is not None:
        return variant.base.name
    return variant.name


def describe(project: Project, variant: Variant) -> str:
    """Eine Zeile für die Seitenleiste und die Startseite."""
    if project.has_own_variant:
        return f"eigene, aus {base_name(project, variant)}"
    return f"Vorgabe {variant.name}"


def adopt(project: Project) -> Variant:
    """Kopiert die Vorgabe ins Projekt.  Gibt die Kopie zurück; eine bestehende
    Kopie bleibt, wie sie ist."""
    if project.has_own_variant:
        return project.load_variant()
    base = load_variant(project.default_variant_dir)
    target = project.own_variant_dir
    target.mkdir(parents=True, exist_ok=True)
    for keys in COPIED:
        relative = base.get(*keys)
        source = base.file(*keys)
        if not relative or source is None or not source.exists() or Path(str(relative)).is_absolute():
            continue
        destination = target / str(relative)
        destination.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, destination)
    text = (base.folder / VARIANT_FILE).read_text(encoding="utf-8")
    text = re.sub(rf"^{BASED_ON}:.*\n?", "", text, flags=re.MULTILINE)
    stamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    header = (
        "# " + "─" * 77 + "\n"
        f"# Eigene Konfiguration des Projekts \"{project.name}\", übernommen am {stamp}\n"
        f"# von der Vorgabe \"{base.id}\" (variants/{base.id}/), die unverändert bleibt.\n"
        "# Was hier fehlt, gilt wie in der Vorgabe.\n"
        "# " + "─" * 77 + "\n"
        f"{BASED_ON}: {base.id}\n\n")
    (target / VARIANT_FILE).write_text(header + text, encoding="utf-8")
    project.touch()
    return load_variant(target)


def drop(project: Project) -> None:
    """Entfernt die Kopie des Projekts; die Vorgabe gilt wieder."""
    if project.own_variant_dir.exists():
        shutil.rmtree(project.own_variant_dir, ignore_errors=True)
    project.touch()


def check_new_id(new_id: str) -> str | None:
    """Eine deutsche Zeile, die sagt, was an einem Ordnernamen nicht stimmt, oder None."""
    if not ID_PATTERN.match(new_id):
        return "Der Ordnername braucht Kleinbuchstaben, Ziffern, - oder _ und beginnt mit einem Buchstaben oder einer Ziffer."
    if (VARIANTS_DIR / new_id).exists():
        return f"variants/{new_id}/ gibt es schon."
    return None


def publish(project: Project, new_id: str, name: str) -> Variant:
    """Legt die Kopie des Projekts als variants/<new_id>/ ab und stellt das
    Projekt auf diese Vorgabe um: Die Kopie ist weg, die neue Vorgabe gilt.
    Wirft ValueError, wenn der Name vergeben oder ungültig ist."""
    problem = check_new_id(new_id)
    if problem:
        raise ValueError(problem)
    if not project.has_own_variant:
        raise ValueError("Das Projekt hat keine eigene Konfiguration.")
    target = VARIANTS_DIR / new_id
    shutil.copytree(project.own_variant_dir, target)
    yaml_path = target / VARIANT_FILE
    text = yaml_path.read_text(encoding="utf-8")
    name = name.strip() or new_id
    if re.search(r"^name:", text, flags=re.MULTILINE):
        text = re.sub(r"^name:.*$", f"name: {name}", text, count=1, flags=re.MULTILINE)
    else:
        text = re.sub(rf"^({BASED_ON}:.*\n)", rf"\1name: {name}\n", text, count=1, flags=re.MULTILINE)
    yaml_path.write_text(text, encoding="utf-8")
    drop(project)
    project.variant = new_id
    project.touch()
    return load_variant(target)
