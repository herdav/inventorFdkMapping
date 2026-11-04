"""
render — ein Dokument der Hilfe als HTML-Seite.

Der Text geht durch den Parser aus docs.py (CommonMark mit Tabellen, jede
Überschrift mit dem Anker, den GitHub ihr gibt).  Jeder Link und jedes Bild
wird auf ifcMapping/ als Basis umgeschrieben (docs.rooted), denn jede Seite
wird mit dieser Basis gezeigt; so ist auch ein Sprung an einen Anker im selben
Dokument ein Klick, den das Fenster sieht und in seinen Verlauf aufnimmt.  Im
Code des Texts steht jedes Wort mit Bindestrich für sich (Klasse style.WHOLE):
Umbrochen wird an den Leerzeichen, nicht nach «--» in «--plant».  Das
Stylesheet steht in einem Element mit der id STYLE_ID, das ein Wechsel des
Themes ersetzt, ohne die Seite neu zu laden.
"""

from __future__ import annotations

from html import escape

from markdown_it.common.utils import escapeHtml
from markdown_it.renderer import RendererHTML

from app.help import docs
from app.help.style import WHOLE

STYLE_ID = "theme"


class Renderer(RendererHTML):
    """Schreibt HTML wie markdown-it, nur Code im Text nicht: Dort steht jedes Wort
    mit Bindestrich in einem Element der Klasse WHOLE, das das Stylesheet nicht
    umbrechen lässt.  Kopiert man den Text, bleibt er, wie er im Dokument steht."""

    def code_inline(self, tokens, idx, options, env) -> str:
        words = (f'<span class="{WHOLE}">{word}</span>' if "-" in word else word
                 for word in escapeHtml(tokens[idx].content).split(" "))
        return f"<code{self.renderAttrs(tokens[idx])}>{' '.join(words)}</code>"


RENDERER = Renderer()


def body(text: str, document: str) -> str:
    """Der Markdown-Text eines Dokuments als HTML; Links und Bilder gelten von ifcMapping/ aus."""
    parser = docs.markdown()
    tokens = parser.parse(text)
    for token, attribute in docs.references(tokens):
        token.attrSet(attribute, docs.rooted(str(token.attrGet(attribute) or ""), document))
    return RENDERER.render(tokens, parser.options, {})


def page(text: str, document: str, css: str) -> str:
    """Die ganze Seite: der Kopf mit dem Stylesheet css, darunter das Dokument."""
    return (f'<!doctype html>\n<html lang="de"><head><meta charset="utf-8">'
            f'<title>{escape(document)}</title><style id="{STYLE_ID}">{css}</style></head>\n'
            f'<body><article class="markdown-body">\n{body(text, document)}</article></body></html>\n')
