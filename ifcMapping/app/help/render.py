"""
render — ein Dokument der Hilfe als HTML-Seite.

Der Text geht durch den Parser aus docs.py (CommonMark mit Tabellen, jede
Überschrift mit dem Anker, den GitHub ihr gibt).  Jeder Link und jedes Bild
wird auf ifcMapping/ als Basis umgeschrieben (docs.rooted), denn jede Seite
wird mit dieser Basis gezeigt; so ist auch ein Sprung an einen Anker im selben
Dokument ein Klick, den das Fenster sieht und in seinen Verlauf aufnimmt.  Das
Stylesheet steht in einem Element mit der id STYLE_ID, das ein Wechsel des
Themes ersetzt, ohne die Seite neu zu laden.
"""

from __future__ import annotations

from html import escape

from app.help import docs

STYLE_ID = "theme"


def body(text: str, document: str) -> str:
    """Der Markdown-Text eines Dokuments als HTML; Links und Bilder gelten von ifcMapping/ aus."""
    parser = docs.markdown()
    tokens = parser.parse(text)
    for token, attribute in docs.references(tokens):
        token.attrSet(attribute, docs.rooted(str(token.attrGet(attribute) or ""), document))
    return parser.renderer.render(tokens, parser.options, {})


def page(text: str, document: str, css: str) -> str:
    """Die ganze Seite: der Kopf mit dem Stylesheet css, darunter das Dokument."""
    return (f'<!doctype html>\n<html lang="de"><head><meta charset="utf-8">'
            f'<title>{escape(document)}</title><style id="{STYLE_ID}">{css}</style></head>\n'
            f'<body><article class="markdown-body">\n{body(text, document)}</article></body></html>\n')
