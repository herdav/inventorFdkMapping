"""
MappingTableEditor: mapping.csv as a table, one row per Revit type, the
columns as fdkMapping reads them.  Rows can be added and removed; saving
checks that every row names its type and its IFC class, and its FDK
object type or, for an object outside the catalogue, at least the name
that becomes its ObjectType.  Read-only for a default variant.
"""

from __future__ import annotations

import csv
from pathlib import Path

from PySide6 import QtCore, QtWidgets

from common.theme import COLOURS
from fdkMapping.config import MAPPING_COLUMNS

DELIMITER = ";"
REQUIRED = ("revit_type", "ifc_class")
TITLES = {"revit_type": "Revit type", "fdk_id": "FDK-ID", "fdk_name": "FDK-Name",
          "ifc_class": "Entity", "ifc_type_class": "Type entity",
          "predefined_type": "PredefinedType", "role": "Rolle",
          "switchable": "schaltbar", "note": "Anmerkung"}
TIPS = {"revit_type": "Typname aus Revit, wie er im IFC-Export steht (Teil nach dem Doppelpunkt)",
        "fdk_id": "Objekttyp-ID des Fachdatenkatalogs, zum Beispiel OBJ_FS_158; leer für ein "
                  "Objekt ausserhalb des Katalogs (Sektorperimeter), der FDK-Name ist dann der ObjectType",
        "fdk_name": "Objekttypname laut FDK, ohne FDK-ID der ObjectType des Bauteils",
        "ifc_class": "Entity des Vorkommnisses in IFC4.3, zum Beispiel IfcSwitchingDevice",
        "ifc_type_class": "Type entity in IFC4.3, zum Beispiel IfcSwitchingDeviceType; leer lässt den Typ als Proxy",
        "predefined_type": "PredefinedType der Entity, leer für NOTDEFINED",
        "role": "structure, conductor, equipment oder perimeter",
        "switchable": "yes: das Bauteil ist ein Schaltgerät mit Stellung",
        "note": "frei"}
WIDTHS = {"revit_type": 130, "fdk_id": 100, "fdk_name": 160, "ifc_class": 170,
          "ifc_type_class": 190, "predefined_type": 190, "role": 90, "switchable": 80}


