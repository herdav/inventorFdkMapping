"""
Report — what a run did and, more importantly, what it could not do.

Every step of the chain writes into one of these.  Messages are streamed to a
sink as they happen (the console prints them, a window forwards them to its
log pane) and kept in lists so that a Markdown report can be written at the
end.  The wording is German on purpose: the report goes to the engineering
office.  Levels:

    info    plain text, not kept
    step    something was done
    note    something was derived or assumed and should be known
    warn    something is missing or doubtful, the run continues
    error   something is wrong, the result is incomplete
"""

from __future__ import annotations

from typing import Callable

PREFIX = {"step": "  ", "note": "  . ", "warn": "  ! ", "error": "  x ",
          "info": ""}

Sink = Callable[[str, str], None]


def print_sink(level: str, text: str) -> None:
    print(f"{PREFIX.get(level, '')}{text}")


def silent_sink(level: str, text: str) -> None:
    pass


class Report:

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
        return not self.errors

    def summary(self) -> str:
        """One German line for a status bar."""
        if self.errors:
            return f"{len(self.errors)} Fehler, {len(self.warnings)} Warnungen"
        if self.warnings:
            return f"{len(self.warnings)} Warnungen, keine Fehler"
        return "Ohne Befund durchgelaufen"

    def as_markdown(self, title: str, source: str,
                    clean_line: str = "Keine Warnungen.") -> str:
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
