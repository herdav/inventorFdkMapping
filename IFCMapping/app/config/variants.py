"""
Which configuration a project runs on, and how it changes hands.

The folders under variants/ are the defaults of the plant types.  The
application never writes into them.  A project that wants something
different first takes a copy (adopt): variant.yaml, mapping.csv and the
IDS go to config/variant/, the yaml gets `based_on: <default>` at its
top, and from then on the project runs on that copy.  The copy is edited
in the Konfiguration page, stored with every snapshot, and can be dropped
again (back to the default) or laid down as a new default under
variants/ for other projects to pick (publish).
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
    """The configuration in force.  When the default the project names is
    not on disk, the first one there stands in; the caller says so."""
    try:
        return project.load_variant()
    except FileNotFoundError:
        found = find_variants()
        if not found:
            raise
        return found[0]


def base_name(project: Project, variant: Variant) -> str:
    """The display name of the default this configuration comes from."""
    if variant.base is not None:
        return variant.base.name
    return variant.name


def describe(project: Project, variant: Variant) -> str:
    """One line for the sidebar and the start page."""
    if project.has_own_variant:
        return f"eigene, aus {base_name(project, variant)}"
    return f"Vorgabe {variant.name}"


def adopt(project: Project) -> Variant:
    """Copies the default into the project.  Returns the copy; an existing
    copy is left as it is."""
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
    """Removes the project's copy; the default is in force again."""
    if project.own_variant_dir.exists():
        shutil.rmtree(project.own_variant_dir, ignore_errors=True)
    project.touch()


def check_new_id(new_id: str) -> str | None:
    """A German line saying what is wrong with a folder name, or None."""
    if not ID_PATTERN.match(new_id):
        return "Der Ordnername braucht Kleinbuchstaben, Ziffern, - oder _ und beginnt mit einem Buchstaben oder einer Ziffer."
    if (VARIANTS_DIR / new_id).exists():
        return f"variants/{new_id}/ gibt es schon."
    return None


def publish(project: Project, new_id: str, name: str) -> Variant:
    """Lays the project's copy down as variants/<new_id>/ and puts the
    project onto that default: the copy is gone, the new default is in
    force.  Raises ValueError when the name is taken or malformed."""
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
