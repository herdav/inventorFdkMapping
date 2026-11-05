"""
ModelJsonView: die model.json, die das Mapping geschrieben hat, roh wie auf
der Festplatte, und ihre Verdrahtung als Graph (common.graphview.GraphView):
Adjazenzliste und Adjazenzmatrix, der Bauteile oder der Ports, pro Netz.  Neu
gelesen, wenn sich die Datei geändert hat und der Reiter gezeigt wird, oder
mit «Neu lesen».
"""

from __future__ import annotations

import json
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from common.graphview import GraphView
from common.widgets import PAGE_MARGINS
from fdkMapping.adjacency import edges_of
from fdkMapping.gui.modeltree import stamp

INTRO = ("Das Ergebnis des letzten Laufs (kein Probelauf): der Graph aus Bauteilen, Ports und "
         "Verbindungen, den Schritt 3 liest. Der Reiter „Modell (IFC-Eingang)“ "
         "zeigt dagegen das IFC aus Revit, wie es vor dem Mapping ankommt.")
BASIS = ("Grundlage sind die Verbindungen in connections[] der model.json. Auf der Ebene der Bauteile "
         "verbindet eine Kante zwei Bauteile, deren Ports verbunden sind. Der Weg durch ein Bauteil "
         "hindurch, etwa von in nach out eines geschlossenen Schalters, ist keine Verbindung und "
         "erscheint nicht. Im Steuernetz speist der Schalterschrank den Antrieb.")


class ModelJsonView(QtWidgets.QWidget):
    """Der Reiter «model.json (Ergebnis)»: roh und als Graph."""

    def __init__(self) -> None:
        super().__init__()
        self.path: Path | None = None
        self.model: dict | None = None
        self._shown: tuple | None = None
        self._build()

    def _build(self) -> None:
        """Hinweis, Pfadzeile mit «Neu lesen» und die Reiter Roh und Graph."""
        column = QtWidgets.QVBoxLayout(self)
        column.setContentsMargins(*PAGE_MARGINS)
        column.setSpacing(6)
        intro = QtWidgets.QLabel(INTRO)
        intro.setObjectName("muted")
        intro.setWordWrap(True)
        column.addWidget(intro)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.where = QtWidgets.QLabel("")
        self.where.setObjectName("muted")
        self.where.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                 QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.where, 1)
        reload = QtWidgets.QPushButton("Neu lesen")
        reload.setObjectName("small")
        reload.clicked.connect(self.refresh)
        row.addWidget(reload)
        column.addLayout(row)

        self.tabs = QtWidgets.QTabWidget()
        self.raw = QtWidgets.QPlainTextEdit()
        self.raw.setReadOnly(True)
        self.raw.setFont(QtGui.QFontDatabase.systemFont(QtGui.QFontDatabase.SystemFont.FixedFont))
        self.raw.setLineWrapMode(QtWidgets.QPlainTextEdit.LineWrapMode.NoWrap)
        self.raw.setPlaceholderText("Noch keine model.json. Ein Lauf auf „Schreiben“ schreibt sie.")
        self.tabs.addTab(self.raw, "Roh")
        self.graph = GraphView(BASIS)
        self.tabs.addTab(self.graph, "Graph")
        column.addWidget(self.tabs, 1)

    def set_path(self, path: Path | None) -> None:
        """Wo die model.json erwartet wird; sofort gelesen, wenn der Reiter sichtbar
        ist, sonst beim nächsten Zeigen."""
        self.path = Path(path) if path else None
        if self.isVisible():
            self.refresh()

    def showEvent(self, event: QtGui.QShowEvent) -> None:      # noqa: N802
        """Liest neu, wenn sich die Datei seit dem letzten Zeigen geändert hat."""
        super().showEvent(event)
        if self._shown != stamp(self.path):
            QtCore.QTimer.singleShot(0, self.refresh)

    def refresh(self) -> bool:
        """Liest die Datei neu.  False, wenn es keine lesbare model.json gibt."""
        self._shown = stamp(self.path)
        self.model = None
        if self.path is None or not self.path.is_file():
            self.where.setText("Kein Ausgabeordner gewählt." if self.path is None else
                               f"{self.path.name} gibt es noch nicht; ein Lauf auf „Schreiben“ schreibt sie.")
            self.raw.setPlainText("")
            self.graph.set_edges(None)
            return False
        text = self.path.read_text(encoding="utf-8")
        self.raw.setPlainText(text)
        try:
            self.model = json.loads(text)
        except ValueError as exc:
            self.where.setText(f"{self.path.name} ist kein gültiges JSON: {exc}")
            self.graph.set_edges(None)
            return False
        m = self.model
        self.where.setText(f"{self.path}   ({len(m.get('elements', []))} Bauteile, "
                           f"{len(m.get('ports', []))} Ports, {len(m.get('connections', []))} Verbindungen)")
        self.where.setToolTip(str(self.path))
        self.graph.set_edges(edges_of(m))
        return True
