"""
Die Dialoge der App: ein neues Projekt, eine neue Vorgabe, ein Name für einen
Stand und welche Stände das Aufräumen löscht.
"""

from __future__ import annotations

from PySide6 import QtCore, QtGui, QtWidgets

from app.history import KEEP_AUTOMATIC, Snapshot, cleanup_candidates, snapshot_size
from app.project import PROJECTS_DIR, slug
from common.theme import COLOURS
from app.widgets import PathRow
from common.variant import Variant
from common.widgets import muted


class NewProjectDialog(QtWidgets.QDialog):
    """Name, Variante, Ordner und die beiden Eingaben eines neuen Projekts."""

    def __init__(self, parent, variants: list[Variant]) -> None:
        super().__init__(parent)
        self.variants = variants
        self.setWindowTitle("Neues Projekt")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(12)
        self.name = QtWidgets.QLineEdit()
        self.name.setPlaceholderText("zum Beispiel Schaltposten Muster")
        self.name.textChanged.connect(self._suggest_folder)
        form.addRow("Name", self.name)
        self.variant = QtWidgets.QComboBox()
        for v in variants:
            self.variant.addItem(v.name, v.id)
        self.variant.setToolTip("Der Anlagentyp. Seine Vorgabe steht in variants/<name>/variant.yaml.")
        self.variant.currentIndexChanged.connect(self._describe_variant)
        form.addRow("Variante", self.variant)
        layout.addLayout(form)
        self.variant_hint = muted("")
        layout.addWidget(self.variant_hint)
        self._describe_variant()
        self.folder = PathRow("Ordner", "wird unter projects/ angelegt", mode="dir",
                              title="Projektordner wählen")
        self._folder_touched = False
        self.folder.field.textEdited.connect(lambda _: setattr(self, "_folder_touched", True))
        layout.addWidget(self.folder)
        self.dxf = PathRow("Schema (DXF)", "optional, das einpolige Anlagenschema",
                           filter_="DXF-Zeichnungen (*.dxf)", title="Schema wählen")
        layout.addWidget(self.dxf)
        self.ifc = PathRow("IFC-Modell", "optional, der Export aus Revit (IFC4X3_ADD2)",
                           filter_="IFC-Dateien (*.ifc)", title="IFC-Modell wählen")
        layout.addWidget(self.ifc)
        layout.addWidget(muted("Die Dateien werden in den Ordner input/ des Projekts kopiert. "
                               "Beide lassen sich auch später setzen."))
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Anlegen")
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(680, self.sizeHint().height())

    def _describe_variant(self) -> None:
        """Was eine Variante ist und was die gewählte über sich sagt."""
        chosen = self.variant.currentData()
        variant = next((v for v in self.variants if v.id == chosen), None)
        text = ("Die Variante ist der Anlagentyp: Layernamen der Zeichnung, Bezeichnungen "
                "und Portnamen, FDK-Objekttypen, Property Sets und die IDS der Prüfung, "
                "alles in einer Datei. Die Vorgabe bleibt unverändert; das Projekt kann sie "
                "später unter Konfiguration in einer eigenen Kopie anpassen.")
        if variant is not None:
            text += f"\n{variant.name}: {variant.description.strip()}" if variant.description else ""
            text += f"\nVorgabe: variants/{variant.id}/variant.yaml"
        self.variant_hint.setText(text)

    def _suggest_folder(self, text: str) -> None:
        """Schlägt den Projektordner nach dem Namen vor, solange niemand ihn selbst gesetzt hat."""
        if not self._folder_touched:
            self.folder.set_path(PROJECTS_DIR / slug(text) if text.strip() else None)

    def _accept(self) -> None:
        """Prüft Name, Ordner und Eingaben, bevor der Dialog schliesst."""
        if not self.name.text().strip():
            QtWidgets.QMessageBox.warning(self, "Name fehlt", "Das Projekt braucht einen Namen.")
            return
        folder = self.folder.path()
        if folder is None:
            QtWidgets.QMessageBox.warning(self, "Ordner fehlt", "Wo soll das Projekt liegen?")
            return
        if (folder / "project.json").exists():
            QtWidgets.QMessageBox.warning(self, "Ordner belegt",
                                          f"Im Ordner gibt es schon ein Projekt:\n{folder}")
            return
        for row, what in ((self.dxf, "Schema"), (self.ifc, "IFC-Modell")):
            p = row.path()
            if p is not None and not p.is_file():
                QtWidgets.QMessageBox.warning(self, f"{what} fehlt", f"Nicht gefunden:\n{p}")
                return
        self.accept()

    def values(self) -> dict:
        """Die Eingaben als dict: name, variant, folder, dxf, ifc."""
        return {"name": self.name.text().strip(), "variant": self.variant.currentData(),
                "folder": self.folder.path(), "dxf": self.dxf.path(), "ifc": self.ifc.path()}


