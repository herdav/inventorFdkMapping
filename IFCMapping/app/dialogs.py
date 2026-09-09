"""
The dialogs of the app: a new project, and a name for a snapshot.
"""

from __future__ import annotations

from PySide6 import QtWidgets

from app.project import PROJECTS_DIR, slug
from app.widgets import PathRow
from common.variant import Variant
from common.widgets import muted


class NewProjectDialog(QtWidgets.QDialog):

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
        """What a variant is, and what the chosen one says about itself."""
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
        if not self._folder_touched:
            self.folder.set_path(PROJECTS_DIR / slug(text) if text.strip() else None)

    def _accept(self) -> None:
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
        return {"name": self.name.text().strip(), "variant": self.variant.currentData(),
                "folder": self.folder.path(), "dxf": self.dxf.path(), "ifc": self.ifc.path()}


class PublishVariantDialog(QtWidgets.QDialog):
    """Folder name and display name for a new default under variants/."""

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
        if not self._folder_touched:
            self.folder.setText(slug(text).lower())

    def _accept(self) -> None:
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
        return self.folder.text().strip(), self.name.text().strip()


class SnapshotNameDialog(QtWidgets.QInputDialog):

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setWindowTitle("Arbeitsstand sichern")
        self.setLabelText("Name des Arbeitsstands:")
        self.setTextValue("Zwischenstand")
        self.setOkButtonText("Sichern")
        self.setCancelButtonText("Abbrechen")
