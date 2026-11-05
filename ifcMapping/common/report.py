"""
Report — was ein Lauf getan hat und, wichtiger, was er nicht tun konnte.

Jeder Schritt der Kette schreibt in einen solchen Report.  Meldungen gehen,
sobald sie entstehen, an eine Senke (die Konsole druckt sie, ein Fenster
leitet sie in seinen Berichtsbereich) und werden in Listen behalten, damit am
Ende ein Markdown-Bericht geschrieben werden kann.  Der Wortlaut ist bewusst
deutsch: Der Bericht geht ans Ingenieurbüro.  Stufen:

    info    einfacher Text, nicht behalten
    step    etwas wurde getan
    note    etwas wurde hergeleitet oder angenommen und sollte bekannt sein
    warn    etwas fehlt oder ist zweifelhaft, der Lauf geht weiter
    error   etwas ist falsch, das Ergebnis ist unvollständig
"""

from __future__ import annotations

from typing import Callable

PREFIX = {"step": "  ", "note": "  . ", "warn": "  ! ", "error": "  x ",
          "info": ""}

Sink = Callable[[str, str], None]


def print_sink(level: str, text: str) -> None:
    """Die Senke der Kommandozeile: druckt mit einem Präfix je Stufe."""
    print(f"{PREFIX.get(level, '')}{text}")


def silent_sink(level: str, text: str) -> None:
    """Eine Senke, die nichts ausgibt (Meldungen werden nur gesammelt)."""
    pass


class Report:
    """Sammelt die Meldungen eines Laufs nach Stufe und reicht jede an die Senke weiter."""

    def __init__(self, sink: Sink | None = None) -> None:
        self.steps: list[str] = []
        self.notes: list[str] = []
        self.warnings: list[str] = []
        self.errors: list[str] = []
        self.sink: Sink = sink or print_sink

    def info(self, text: str) -> None:
        self.sink("info", text)

    def step(self, text: str) -> None:
        self.steps.append(text)
        self.sink("step", text)

    def note(self, text: str) -> None:
        self.notes.append(text)
        self.sink("note", text)

    def warn(self, text: str) -> None:
        self.warnings.append(text)
        self.sink("warn", text)

    def error(self, text: str) -> None:
        self.errors.append(text)
        self.sink("error", text)

    @property
    def ok(self) -> bool:
        """True, solange kein Fehler gemeldet wurde."""
        return not self.errors

    def summary(self) -> str:
        """Eine deutsche Zeile für eine Statusleiste."""
        warnings = f"{len(self.warnings)} {'Warnung' if len(self.warnings) == 1 else 'Warnungen'}"
        if self.errors:
            return f"{len(self.errors)} Fehler, {warnings}"
        if self.warnings:
            return f"{warnings}, keine Fehler"
        return "Ohne Befund durchgelaufen"

    def as_markdown(self, title: str, source: str,
                    clean_line: str = "Keine Warnungen.") -> str:
        """Der Bericht als Markdown: je ein Abschnitt pro Stufe, die etwas enthält."""
        lines = [f"# {title}", "", f"Quelle: `{source}`", ""]
        for heading, entries in (("Durchgeführt", self.steps),
                                 ("Hinweise", self.notes),
                                 ("Warnungen", self.warnings),
                                 ("Fehler", self.errors)):
            if not entries:
                continue
            lines += [f"## {heading}", ""]
            lines += [f"- {entry}" for entry in entries]
            lines += [""]
        if not self.warnings and not self.errors:
            lines += [clean_line, ""]
        return "\n".join(lines)