class PublishVariantDialog(QtWidgets.QDialog):
    """Ordnername und Anzeigename für eine neue Vorgabe unter variants/."""

    def __init__(self, parent, project_name: str) -> None:
        super().__init__(parent)
        self.setWindowTitle("Als neue Vorgabe ablegen")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(muted("Die Konfiguration dieses Projekts wird als Ordner unter variants/ "
                               "abgelegt. Neue Projekte können sie dann wählen; dieses Projekt "
                               "wechselt auf die neue Vorgabe und verliert seine Kopie."))
        form = QtWidgets.QFormLayout()
        form.setHorizontalSpacing(12)
        self.name = QtWidgets.QLineEdit(f"Schaltposten {project_name}")
        self.name.textChanged.connect(self._suggest_id)
        form.addRow("Name", self.name)
        self.folder = QtWidgets.QLineEdit()
        self.folder.setPlaceholderText("kleinbuchstaben, ziffern, - oder _")
        self._folder_touched = False
        self.folder.textEdited.connect(lambda _: setattr(self, "_folder_touched", True))
        form.addRow("Ordner", self.folder)
        layout.addLayout(form)
        self._suggest_id(self.name.text())
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok).setText("Ablegen")
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(520, self.sizeHint().height())

    def _suggest_id(self, text: str) -> None:
        """Schlägt den Ordnernamen nach dem Namen vor, solange niemand ihn selbst gesetzt hat."""
        if not self._folder_touched:
            self.folder.setText(slug(text).lower())

    def _accept(self) -> None:
        """Prüft Ordnername und Name, bevor der Dialog schliesst."""
        from app.config.variants import check_new_id
        problem = check_new_id(self.folder.text().strip())
        if problem:
            QtWidgets.QMessageBox.warning(self, "Ordnername", problem)
            return
        if not self.name.text().strip():
            QtWidgets.QMessageBox.warning(self, "Name fehlt", "Die Vorgabe braucht einen Namen.")
            return
        self.accept()

    def values(self) -> tuple[str, str]:
        """(Ordnername, Anzeigename)."""
        return self.folder.text().strip(), self.name.text().strip()


