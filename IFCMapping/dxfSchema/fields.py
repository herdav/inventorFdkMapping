"""
Field — ein hergeleiteter Wert und woher er kommt.

    org      was die Zeichnung sagt; None, wenn sie nichts sagt
    edit     was jemand von Hand gesetzt hat; zählt nur, solange edited True ist
    assumed  org ist eine Vermutung, die das Skript treffen musste, keine Tatsache der Zeichnung
    note     eine Zeile, die sagt, warum org ist, was es ist
"""

from __future__ import annotations

from typing import Any


class Field:
    """Ein Wert mit Herkunft: aus der Zeichnung, angenommen oder von Hand gesetzt."""

    __slots__ = ("org", "edit", "edited", "assumed", "note")

    def __init__(self, org: Any = None, note: str = "",
                 assumed: bool = False) -> None:
        self.org = org
        self.edit = None
        self.edited = False
        self.assumed = assumed
        self.note = note

    def get(self, org_only: bool = False) -> Any:
        """Der geltende Wert: von Hand gesetzt, wenn bearbeitet, sonst der aus der Zeichnung."""
        if self.edited and not org_only:
            return self.edit
        return self.org

    @property
    def value(self) -> Any:
        """Der geltende Wert, wie get()."""
        return self.get()

    @property
    def source(self) -> str:
        """edit | org | assumed | missing"""
        if self.edited:
            return "edit"
        if self.org is None:
            return "missing"
        return "assumed" if self.assumed else "org"

    def set(self, value: Any) -> None:
        """Einen Wert zurück auf das zu setzen, was die Zeichnung sagt, ist gar keine
        Bearbeitung; eine Annahme zu bestätigen schon, sie macht aus der Vermutung
        einen Entscheid."""
        if value == self.org and not self.assumed:
            self.reset()
        else:
            self.edit = value
            self.edited = True

    def reset(self) -> None:
        """Verwirft die Bearbeitung; es gilt wieder die Zeichnung."""
        self.edit = None
        self.edited = False

    def as_json(self) -> dict:
        """Der Wert mit Herkunft und Hinweis, für schema.json."""
        out = {"value": self.value, "source": self.source}
        if self.edited:
            out["org"] = self.org
        if self.note:
            out["note"] = self.note
        return out
