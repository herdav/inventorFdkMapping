"""
Field — a derived value and where it comes from.

    org      what the drawing says; None when it says nothing
    edit     what somebody set by hand; counts only while edited is True
    assumed  org is a guess the script had to make, not a fact of the drawing
    note     one line saying why org is what it is
"""

from __future__ import annotations

from typing import Any


class Field:

    __slots__ = ("org", "edit", "edited", "assumed", "note")

    def __init__(self, org: Any = None, note: str = "",
                 assumed: bool = False) -> None:
        self.org = org
        self.edit = None
        self.edited = False
        self.assumed = assumed
        self.note = note

    def get(self, org_only: bool = False) -> Any:
        if self.edited and not org_only:
            return self.edit
        return self.org

    @property
    def value(self) -> Any:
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
        """Setting a fact back to what the drawing says is no edit at all;
        confirming an assumption is one, it turns the guess into a decision."""
        if value == self.org and not self.assumed:
            self.reset()
        else:
            self.edit = value
            self.edited = True

    def reset(self) -> None:
        self.edit = None
        self.edited = False

    def as_json(self) -> dict:
        out = {"value": self.value, "source": self.source}
        if self.edited:
            out["org"] = self.org
        if self.note:
            out["note"] = self.note
        return out