class SnapshotNameDialog(QtWidgets.QInputDialog):
    """Fragt nach dem Namen eines Arbeitsstands."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arbeitsstand sichern")
        self.setLabelText("Name des Arbeitsstands:")
        self.setTextValue("Zwischenstand")
        self.setOkButtonText("Sichern")
        self.setCancelButtonText("Abbrechen")


def megabytes(size: int) -> str:
    """Eine Grösse in Bytes als MB oder kB."""
    return f"{size / 1_000_000:.1f} MB" if size >= 1_000_000 else f"{max(1, round(size / 1000))} kB"


class CleanupSnapshotsDialog(QtWidgets.QDialog):
    """Welche Stände das Aufräumen löscht.  Zu Beginn angehakt: die automatischen
    über die neuesten paar hinaus; ein unter einem Namen gespeicherter Stand ist
    nie von selbst angehakt."""

    def __init__(self, parent, snapshots: list[Snapshot]) -> None:
        super().__init__(parent)
        self.snapshots = list(snapshots)
        self.sizes = [snapshot_size(s) for s in self.snapshots]
        self.setWindowTitle("Arbeitsstände bereinigen")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setSpacing(10)
        layout.addWidget(muted(
            f"Vorgewählt sind die automatisch angelegten Stände ausser den {KEEP_AUTOMATIC} neuesten; "
            "von Hand gesicherte Stände sind nie vorgewählt. Gelöschte Stände lassen sich nicht "
            "zurückholen."))
        self.list = QtWidgets.QListWidget()
        self.list.setAlternatingRowColors(True)
        for snapshot, size in zip(self.snapshots, self.sizes):
            kind = "automatisch" if snapshot.automatic else "von Hand"
            item = QtWidgets.QListWidgetItem(
                f"{snapshot.when}   {snapshot.label}   ({kind}, {megabytes(size)})")
            item.setFlags(item.flags() | QtCore.Qt.ItemFlag.ItemIsUserCheckable)
            item.setCheckState(QtCore.Qt.CheckState.Unchecked)
            if snapshot.automatic:
                item.setForeground(QtGui.QColor(COLOURS["muted"]))
            self.list.addItem(item)
        self.suggest()
        self.list.itemChanged.connect(lambda _: self._update())
        layout.addWidget(self.list, 1)
        row = QtWidgets.QHBoxLayout()
        row.setSpacing(6)
        for text, handler in (("Vorschlag", self.suggest), ("Alle", lambda: self.check_all(True)),
                              ("Keine", lambda: self.check_all(False))):
            button = QtWidgets.QPushButton(text)
            button.setObjectName("small")
            button.clicked.connect(handler)
            row.addWidget(button)
        row.addStretch(1)
        self.summary = QtWidgets.QLabel("")
        self.summary.setObjectName("muted")
        row.addWidget(self.summary)
        layout.addLayout(row)
        buttons = QtWidgets.QDialogButtonBox(
            QtWidgets.QDialogButtonBox.StandardButton.Ok
            | QtWidgets.QDialogButtonBox.StandardButton.Cancel)
        self.delete_button = buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Ok)
        self.delete_button.setText("Ausgewählte löschen")
        buttons.button(QtWidgets.QDialogButtonBox.StandardButton.Cancel).setText("Abbrechen")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.resize(640, 460)
        self._update()

    def _checked(self) -> list[int]:
        """Die Indizes der angehakten Zeilen."""
        return [i for i in range(self.list.count())
                if self.list.item(i).checkState() == QtCore.Qt.CheckState.Checked]

    def chosen(self) -> list[Snapshot]:
        """Die angehakten Stände."""
        return [self.snapshots[i] for i in self._checked()]

    def check_all(self, on: bool) -> None:
        """Hakt alle Zeilen an oder ab."""
        state = QtCore.Qt.CheckState.Checked if on else QtCore.Qt.CheckState.Unchecked
        for i in range(self.list.count()):
            self.list.item(i).setCheckState(state)

    def suggest(self) -> None:
        """Hakt genau die vorgeschlagenen Stände an."""
        suggested = {s.folder for s in cleanup_candidates(self.snapshots)}
        for i, snapshot in enumerate(self.snapshots):
            self.list.item(i).setCheckState(QtCore.Qt.CheckState.Checked if snapshot.folder in suggested
                                            else QtCore.Qt.CheckState.Unchecked)

    def _update(self) -> None:
        """Zusammenfassung und Löschknopf nach der Auswahl."""
        checked = self._checked()
        total = sum(self.sizes[i] for i in checked)
        self.summary.setText(f"{len(checked)} von {len(self.snapshots)} ausgewählt, {megabytes(total)}"
                             if checked else "nichts ausgewählt")
        self.delete_button.setEnabled(bool(checked))
