"""
MappingWorker: führt ein Mapping in einem QThread aus und leitet jede
Meldung des Berichts weiter, sobald sie entsteht.
"""

from __future__ import annotations

import traceback
from pathlib import Path

from PySide6 import QtCore

from common.report import Report
from fdkMapping.conventions import Conventions
from fdkMapping.pipeline import MappingResult, run_mapping


class MappingWorker(QtCore.QObject):
    """Das Mapping als QObject für einen eigenen Thread; meldet message, finished, failed."""

    message = QtCore.Signal(str, str)                # Stufe, Text
    finished = QtCore.Signal(object)                 # MappingResult
    failed = QtCore.Signal(str)

    def __init__(self, input_path: Path, mapping_path: Path, plant_path: Path,
                 out_dir: Path, dry_run: bool, conv: Conventions) -> None:
        super().__init__()
        self.input_path = input_path
        self.mapping_path = mapping_path
        self.plant_path = plant_path
        self.out_dir = out_dir
        self.dry_run = dry_run
        self.conv = conv

    @QtCore.Slot()
    def run(self) -> None:
        """Führt das Mapping aus; eine Ausnahme kommt als Traceback über failed."""
        try:
            report = Report(sink=self.message.emit)
            result: MappingResult = run_mapping(
                self.input_path, self.mapping_path, self.plant_path,
                self.out_dir, self.dry_run, report, self.conv)
            self.finished.emit(result)
        except Exception:                            # noqa: BLE001
            self.failed.emit(traceback.format_exc())


class WorkerHandle:
    """Besitzt Thread und Worker, damit ein Fenster nur ein Attribut braucht."""

    def __init__(self, parent: QtCore.QObject, worker: MappingWorker) -> None:
        self.thread = QtCore.QThread(parent)
        self.worker = worker
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)

    def start(self) -> None:
        """Startet den Thread und damit das Mapping."""
        self.thread.start()

    def stop(self) -> None:
        """Beendet den Thread und wartet, bis er fertig ist."""
        self.thread.quit()
        self.thread.wait()
