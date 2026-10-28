"""
TestsWindow: die Testsammlung, von Hand gestartet und beim Laufen zu sehen.
Eine Zeile pro Schicht (ein Testmodul) mit dem, was sie bewacht, eine Zeile
pro Test mit Ergebnis und Dauer; ein fehlgeschlagener Test zeigt seine
Meldung darunter.  Die Tests laufen in einem eigenen Prozess (tests/runner.py),
damit das Fenster bedienbar bleibt und nichts von der laufenden App in sie
hineinsickert.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.widgets import Header, StatusLabel
from common.theme import COLOURS
from common.variant import ROOT
from common.widgets import muted

# Was jede Schicht bewacht, in der Reihenfolge, in der das Fenster sie zeigt.
LAYERS = {
    "tests.test_contracts": (
        "Verträge zwischen den Paketen",
        "Die Dateien, die ein Paket schreibt und das nächste liest: plant.yaml, model.json, "
        "das angereicherte IFC (hier synthetisch gebaut), variant.yaml, und dass mapping.csv "
        "und die IDS einer Variante dieselben Klassen nennen. Bricht hier etwas, passt ein "
        "Schritt nicht mehr zum nächsten."),
    "tests.test_drawing": (
        "Schritt 1 an den Beispielzeichnungen",
        "Liest die Testzeichnungen aus tests/fixtures und vergleicht die abgeleitete plant.yaml "
        "mit dem erwarteten Stand: Einspeisung, Verbindungen, Sektoren, Schaltgeräte. Die zweite "
        "Zeichnung hat zwei Gerüste (zwei Sammelschienen, schräger Streckentrenner, Speisung "
        "als Abgang). Eine Änderung an der Extraktion, die das Ergebnis verschiebt, fällt hier auf."),
    "tests.test_interfaces": (
        "Schnittstellen der Panels",
        "Signale, Methoden und Parameter, über die die App die drei Panels anspricht, dazu die "
        "Conventions jedes Pakets und die gemeinsamen Module. Eine umbenannte Methode oder ein "
        "fehlendes Signal fällt hier auf, bevor die App es merkt."),
    "tests.test_project": (
        "Projekt und Konfiguration",
        "Der Schrittstatus (erledigt, veraltet, offen), die Kaskade nach unten, die "
        "Fingerabdrücke der Dateien, und die eigene Konfiguration eines Projekts: übernehmen, "
        "ändern, verwerfen, als Vorgabe ablegen."),
    "ifcSimulation.tests.test_simulate": (
        "Schaltsimulation",
        "Die Erreichbarkeit im Leistungsnetz am handgeschriebenen Zwilling der Anlage: "
        "Grundstellung, ein offener Abgang, der Streckentrenner, das Speisefeld, das "
        "Steuernetz, Inseln."),
    "tests.test_gui": (
        "Oberfläche",
        "Baut alle Panels, die Projektansicht, die Konfigurationsseite und die Startseite ohne "
        "Bildschirm auf, lädt ein Modell in Schritt 3, schaltet, prüft und speichert. Fängt "
        "Fehler, die erst beim Zusammenbau der Oberfläche entstehen."),
}
STATUS_WORD = {"pass": "bestanden", "fail": "fehlgeschlagen", "error": "Fehler",
               "skip": "übersprungen", "running": "läuft …", "pending": ""}
STATUS_COLOUR = {"pass": COLOURS["step"], "fail": COLOURS["error"], "error": COLOURS["error"],
                 "skip": COLOURS["warn"], "running": COLOURS["accent"], "pending": COLOURS["muted"]}
MODULE_ROLE = QtCore.Qt.ItemDataRole.UserRole
MESSAGE_ROLE = QtCore.Qt.ItemDataRole.UserRole + 1
DOC_ROLE = QtCore.Qt.ItemDataRole.UserRole + 2


def layer_of(test_id: str) -> str:
    """tests.test_project.StepStatus.test_x -> tests.test_project"""
    parts = test_id.split(".")
    for n in range(len(parts) - 1, 0, -1):
        candidate = ".".join(parts[:n])
        if candidate in LAYERS or parts[n - 1].startswith("test_"):
            return candidate
    return parts[0]


class TestsWindow(QtWidgets.QDialog):
    """Das Testfenster; startet tests.runner als Prozess und liest dessen JSON-Zeilen."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Tests")
        self.setModal(False)
        self.resize(1000, 760)
        self.process: QtCore.QProcess | None = None
        self._buffer = ""
        self._layers: dict[str, QtWidgets.QTreeWidgetItem] = {}
        self._tests: dict[str, QtWidgets.QTreeWidgetItem] = {}
        self._build()

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Kopf, Knöpfe mit Fortschritt, der Baum der Tests und der Detailbereich."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("Tests",
                                "Die Testsuite prüft, dass die Teile noch zusammenpassen, bevor die "
                                "App gestartet wird. Jede Schicht bewacht eine Naht; ein rotes "
                                "Ergebnis nennt die Stelle."))
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.run_all = QtWidgets.QPushButton("Alle Tests ausführen")
        self.run_all.setObjectName("run")
        self.run_all.clicked.connect(lambda: self.run())
        row.addWidget(self.run_all)
        self.run_layer = QtWidgets.QPushButton("Nur diese Schicht")
        self.run_layer.setToolTip("Führt die Schicht aus, in der die Auswahl liegt")
        self.run_layer.clicked.connect(self._run_selected)
        row.addWidget(self.run_layer)
        self.progress = QtWidgets.QProgressBar()
        self.progress.setRange(0, 0)
        self.progress.setTextVisible(False)
        self.progress.setFixedWidth(160)
        self.progress.hide()
        row.addWidget(self.progress)
        self.summary = StatusLabel("Noch nicht ausgeführt.")
        row.addWidget(self.summary, 1)
        layout.addLayout(row)

        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Vertical)
        self.tree = QtWidgets.QTreeWidget()
        self.tree.setHeaderLabels(["Test", "Ergebnis", "Dauer"])
        self.tree.setAlternatingRowColors(True)
        self.tree.setRootIsDecorated(True)
        header = self.tree.header()
        header.setStretchLastSection(False)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.ResizeMode.Stretch)
        self.tree.setColumnWidth(1, 150)
        self.tree.setColumnWidth(2, 80)
        self.tree.itemSelectionChanged.connect(self._show_selected)
        split.addWidget(self.tree)
        self.detail = QtWidgets.QPlainTextEdit()
        self.detail.setReadOnly(True)
        self.detail.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.detail.setPlaceholderText("Eine Schicht oder einen Test wählen, um mehr zu sehen.")
        split.addWidget(self.detail)
        split.setSizes([480, 200])
        layout.addWidget(split, 1)
        layout.addWidget(muted("Von Hand: python -m unittest discover im Ordner IFCMapping, oder "
                               "python -m tests.runner für dieselbe Ausgabe als JSON-Zeilen."))
        self._fill_layers()

    def _fill_layers(self) -> None:
        """Eine Zeile pro bekannter Schicht, noch ohne Tests."""
        self.tree.clear()
        self._layers.clear()
        self._tests.clear()
        for module, (title, description) in LAYERS.items():
            self._layer_item(module, title, description)

    def _layer_item(self, module: str, title: str | None = None,
                    description: str = "") -> QtWidgets.QTreeWidgetItem:
        """Die Zeile einer Schicht, beim ersten Mal angelegt."""
        if module in self._layers:
            return self._layers[module]
        title = title or module
        item = QtWidgets.QTreeWidgetItem([title, "", ""])
        item.setData(0, MODULE_ROLE, module)
        item.setData(0, MESSAGE_ROLE, f"{module}\n\n{description}".strip())
        item.setToolTip(0, module)
        font = item.font(0)
        font.setBold(True)
        item.setFont(0, font)
        item.setExpanded(True)
        self.tree.addTopLevelItem(item)
        self._layers[module] = item
        return item

    # ── Ausführen ─────────────────────────────────────────────────────────────

    def run(self, modules: list[str] | None = None) -> None:
        """Startet den Testlauf für alle oder die genannten Module."""
        if self.process is not None:
            return
        self._reset(modules)
        self.process = QtCore.QProcess(self)
        self.process.setWorkingDirectory(str(ROOT))
        self.process.setProcessChannelMode(QtCore.QProcess.ProcessChannelMode.SeparateChannels)
        self.process.readyReadStandardOutput.connect(self._read)
        self.process.finished.connect(self._finished)
        self._buffer = ""
        self.progress.show()
        self.run_all.setEnabled(False)
        self.run_layer.setEnabled(False)
        self.summary.set("Tests laufen …", "muted")
        self.process.start(sys.executable, ["-m", "tests.runner"] + list(modules or []))

    def _run_selected(self) -> None:
        """Führt die Schicht der gewählten Zeile aus."""
        items = self.tree.selectedItems()
        if not items:
            return
        item = items[0]
        module = item.data(0, MODULE_ROLE)
        if module is None and item.parent() is not None:
            module = item.parent().data(0, MODULE_ROLE)
        if module:
            self.run([module])

    def _reset(self, modules: list[str] | None) -> None:
        """Leert die Ergebnisse der Schichten, die gleich laufen."""
        for module, layer in self._layers.items():
            if modules and module not in modules:
                continue
            layer.takeChildren()
            layer.setText(1, "")
            layer.setForeground(1, QtGui.QColor(COLOURS["muted"]))
        self._tests = {}
        self.detail.clear()

    def _read(self) -> None:
        """Liest die Ausgabe des Prozesses zeilenweise und verarbeitet jede JSON-Zeile."""
        self._buffer += bytes(self.process.readAllStandardOutput()).decode("utf-8", "replace")
        while "\n" in self._buffer:
            line, self._buffer = self._buffer.split("\n", 1)
            line = line.strip()
            if not line.startswith("{"):
                continue
            try:
                data = json.loads(line)
            except ValueError:
                continue
            self._event(data)

    def _event(self, data: dict) -> None:
        """Ein Ereignis des Runners: start legt eine Zeile an, result füllt sie, done beendet."""
        event = data.get("event")
        if event == "start":
            layer = self._layer_item(layer_of(data["id"]))
            # der kurze Name in der Zeile; was der Test über sich sagt, wartet im
            # Detailbereich, bis die Zeile gewählt wird
            item = QtWidgets.QTreeWidgetItem([data.get("name") or data["id"],
                                              STATUS_WORD["running"], ""])
            item.setToolTip(0, data["id"])
            item.setData(0, DOC_ROLE, data.get("doc") or "")
            item.setForeground(1, QtGui.QColor(STATUS_COLOUR["running"]))
            layer.addChild(item)
            self._tests[data["id"]] = item
            self.tree.scrollToItem(item)
        elif event == "result":
            item = self._tests.get(data["id"])
            if item is None:
                return
            status = data.get("status", "error")
            item.setText(1, STATUS_WORD.get(status, status))
            item.setText(2, f"{data.get('seconds', 0):.2f} s")
            item.setForeground(1, QtGui.QColor(STATUS_COLOUR.get(status, COLOURS["muted"])))
            item.setData(0, MESSAGE_ROLE, data.get("message") or "")
            if status in ("fail", "error"):
                item.setForeground(0, QtGui.QColor(COLOURS["error"]))
                item.parent().setExpanded(True)
                if not self.tree.selectedItems():
                    item.setSelected(True)
            self._tally(item.parent())
        elif event == "done":
            self._done = data

    def _tally(self, layer: QtWidgets.QTreeWidgetItem | None) -> None:
        """Zählt die Ergebnisse einer Schicht in ihre Zeile."""
        if layer is None:
            return
        results = [layer.child(i).text(1) for i in range(layer.childCount())]
        bad = sum(1 for r in results if r in (STATUS_WORD["fail"], STATUS_WORD["error"]))
        good = sum(1 for r in results if r == STATUS_WORD["pass"])
        text = f"{good} von {len(results)} bestanden" + (f", {bad} rot" if bad else "")
        layer.setText(1, text)
        layer.setForeground(1, QtGui.QColor(COLOURS["error"] if bad else COLOURS["step"]))

    def _finished(self, code: int, _status) -> None:
        """Ende des Prozesses: Zusammenfassung oder Abbruchmeldung zeigen."""
        self._read()
        self.progress.hide()
        self.run_all.setEnabled(True)
        self.run_layer.setEnabled(True)
        done = getattr(self, "_done", None)
        if done is None:
            errors = bytes(self.process.readAllStandardError()).decode("utf-8", "replace").strip()
            self.summary.set("Der Testlauf ist abgebrochen." + (f" {errors[-300:]}" if errors else ""),
                             "error")
        else:
            bad = done["failed"] + done["errors"]
            text = (f"{done['total']} Tests in {done['seconds']} s: {done['passed']} bestanden"
                    + (f", {bad} rot" if bad else "")
                    + (f", {done['skipped']} übersprungen" if done["skipped"] else ""))
            self.summary.set(text, "error" if bad else "step")
        self._done = None
        self.process.deleteLater()
        self.process = None

    def _show_selected(self) -> None:
        """Zeigt Beschreibung und Meldung der gewählten Zeile im Detailbereich."""
        items = self.tree.selectedItems()
        if not items:
            self.detail.clear()
            return
        item = items[0]
        if item.parent() is None:
            self.detail.setPlainText(item.data(0, MESSAGE_ROLE) or "")
            return
        parts = [item.toolTip(0), item.data(0, DOC_ROLE) or "",
                 item.data(0, MESSAGE_ROLE) or ("bestanden, nichts zu berichten."
                                                if item.text(1) == STATUS_WORD["pass"] else "")]
        self.detail.setPlainText("\n\n".join(p for p in parts if p))

    def closeEvent(self, event: QtGui.QCloseEvent) -> None:     # noqa: N802
        """Beendet einen laufenden Testprozess beim Schliessen."""
        if self.process is not None:
            self.process.kill()
            self.process = None
        event.accept()


def find_layer(path: Path) -> str:
    """tests/test_project.py -> tests.test_project, für eine spätere Abkürzung."""
    return ".".join(path.with_suffix("").parts)
