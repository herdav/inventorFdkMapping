"""
ConfigPage: alles, was das Projekt konfiguriert, an einem Ort.  Oben, welche
Konfiguration gilt, die Vorgabe der Variante oder die eigene Kopie des
Projekts, und die Knöpfe, die zwischen beiden wechseln.  Darunter ein Reiter
pro Datei: variant.yaml, mapping.csv, die IDS und die beiden Projektdateien
edits.json und plant.yaml.  Eine Vorgabe wird gezeigt, aber nie geschrieben.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtWidgets

from app.config import variants
from app.dialogs import PublishVariantDialog
from app.steps import StepContext
from app.widgets import Header, StatusLabel
from app.config.table import MappingTableEditor
from common.editor import TextFileEditor, json_validator, yaml_validator
from common.theme import COLOURS
from common.widgets import muted, open_path
from ifcSimulation.gui.dialogs import IdsRulesDialog
from ifcSimulation.gui.idseditor import ids_validator
from ifcSimulation.ids import parse_ids

LOCKED = "Vorgabe, schreibgeschützt. Zum Anpassen oben „Im Projekt anpassen“."


class ConfigPage(QtWidgets.QWidget):
    """Die Seite Konfiguration eines Projekts."""

    changed = QtCore.Signal()          # die geltende Konfiguration hat sich geändert
    go = QtCore.Signal(str)            # zu einem Schritt wechseln

    def __init__(self, ctx: StepContext) -> None:
        super().__init__()
        self.ctx = ctx
        self._build()

    @property
    def project(self):
        """Das Projekt dieser Seite."""
        return self.ctx.project

    # ── Aufbau ────────────────────────────────────────────────────────────────

    def _build(self) -> None:
        """Kopf, Karte mit der geltenden Konfiguration und den Knöpfen, darunter die Reiter."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(18, 14, 18, 12)
        layout.setSpacing(10)
        layout.addWidget(Header("Konfiguration",
                                "Die Variante ist der Anlagentyp: Layer der Zeichnung, Bezeichnungen "
                                "und Ports, FDK-Objekttypen, Property Sets, die IDS. Ihre Vorgabe "
                                "unter variants/ bleibt, wie sie ist; angepasst wird eine Kopie im Projekt."))

        card = QtWidgets.QFrame()
        card.setObjectName("card")
        column = QtWidgets.QVBoxLayout(card)
        column.setContentsMargins(14, 12, 14, 12)
        column.setSpacing(6)
        self.source_title = QtWidgets.QLabel("")
        self.source_title.setStyleSheet("font-size: 15px; font-weight: 600;")
        column.addWidget(self.source_title)
        self.source_text = muted("")
        column.addWidget(self.source_text)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(8)
        self.adopt_button = QtWidgets.QPushButton("Im Projekt anpassen")
        self.adopt_button.setObjectName("run")
        self.adopt_button.setToolTip("Kopiert variant.yaml, mapping.csv und die IDS nach config/variant/. "
                                     "Das Projekt läuft dann auf der Kopie, die Vorgabe bleibt unverändert.")
        self.adopt_button.clicked.connect(self._adopt)
        row.addWidget(self.adopt_button)
        self.drop_button = QtWidgets.QPushButton("Zurück zur Vorgabe")
        self.drop_button.setToolTip("Löscht die Kopie im Projekt, die Vorgabe gilt wieder")
        self.drop_button.clicked.connect(self._drop)
        row.addWidget(self.drop_button)
        self.publish_button = QtWidgets.QPushButton("Als neue Vorgabe ablegen …")
        self.publish_button.setToolTip("Legt die Kopie als neuen Ordner unter variants/ ab, für weitere "
                                       "Projekte. Dieses Projekt wechselt auf die neue Vorgabe.")
        self.publish_button.clicked.connect(self._publish)
        row.addWidget(self.publish_button)
        row.addStretch(1)
        self.folder_button = QtWidgets.QPushButton("Ordner öffnen")
        self.folder_button.setObjectName("small")
        self.folder_button.clicked.connect(lambda: open_path(self, self.project.variant_folder()))
        row.addWidget(self.folder_button)
        column.addLayout(row)
        layout.addWidget(card)

        self.tabs = QtWidgets.QTabWidget()
        self.variant_editor = TextFileEditor(yaml_validator, save_text="variant.yaml speichern")
        self.variant_editor.saved.connect(lambda _: self.changed.emit())
        self.tabs.addTab(self.variant_editor, "variant.yaml")
        self.table = MappingTableEditor()
        self.table.saved.connect(lambda _: self.changed.emit())
        self.tabs.addTab(self.table, "mapping.csv")
        self.tabs.addTab(self._ids_tab(), "IDS")
        self.tabs.addTab(self._project_tab(), "Projektdateien")
        layout.addWidget(self.tabs, 1)

        bottom = QtWidgets.QHBoxLayout()
        self.status = StatusLabel("")
        bottom.addWidget(self.status, 1)
        layout.addLayout(bottom)

    def _ids_tab(self) -> QtWidgets.QWidget:
        """Der Reiter IDS: Hinweiszeile, Knopf «Regeln anzeigen» und der Editor."""
        box = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(box)
        column.setContentsMargins(0, 8, 0, 0)
        column.setSpacing(6)
        row = QtWidgets.QHBoxLayout()
        self.ids_label = muted("")
        row.addWidget(self.ids_label, 1)
        rules_button = QtWidgets.QPushButton("Regeln anzeigen …")
        rules_button.setObjectName("small")
        rules_button.setToolTip("Die Regeln der IDS, wie Schritt 3 sie liest")
        rules_button.clicked.connect(self._show_rules)
        row.addWidget(rules_button)
        column.addLayout(row)
        self.ids_editor = TextFileEditor(ids_validator, save_text="IDS speichern")
        self.ids_editor.saved.connect(lambda _: self.changed.emit())
        column.addWidget(self.ids_editor, 1)
        return box

    def _project_tab(self) -> QtWidgets.QWidget:
        """Der Reiter Projektdateien: edits.json und plant.yaml nebeneinander, nur lesbar."""
        split = QtWidgets.QSplitter(QtCore.Qt.Orientation.Horizontal)
        self.edits_view = TextFileEditor(json_validator)
        self.plant_view = TextFileEditor(yaml_validator)
        for editor, title, hint, step, button_text in (
                (self.edits_view, "config/edits.json",
                 "Die Setzungen aus Schritt 1: Rollen, Sektoren, Schlüssel, alles von Hand Gesetzte.",
                 "schema", "In Schritt 1 bearbeiten"),
                (self.plant_view, "config/plant.yaml",
                 "Die Anlagenkonfiguration für Schritt 2, von Schritt 1 geschrieben.",
                 "mapping", "In Schritt 2 bearbeiten")):
            box = QtWidgets.QWidget()
            column = QtWidgets.QVBoxLayout(box)
            column.setContentsMargins(0, 8, 8, 0)
            column.setSpacing(6)
            head = QtWidgets.QHBoxLayout()
            label = QtWidgets.QLabel(title)
            label.setStyleSheet("font-weight: 600;")
            head.addWidget(label, 1)
            button = QtWidgets.QPushButton(button_text)
            button.setObjectName("small")
            button.clicked.connect(lambda _=False, s=step: self.go.emit(s))
            head.addWidget(button)
            column.addLayout(head)
            column.addWidget(muted(hint))
            editor.set_read_only(True, "Wird von den Schritten geschrieben, hier nur zum Lesen.")
            column.addWidget(editor, 1)
            split.addWidget(box)
        split.setSizes([500, 700])
        return split

    # ── Bindung ans Projekt ───────────────────────────────────────────────────

    def enter(self) -> None:
        """Beim Betreten der Seite alles neu laden."""
        self.reload()

    def reload(self) -> None:
        """Lädt alle Dateien der geltenden Konfiguration und die Projektdateien neu."""
        variant = self.ctx.variant
        own = self.project.has_own_variant
        files = variant.files()
        self.variant_editor.load(files.get("variant"))
        self.table.load(files.get("table"))
        self.ids_editor.load(files.get("ids"))
        for editor in (self.variant_editor, self.table, self.ids_editor):
            editor.set_read_only(not own, LOCKED)
        ids = files.get("ids")
        text = (f"{ids.name}, buildingSMART IDS 1.0" if ids else
                "Die Variante nennt keine IDS (simulation.ids).")
        if self.project.ids:
            text += f" Schritt 3 prüft gegen die eigene IDS des Projekts, {self.project.ids}."
        self.ids_label.setText(text)
        self.edits_view.load(self.project.edits_path)
        self.plant_view.load(self.project.plant_path)
        self._render_source(variant, own)

    def _render_source(self, variant, own: bool) -> None:
        """Die Karte oben: Vorgabe oder eigene Kopie, mit den passenden Knöpfen."""
        self.adopt_button.setVisible(not own)
        self.drop_button.setVisible(own)
        self.publish_button.setVisible(own)
        description = variant.description.strip()
        if own:
            base = variants.base_name(self.project, variant)
            self.source_title.setText("Eigene Konfiguration des Projekts")
            self.source_title.setStyleSheet(f"font-size: 15px; font-weight: 600; color: {COLOURS['accent']};")
            self.source_text.setText(
                f"Abgeleitet von der Vorgabe {base}, abgelegt unter config/variant/ und mit "
                f"jedem Arbeitsstand gesichert. Die drei Dateien unten sind hier veränderbar; "
                f"eine gespeicherte Änderung setzt die betroffenen Schritte auf veraltet."
                + (f"\n{description}" if description else ""))
        else:
            self.source_title.setText(f"Vorgabe {variant.name}")
            self.source_title.setStyleSheet("font-size: 15px; font-weight: 600;")
            self.source_text.setText(
                f"Unverändert aus variants/{variant.id}/. Die App schreibt dort nie hinein. "
                f"Um etwas anzupassen, legt „Im Projekt anpassen“ eine Kopie unter config/variant/ "
                f"an; das Projekt läuft dann auf dieser Kopie."
                + (f"\n{description}" if description else ""))
        self.status.set(f"Konfiguration: {variants.describe(self.project, variant)}", "muted")

    def can_leave(self) -> bool:
        """Fragt nach ungespeicherten Änderungen; False heisst, auf der Seite bleiben."""
        dirty = [(name, editor) for name, editor in (
            ("variant.yaml", self.variant_editor), ("mapping.csv", self.table),
            ("die IDS", self.ids_editor)) if editor.dirty and not editor.read_only]
        if not dirty:
            return True
        names = ", ".join(n for n, _ in dirty)
        answer = QtWidgets.QMessageBox.question(
            self, "Konfiguration geändert", f"Nicht gespeichert: {names}. Jetzt speichern?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No
            | QtWidgets.QMessageBox.StandardButton.Cancel)
        if answer == QtWidgets.QMessageBox.StandardButton.Cancel:
            return False
        if answer == QtWidgets.QMessageBox.StandardButton.Yes:
            return all(editor.save() for _, editor in dirty)
        for _, editor in dirty:
            editor.reload()
        return True

    # ── Wechsel zwischen Vorgabe und Kopie ────────────────────────────────────

    def _adopt(self) -> None:
        """Legt nach Rückfrage die eigene Kopie im Projekt an."""
        answer = QtWidgets.QMessageBox.question(
            self, "Im Projekt anpassen",
            f"variant.yaml, mapping.csv und die IDS der Vorgabe {self.ctx.variant.name} werden "
            f"nach config/variant/ kopiert. Das Projekt läuft ab dann auf dieser Kopie; die "
            f"Vorgabe unter variants/ bleibt unverändert.\n\nKopie anlegen?")
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        try:
            variants.adopt(self.project)
        except Exception as exc:                          # noqa: BLE001
            QtWidgets.QMessageBox.warning(self, "Nicht kopiert", str(exc))
            return
        self.changed.emit()

    def _drop(self) -> None:
        """Löscht nach Rückfrage die eigene Kopie; die Vorgabe gilt wieder."""
        if not self.can_leave():
            return
        answer = QtWidgets.QMessageBox.warning(
            self, "Zurück zur Vorgabe",
            "Die Kopie unter config/variant/ wird gelöscht, die Vorgabe gilt wieder. Frühere "
            "Arbeitsstände unter history/ behalten ihre Kopie.\n\nKopie löschen?",
            QtWidgets.QMessageBox.StandardButton.Yes | QtWidgets.QMessageBox.StandardButton.No,
            QtWidgets.QMessageBox.StandardButton.No)
        if answer != QtWidgets.QMessageBox.StandardButton.Yes:
            return
        variants.drop(self.project)
        self.changed.emit()

    def _publish(self) -> None:
        """Legt die eigene Kopie als neue Vorgabe unter variants/ ab."""
        if not self.can_leave():
            return
        dialog = PublishVariantDialog(self, self.project.name)
        if dialog.exec() != QtWidgets.QDialog.DialogCode.Accepted:
            return
        new_id, name = dialog.values()
        try:
            variant = variants.publish(self.project, new_id, name)
        except (ValueError, OSError) as exc:
            QtWidgets.QMessageBox.warning(self, "Nicht abgelegt", str(exc))
            return
        self.changed.emit()
        QtWidgets.QMessageBox.information(
            self, "Vorgabe abgelegt",
            f"variants/{variant.id}/ ist angelegt. Dieses Projekt läuft jetzt auf der Vorgabe "
            f"{variant.name}; neue Projekte können sie wählen.")

    def _show_rules(self) -> None:
        """Zeigt die Regeln der IDS im Editor, so wie Schritt 3 sie liest."""
        text = self.ids_editor.text()
        if not text.strip():
            return
        try:
            ids = parse_ids(text, Path(self.ids_editor.path).stem if self.ids_editor.path else "IDS")
        except ValueError as exc:
            QtWidgets.QMessageBox.warning(self, "IDS nicht lesbar", str(exc))
            return
        IdsRulesDialog(self, ids, None).exec()
