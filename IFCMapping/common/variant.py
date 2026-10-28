"""
Variant — die Konventionen eines Anlagentyps, in einer Datei.

Eine Variante ist ein Ordner mit einer variant.yaml und den Dateien, die sie
nennt (mapping.csv, eine IDS).  Jeder Schritt liest seine Konventionen von
hier: wie die Layer der Zeichnung heissen, wie Bauteile benannt werden,
welche FDK-Objekttypen das Mapping anlegt, welche IDS die Prüfung verwendet.
Nichts über einen Anlagentyp ist anderswo fest verdrahtet.

    variant = load_variant("variants/schaltposten")
    variant.get("drawing", "layers", "switch")      # "Schalter"
    variant.file("mapping", "table")                # Pfad zu mapping.csv

Die Ordner unter variants/ sind die Vorgaben der Anlagentypen.  Eine Kopie
davon kann oben `based_on: <id>` sagen; dann wird jeder Schlüssel und jede
Datei, die sie nicht selbst trägt, aus dieser Vorgabe genommen.  Die
Anwendung legt eine solche Kopie in einem Projekt ab, wenn das Projekt seine
Konfiguration anpasst, und schreibt selbst nie in variants/.

Die Pakete dxfSchema, fdkMapping und ifcSimulation bauen sich je ein eigenes
kleines Konventionen-Objekt aus einer Variant (siehe ihre conventions.py)
und fallen auf eingebaute Vorgaben zurück, wenn sie ohne laufen.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    import yaml
except ImportError:                                  # pragma: no cover
    yaml = None

ROOT = Path(__file__).resolve().parents[1]
VARIANTS_DIR = ROOT / "variants"
VARIANT_FILE = "variant.yaml"
BASED_ON = "based_on"


def merged(base: Any, own: Any) -> Any:
    """own über base, dict für dict; alles andere wird ganz ersetzt."""
    if isinstance(base, dict) and isinstance(own, dict):
        out = dict(base)
        for key, value in own.items():
            out[key] = merged(base.get(key), value)
        return out
    return own


class Variant:
    """Eine gelesene Variante, allenfalls über einer Vorgabe (base)."""

    def __init__(self, folder: Path, data: dict, base: "Variant | None" = None) -> None:
        self.folder = Path(folder)
        self.data = data or {}
        self.base = base

    @property
    def id(self) -> str:
        """Die id der Variante: der Ordnername."""
        return self.folder.name

    @property
    def name(self) -> str:
        """Der Anzeigename aus variant.yaml, sonst der Ordnername."""
        return str(self.get("name") or self.folder.name)

    @property
    def description(self) -> str:
        """Die Beschreibung aus variant.yaml."""
        return str(self.get("description") or "")

    @property
    def based_on(self) -> str | None:
        """Die id der Vorgabe, auf der diese Kopie aufbaut, oder None."""
        value = self.data.get(BASED_ON)
        return str(value) if value else None

    def get(self, *keys: str, default: Any = None) -> Any:
        """Geht verschachtelte Schlüssel durch; fällt auf die Vorgabe zurück, dann auf default."""
        node: Any = self.data
        for key in keys:
            if not isinstance(node, dict) or key not in node:
                return self.base.get(*keys, default=default) if self.base else default
            node = node[key]
        return node

    def section(self, key: str) -> dict:
        """Ein Abschnitt der obersten Ebene, der der Vorgabe darunter."""
        own = self.data.get(key)
        own = own if isinstance(own, dict) else {}
        below = self.base.section(key) if self.base else {}
        return merged(below, own)

    def file(self, *keys: str) -> Path | None:
        """Eine in der YAML genannte Datei, relativ zum Variantenordner aufgelöst;
        fehlt sie dort, die Kopie der Vorgabe."""
        value = self.get(*keys)
        if not value:
            return None
        path = Path(str(value))
        if path.is_absolute():
            return path
        own = self.folder / path
        if own.exists() or self.base is None:
            return own
        below = self.base.file(*keys)
        return below if below is not None and below.exists() else own

    def effective(self) -> dict:
        """Was die Pakete sehen: jeder Abschnitt, der der Vorgabe darunter.  Name,
        Beschreibung und based_on bleiben weg; sie sagen, woher die Konfiguration
        kommt, nicht, was sie tut."""
        below = self.base.effective() if self.base else {}
        own = {k: v for k, v in self.data.items()
               if k not in ("name", "description", BASED_ON)}
        return merged(below, own)

    def files(self) -> dict[str, Path]:
        """Die Dateien, die diese Variante ausmachen: variant.yaml und was sie nennt,
        ohne das Referenzmaterial (den Katalog)."""
        out = {"variant": self.folder / VARIANT_FILE}
        for key, keys in (("table", ("mapping", "table")), ("ids", ("simulation", "ids"))):
            path = self.file(*keys)
            if path is not None:
                out[key] = path
        return out

    def __repr__(self) -> str:
        return f"Variant({self.id!r})"


def load_variant(path: Path | str, root: Path = VARIANTS_DIR) -> Variant:
    """path ist der Variantenordner oder seine variant.yaml.  Ein `based_on` in
    der Datei wird gegen root aufgelöst (vorgegeben variants/)."""
    path = Path(path)
    file = path / VARIANT_FILE if path.is_dir() else path
    if not file.exists():
        raise FileNotFoundError(f"Variante nicht gefunden: {file}")
    if yaml is None:
        raise RuntimeError("pyyaml fehlt.  Installieren mit:  pip install pyyaml")
    data = yaml.safe_load(file.read_text(encoding="utf-8")) or {}
    base = None
    base_id = str(data.get(BASED_ON) or "")
    base_folder = Path(root) / base_id
    if base_id and base_folder.resolve() != file.parent.resolve() \
            and (base_folder / VARIANT_FILE).exists():
        base = load_variant(base_folder, root)
    return Variant(file.parent, data, base)


def find_variants(root: Path = VARIANTS_DIR) -> list[Variant]:
    """Alle Varianten unter root, nach Ordnername sortiert."""
    out = []
    for folder in sorted(p for p in Path(root).glob("*") if p.is_dir()):
        if (folder / VARIANT_FILE).exists():
            out.append(load_variant(folder, root))
    return out


def default_variant() -> Variant | None:
    """Die erste Variante auf der Platte, oder None, wenn es keine gibt."""
    found = find_variants()
    return found[0] if found else None
