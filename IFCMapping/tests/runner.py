"""
Führt die Testsammlung aus und meldet jeden Test als eine JSON-Zeile auf
stdout, damit das Testfenster der App (und jedes Skript) mitlesen kann:

    {"event": "start", "id": "tests.test_project.StepStatus.test_x", "doc": "…"}
    {"event": "result", "id": "…", "status": "pass|fail|error|skip", "seconds": 0.01, "message": "…"}
    {"event": "done", "total": 48, "passed": 48, "failed": 0, "errors": 0, "skipped": 0, "seconds": 0.9}

    python -m tests.runner                                         # alles
    python -m tests.runner tests.test_project ifcSimulation.tests  # nur diese

Exit-Code 0, wenn alles bestanden hat, sonst 1.  Was die Tests selbst
ausgeben, landet ebenfalls auf stdout; ein Leser behält die Zeilen, die sich
als JSON-Objekt mit "event" lesen lassen, und übergeht den Rest.
"""

from __future__ import annotations

import json
import sys
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def humanise(test_id: str) -> str:
    """tests.test_project.StepStatus.test_fresh_project_is_open -> fresh project is open"""
    name = test_id.rsplit(".", 1)[-1]
    return name[5:].replace("_", " ") if name.startswith("test_") else name


class JsonResult(unittest.TestResult):
    """Ein unittest-Ergebnis, das jedes Ereignis sofort als JSON-Zeile schreibt."""

    def __init__(self, out) -> None:
        super().__init__()
        self.out = out
        self.started: dict[str, float] = {}
        self.passed = 0

    def emit(self, **data) -> None:
        """Schreibt ein Ereignis als JSON-Zeile und leert den Puffer sofort."""
        self.out.write(json.dumps(data, ensure_ascii=False) + "\n")
        self.out.flush()

    def startTest(self, test) -> None:                      # noqa: N802
        super().startTest(test)
        self.started[test.id()] = time.perf_counter()
        self.emit(event="start", id=test.id(), doc=test.shortDescription() or "",
                  name=humanise(test.id()))

    def _finish(self, test, status: str, message: str = "") -> None:
        """Meldet das Ergebnis eines Tests mit seiner Dauer."""
        seconds = time.perf_counter() - self.started.get(test.id(), time.perf_counter())
        self.emit(event="result", id=test.id(), status=status, seconds=round(seconds, 4),
                  message=message)

    def addSuccess(self, test) -> None:                     # noqa: N802
        super().addSuccess(test)
        self.passed += 1
        self._finish(test, "pass")

    def addFailure(self, test, err) -> None:                # noqa: N802
        super().addFailure(test, err)
        self._finish(test, "fail", self.failures[-1][1])

    def addError(self, test, err) -> None:                  # noqa: N802
        super().addError(test, err)
        self._finish(test, "error", self.errors[-1][1])

    def addSkip(self, test, reason: str) -> None:           # noqa: N802
        super().addSkip(test, reason)
        self._finish(test, "skip", reason)

    def addExpectedFailure(self, test, err) -> None:        # noqa: N802
        super().addExpectedFailure(test, err)
        self._finish(test, "pass", "erwarteter Fehlschlag")

    def addUnexpectedSuccess(self, test) -> None:           # noqa: N802
        super().addUnexpectedSuccess(test)
        self._finish(test, "fail", "unerwartet bestanden")


def load(names: list[str]) -> unittest.TestSuite:
    """Die Tests der genannten Module oder Ordner; ohne Namen alle unter IFCMapping."""
    loader = unittest.TestLoader()
    if not names:
        return loader.discover(str(ROOT), pattern="test_*.py", top_level_dir=str(ROOT))
    suite = unittest.TestSuite()
    for name in names:
        if name.endswith(".tests") or name.endswith("tests"):
            folder = ROOT.joinpath(*name.split("."))
            suite.addTests(loader.discover(str(folder), pattern="test_*.py", top_level_dir=str(ROOT)))
        else:
            suite.addTests(loader.loadTestsFromName(name))
    return suite


def main(argv: list[str] | None = None) -> int:
    """Führt die Tests aus und meldet am Ende die Zusammenfassung; 0, wenn alles bestand."""
    argv = list(sys.argv[1:] if argv is None else argv)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    suite = load(argv)
    result = JsonResult(sys.stdout)
    t0 = time.perf_counter()
    suite.run(result)
    result.emit(event="done", total=result.testsRun, passed=result.passed,
                failed=len(result.failures), errors=len(result.errors),
                skipped=len(result.skipped), seconds=round(time.perf_counter() - t0, 2))
    return 0 if result.wasSuccessful() else 1


if __name__ == "__main__":
    sys.exit(main())
