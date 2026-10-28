"""
Variant — the conventions of one plant type, kept in one file.

A variant is a folder with a variant.yaml and the files it names
(mapping.csv, an IDS).  Every step reads its conventions from here: what
the drawing layers are called, how components are named, which FDK object
types the mapping creates, which IDS the check uses.  Nothing about a plant
type is hard-wired anywhere else.

    variant = load_variant("variants/schaltposten")
    variant.get("drawing", "layers", "switch")      # "Schalter"
    variant.file("mapping", "table")                # Path to mapping.csv

The folders under variants/ are the defaults of the plant types.  A copy
of one may say `based_on: <id>` at its top; then every key and every file
it does not carry itself is taken from that default.  The application
keeps such a copy inside a project when the project adapts its
configuration, and never writes into variants/ itself.

The packages dxfSchema, fdkMapping and ifcSimulation each build their own small
conventions object from a Variant (see their conventions.py) and fall back
to built-in defaults when they run without one.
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
    """own over base, dict by dict; anything else is replaced whole."""
    if isinstance(base, dict) and isinstance(own, dict):
        out = dict(base)
        for key, value in own.items():
            out[key] = merged(base.get(key), value)
        return out
    return own


class Variant:

    def __init__(self, folder: Path, data: dict, base: "Variant | None" = None) -> None:
        self.folder = Path(folder)
        self.data = data or {}
        self.base = base

    @property
    def id(self) -> str:
        return self.folder.name

    @property
    def name(self) -> str:
        return str(self.get("name") or self.folder.name)

    @property
    def description(self) -> str:
        return str(self.get("description") or "")

    @property
    def based_on(self) -> str | None:
        value = self.data.get(BASED_ON)
        return str(value) if value else None

    def get(self, *keys: str, default: Any = None) -> Any:
        """Walks nested keys; falls back to the base variant, then default."""
        node: Any = self.data
        for key in keys:
            if not isinstance(node, dict) or key not in node:
                return self.base.get(*keys, default=default) if self.base else default
            node = node[key]
        return node

    def section(self, key: str) -> dict:
        """A top-level section, the base variant's one underneath."""
        own = self.data.get(key)
        own = own if isinstance(own, dict) else {}
        below = self.base.section(key) if self.base else {}
        return merged(below, own)

    def file(self, *keys: str) -> Path | None:
        """A file named in the yaml, resolved relative to the variant
        folder; when it is not there, the base variant's copy."""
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
        """What the packages see: every section, the base variant's
        underneath.  Name, description and based_on are left out; they
        say where the configuration comes from, not what it does."""
        below = self.base.effective() if self.base else {}
        own = {k: v for k, v in self.data.items()
               if k not in ("name", "description", BASED_ON)}
        return merged(below, own)

    def files(self) -> dict[str, Path]:
        """The files that make up this variant: variant.yaml and what it
        names, without the reference material (the catalogue)."""
        out = {"variant": self.folder / VARIANT_FILE}
        for key, keys in (("table", ("mapping", "table")), ("ids", ("simulation", "ids"))):
            path = self.file(*keys)
            if path is not None:
                out[key] = path
        return out

    def __repr__(self) -> str:
        return f"Variant({self.id!r})"


def load_variant(path: Path | str, root: Path = VARIANTS_DIR) -> Variant:
    """path is the variant folder or its variant.yaml.  A `based_on` in the
    file is resolved against root (variants/ by default)."""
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
    out = []
    for folder in sorted(p for p in Path(root).glob("*") if p.is_dir()):
        if (folder / VARIANT_FILE).exists():
            out.append(load_variant(folder, root))
    return out


def default_variant() -> Variant | None:
    """The first variant on disk, or None when there is none."""
    found = find_variants()
    return found[0] if found else None
