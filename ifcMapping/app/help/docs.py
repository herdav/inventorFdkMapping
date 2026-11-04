"""
docs — was die Hilfe zeigt: die Dokumente in ihrer Reihenfolge, ihre Kapitel,
die Anker der Überschriften und wohin ein Link führt; dazu CONTEXTS, das Ziel,
das F1 auf jeder Seite der App öffnet.

Ein Dokument heisst nach seinem Pfad relativ zu ifcMapping/, mit «/»
(«dxfSchema/README.md»); ein Ziel ist ein solcher Pfad, wahlweise mit #Anker.
Die Anker sind die, die GitHub einer Überschrift gibt (slug), so führen Links,
die für GitHub geschrieben sind, auch hier ans Ziel.

Den Parser (markdown) legt erst der erste Gebrauch an: Die App liest dieses
Modul beim Start, markdown-it lädt erst die Hilfe.
"""

from __future__ import annotations

import posixpath
import unicodedata
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from urllib.parse import unquote, urlsplit
from urllib.request import url2pathname

from common.variant import ROOT


@dataclass(frozen=True)
class Document:
    """Ein Dokument der Hilfe: der Pfad relativ zu ifcMapping/ und die Beschriftung im Baum."""

    path: str
    label: str


DOCUMENTS = (
    Document("README.md", "ifcMapping"),
    Document("OVERVIEW.md", "Überblick"),
    Document("dxfSchema/README.md", "Schritt 1: Schema aus DXF"),
    Document("fdkMapping/README.md", "Schritt 2: FDK-Mapping"),
    Document("ifcSimulation/README.md", "Schritt 3: Simulation und Prüfung"),
    Document("variants/README.md", "Varianten"),
    Document("ARCHITECTURE.md", "Architektur und Schnittstellen"),
)
PATHS = tuple(document.path for document in DOCUMENTS)
HOME = "README.md"
ARCHITECTURE = "ARCHITECTURE.md"

# F1: das Ziel zu jeder Seite der App.  Die Schlüssel sind die Startseite und was
# ProjectView.current_step() meldet, die drei Schritte und "config" (die Seite Konfiguration).
START = "start"
CONTEXTS = {
    START: "README.md",
    "schema": "dxfSchema/README.md",
    "mapping": "fdkMapping/README.md",
    "simulation": "ifcSimulation/README.md",
    "config": "variants/README.md",
}

# Was GitHub in einem Anker stehen lässt: Buchstaben samt Akzent (L, M), Ziffern, «_» (Pc)
WORD = ("Nd", "Nl", "Pc")


@dataclass(frozen=True)
class Heading:
    """Eine Überschrift: die Stufe (1 für #), der Text ohne Markdown, der Anker."""

    level: int
    title: str
    anchor: str


@dataclass(frozen=True)
class Target:
    """Wohin ein Link führt.  kind ist "document" (path wie in DOCUMENTS, dazu
    der Anker), "web" (path ist die Adresse, für den Browser des Systems) oder
    "file" (path ist absolut: eine Datei oder ein Ordner auf dem Rechner)."""

    kind: str
    path: str
    anchor: str = ""


# ── Anker ─────────────────────────────────────────────────────────────────────

def slug(text: str) -> str:
    """Der Anker, den GitHub einer Überschrift gibt: klein geschrieben, ohne Satz-
    und Sonderzeichen ausser Bindestrich und Unterstrich, jedes Leerzeichen ein
    Bindestrich; Umlaute und Ziffern bleiben.  Aus «3. Vertrag A: plant.yaml
    (dxfSchema → fdkMapping)» wird «3-vertrag-a-plantyaml-dxfschema--fdkmapping»."""
    kept = (c for c in text.lower()
            if c in "- " or unicodedata.category(c)[0] in "LM" or unicodedata.category(c) in WORD)
    return "".join(kept).replace(" ", "-")


class Slugs:
    """Die Anker eines Dokuments, der Reihe nach vergeben: Eine Überschrift, deren
    Anker es schon gibt, bekommt -1, die nächste gleiche -2, wie bei GitHub."""

    def __init__(self) -> None:
        self.seen: dict[str, int] = {}

    def __call__(self, text: str) -> str:
        base = anchor = slug(text)
        while anchor in self.seen:
            self.seen[base] += 1
            anchor = f"{base}-{self.seen[base]}"
        self.seen[anchor] = 0
        return anchor