class MappingTableEditor(QtWidgets.QWidget):

    saved = QtCore.Signal(Path)

    def __init__(self) -> None:
        super().__init__()
        self.path: Path | None = None
        self._loaded: list[dict] = []
        self._read_only = False
        self._why = ""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(6)
        self.table = QtWidgets.QTableWidget(0, len(MAPPING_COLUMNS))
        self.table.setHorizontalHeaderLabels([TITLES[c] for c in MAPPING_COLUMNS])
        for i, column in enumerate(MAPPING_COLUMNS):
            item = self.table.horizontalHeaderItem(i)
            item.setToolTip(TIPS[column])
            if column in WIDTHS:
                self.table.setColumnWidth(i, WIDTHS[column])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.verticalHeader().setDefaultSectionSize(24)
        self.table.setAlternatingRowColors(True)
        self.table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.itemChanged.connect(lambda _: self._update_buttons())
        layout.addWidget(self.table, 1)
        row = QtWidgets.QHBoxLayout()
        self.state = QtWidgets.QLabel("")
        self.state.setObjectName("muted")
        self.state.setSizePolicy(QtWidgets.QSizePolicy.Policy.Ignored,
                                 QtWidgets.QSizePolicy.Policy.Preferred)
        row.addWidget(self.state, 1)
        self.add_button = QtWidgets.QPushButton("Zeile hinzufügen")
        self.add_button.setObjectName("small")
        self.add_button.clicked.connect(self.add_row)
        row.addWidget(self.add_button)
        self.remove_button = QtWidgets.QPushButton("Zeile entfernen")
        self.remove_button.setObjectName("small")
        self.remove_button.clicked.connect(self.remove_row)
        row.addWidget(self.remove_button)
        self.reload_button = QtWidgets.QPushButton("Neu laden")
        self.reload_button.setObjectName("small")
        self.reload_button.clicked.connect(self.reload)
        row.addWidget(self.reload_button)
        self.save_button = QtWidgets.QPushButton("mapping.csv speichern")
        self.save_button.setObjectName("small")
        self.save_button.clicked.connect(self.save)
        row.addWidget(self.save_button)
        layout.addLayout(row)
        self._update_buttons()

    # ── state ──────────────────────────────────────────────────────────────

    def rows(self) -> list[dict]:
        out = []
        for r in range(self.table.rowCount()):
            row = {}
            for c, column in enumerate(MAPPING_COLUMNS):
                item = self.table.item(r, c)
                row[column] = (item.text() if item else "").strip()
            out.append(row)
        return out

    @property
    def dirty(self) -> bool:
        return self.rows() != self._loaded

    @property
    def read_only(self) -> bool:
        return self._read_only

    def set_read_only(self, read_only: bool, why: str = "") -> None:
        self._read_only = read_only
        self._why = why
        trigger = (QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers if read_only
                   else QtWidgets.QAbstractItemView.EditTrigger.DoubleClicked
                   | QtWidgets.QAbstractItemView.EditTrigger.EditKeyPressed
                   | QtWidgets.QAbstractItemView.EditTrigger.AnyKeyPressed)
        self.table.setEditTriggers(trigger)
        for button in (self.add_button, self.remove_button, self.save_button):
            button.setVisible(not read_only)
        self._update_buttons()

    # ── files ──────────────────────────────────────────────────────────────

    def load(self, path: Path | None) -> None:
        self.path = Path(path) if path else None
        rows: list[dict] = []
        if self.path is not None and self.path.exists():
            with self.path.open(encoding="utf-8", newline="") as handle:
                for raw in csv.DictReader(handle, delimiter=DELIMITER):
                    rows.append({c: (raw.get(c) or "").strip() for c in MAPPING_COLUMNS})
        self._loaded = rows
        self._fill(rows)
        self._update_buttons()

    def reload(self) -> None:
        self.load(self.path)

    def _fill(self, rows: list[dict]) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        for row in rows:
            self._append(row)
        self.table.blockSignals(False)

    def _append(self, row: dict) -> None:
        r = self.table.rowCount()
        self.table.insertRow(r)
        for c, column in enumerate(MAPPING_COLUMNS):
            self.table.setItem(r, c, QtWidgets.QTableWidgetItem(row.get(column, "")))

    def add_row(self) -> None:
        self._append({c: "" for c in MAPPING_COLUMNS})
        self.table.setCurrentCell(self.table.rowCount() - 1, 0)
        self.table.editItem(self.table.item(self.table.rowCount() - 1, 0))
        self._update_buttons()

    def remove_row(self) -> None:
        current = self.table.currentRow()
        if current >= 0:
            self.table.removeRow(current)
            self._update_buttons()

    def problems(self) -> list[str]:
        """German lines about rows that cannot be saved."""
        out = []
        seen: set[str] = set()
        for i, row in enumerate(self.rows(), 1):
            for column in REQUIRED:
                if not row[column]:
                    out.append(f"Zeile {i}: {TITLES[column]} fehlt")
            if not row["fdk_id"] and not row["fdk_name"]:
                out.append(f"Zeile {i}: ohne FDK-ID braucht die Zeile einen FDK-Namen, "
                           f"er wird der ObjectType des Bauteils")
            if row["revit_type"] in seen:
                out.append(f"Zeile {i}: Revit-Typ „{row['revit_type']}“ kommt zweimal vor")
            seen.add(row["revit_type"])
            if row["ifc_class"] and not row["ifc_class"].startswith("Ifc"):
                out.append(f"Zeile {i}: „{row['ifc_class']}“ ist keine IFC entity, der Name beginnt nicht mit Ifc")
        return out

    def save(self) -> bool:
        if self.path is None or self._read_only:
            return False
        problems = self.problems()
        if problems:
            QtWidgets.QMessageBox.warning(self, "Nicht gespeichert", "\n".join(problems))
            return False
        rows = self.rows()
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self.path.open("w", encoding="utf-8", newline="") as handle:
            writer = csv.DictWriter(handle, fieldnames=list(MAPPING_COLUMNS),
                                    delimiter=DELIMITER, lineterminator="\n")
            writer.writeheader()
            writer.writerows(rows)
        self._loaded = rows
        self._update_buttons()
        self.saved.emit(self.path)
        return True

    def _update_buttons(self) -> None:
        has = self.path is not None
        self.save_button.setEnabled(has and self.dirty and not self._read_only)
        self.reload_button.setEnabled(has and self.path.exists())
        self.remove_button.setEnabled(self.table.rowCount() > 0)
        if not has:
            self.state.setText("")
            return
        self.state.setToolTip(str(self.path))
        if self._read_only:
            self.state.setText(self._why or f"{self.path.name}, schreibgeschützt")
            self.state.setStyleSheet(f"color: {COLOURS['muted']};")
        elif self.dirty:
            self.state.setText("Geändert, noch nicht gespeichert")
            self.state.setStyleSheet(f"color: {COLOURS['warn']};")
        else:
            self.state.setText(f"{self.path.name}, {self.table.rowCount()} Typen"
                               if self.path.exists() else f"{self.path.name} gibt es noch nicht")
            self.state.setStyleSheet(f"color: {COLOURS['muted']};")