# ── Markdown ──────────────────────────────────────────────────────────────────

@cache
def markdown():
    """Der Parser der Hilfe (markdown_it.MarkdownIt): CommonMark mit Tabellen und
    Durchstreichen wie auf GitHub, HTML in einem Dokument bleibt Text, und jede
    Überschrift trägt ihren Anker als id."""
    from markdown_it import MarkdownIt           # erst mit der Hilfe, nicht beim Start der App
    parser = MarkdownIt("commonmark", {"html": False}).enable(["table", "strikethrough"])
    parser.core.ruler.push("anchors", _anchors)
    return parser


def _anchors(state) -> None:
    """Regel des Parsers: setzt an jeder Überschrift die id, die GitHub ihr gäbe."""
    slugs = Slugs()
    for opening, inline in zip(state.tokens, state.tokens[1:]):
        if opening.type == "heading_open":
            opening.attrSet("id", slugs(_text(inline)))


def _text(inline) -> str:
    """Der Text einer Überschrift, wie ihn die Seite zeigt: Code als Text, ohne Auszeichnung."""
    parts = []
    for child in inline.children or ():
        if child.type in ("text", "code_inline"):
            parts.append(child.content)
        elif child.type in ("softbreak", "hardbreak"):
            parts.append("\n")
    return "".join(parts)


def read(path: str) -> str:
    """Der Markdown-Text eines Dokuments."""
    return (ROOT / path).read_text(encoding="utf-8")


def headings(text: str) -> list[Heading]:
    """Jede Überschrift eines Markdown-Texts, mit ihrem Anker."""
    tokens = markdown().parse(text)
    return [Heading(int(opening.tag[1]), " ".join(_text(inline).split()), opening.attrGet("id"))
            for opening, inline in zip(tokens, tokens[1:]) if opening.type == "heading_open"]


def chapters(path: str) -> list[Heading]:
    """Die Kapitel eines Dokuments für den Baum: die Überschriften ## und ###."""
    return [heading for heading in headings(read(path)) if heading.level in (2, 3)]


def references(tokens):
    """Jeder Link und jedes Bild unter den Tokens eines Texts, als (Token, Attribut
    mit dem Ziel): ("href" eines Links, "src" eines Bilds)."""
    for token in tokens:
        for child in token.children or ():
            if child.type == "link_open":
                yield child, "href"
            elif child.type == "image":
                yield child, "src"


# ── Links ─────────────────────────────────────────────────────────────────────

def rooted(href: str, document: str) -> str:
    """Ein Link aus document, umgeschrieben auf ifcMapping/, die Basis jeder Seite
    der Hilfe: «schaltposten/variant.yaml» aus variants/README.md wird
    «variants/schaltposten/variant.yaml», «#aufbau» wird «README.md#aufbau».
    Eine Adresse mit Schema (https:, mailto:) bleibt, wie sie ist."""
    parts = urlsplit(href)
    if parts.scheme or parts.netloc:
        return href
    path = posixpath.normpath(posixpath.join(posixpath.dirname(document), parts.path)) if parts.path else document
    return path + (f"#{parts.fragment}" if parts.fragment else "")


def target(href: str, document: str = "") -> Target:
    """Wohin ein Link aus document führt; ohne document gilt er von ifcMapping/
    aus, wie die Ziele von F1.  Versteht auch die file:-Adressen, die die Seite
    meldet, wenn auf einen Link geklickt wird."""
    parts = urlsplit(href)
    anchor = unquote(parts.fragment)
    if parts.scheme == "file":
        path = Path(url2pathname(parts.path))
    elif parts.scheme or parts.netloc:
        return Target("web", href)
    elif not parts.path:
        return Target("document", document, anchor)
    else:
        path = ROOT / posixpath.normpath(posixpath.join(posixpath.dirname(document), unquote(parts.path)))
    inside = _inside(path)
    if inside in PATHS:
        return Target("document", inside, anchor)
    return Target("file", str(path), anchor)


def _inside(path: Path) -> str | None:
    """Der Pfad relativ zu ifcMapping/, mit «/»; None, wenn er ausserhalb liegt."""
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return None
