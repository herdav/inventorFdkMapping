"""
StartPage: was die App tut, als Ablaufdiagramm, und die Projekte, die sie
kennt.  Das Fenster ist zweigeteilt: oben das Ablaufdiagramm, unten die
Projekte auf eigenem Grund.

Jede Projektzeile zeigt links das Vorschaubild, das Schritt 3 hinterlässt
(out/simulation/vorschau.png), klein in einem dünnen Rahmen; ein Projekt ohne
Bild zeigt den Rahmen leer.  Ein Bild wird beim Auffrischen der Liste nur
gelesen, wenn es neu ist oder sich seine Datei geändert hat.
"""

from __future__ import annotations

from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.flow import FlowDiagram
from app.project import PREVIEW_SIZE, PROJECTS_DIR, STATUS_WORDS, STEPS, Project
from app.widgets import Header
from app.workspace import Workspace
from common.theme import COLOURS, tint
from common.widgets import heading, muted

# Das Vorschaubild in logischen Pixeln, halb so gross wie die Datei: So bleibt es
# bis 200 % Skalierung scharf
THUMBNAIL = QtCore.QSize(PREVIEW_SIZE[0] // 2, PREVIEW_SIZE[1] // 2)
FRAME = 1                         # der Rahmen um das Bild
GAP = 8                           # Abstand zwischen Rahmen und Text, zusätzlich zu dem des Stils
PREVIEW = QtCore.Qt.ItemDataRole.UserRole + 1      # das Vorschaubild einer Zeile, QImage oder None


def short_path(folder: Path) -> str:
    """projects/<name> für den eigenen Ordner der App, sonst der volle Pfad."""
    try:
        return "projects/" + folder.resolve().relative_to(PROJECTS_DIR.resolve()).as_posix()
    except ValueError:
        return str(folder)


def file_key(path: Path) -> tuple | None:
    """Pfad, Änderungszeit und Grösse einer Datei; None, wenn es sie nicht gibt.
    Schreibt jemand die Datei neu, ändert sich der Schlüssel."""
    try:
        stat = path.stat()
    except OSError:
        return None
    return (str(path), stat.st_mtime_ns, stat.st_size)


class PreviewDelegate(QtWidgets.QStyledItemDelegate):
    """Zeichnet eine Projektzeile mit dem Vorschaubild links: in einem dünnen Rahmen
    in der Randfarbe, auf dem Grund der 3D-Ansicht, seitenrichtig und mittig; ohne
    Bild bleibt der Rahmen leer.  Die Farben kommen beim Zeichnen aus dem geltenden
    Theme.  Das Bild wird einmal pro Auflösung des Bildschirms auf dessen Pixel
    umgerechnet und dann ungeglättet gezeichnet, so bleibt es auch bei 150 % scharf."""

    def __init__(self, parent: QtWidgets.QWidget) -> None:
        super().__init__(parent)
        self._scaled: dict[tuple, QtGui.QPixmap] = {}

    def initStyleOption(self, option: QtWidgets.QStyleOptionViewItem,    # noqa: N802
                        index: QtCore.QModelIndex) -> None:
        """Hält links Platz für Rahmen und Bild frei; der Stil setzt den Text daneben."""
        super().initStyleOption(option, index)
        option.features |= QtWidgets.QStyleOptionViewItem.ViewItemFeature.HasDecoration
        option.decorationSize = self.frame_size() + QtCore.QSize(GAP, 0)

    @staticmethod
    def frame_size() -> QtCore.QSize:
        """Das Bild mit seinem Rahmen, in logischen Pixeln."""
        return THUMBNAIL.grownBy(QtCore.QMargins(FRAME, FRAME, FRAME, FRAME))

    def frame_rect(self, option: QtWidgets.QStyleOptionViewItem) -> QtCore.QRect:
        """Wo in der Zeile der Rahmen steht: links in dem Platz, den der Stil freihält."""
        widget = option.widget
        style = widget.style() if widget is not None else QtWidgets.QApplication.style()
        room = style.subElementRect(QtWidgets.QStyle.SubElement.SE_ItemViewItemDecoration, option, widget)
        size = self.frame_size()
        return QtCore.QRect(QtCore.QPoint(room.left(), room.top() + (room.height() - size.height()) // 2), size)

    def paint(self, painter: QtGui.QPainter, option: QtWidgets.QStyleOptionViewItem,
              index: QtCore.QModelIndex) -> None:
        """Die Zeile wie üblich (Grund, Auswahl, Text), darüber Rahmen und Bild."""
        super().paint(painter, option, index)
        styled = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(styled, index)
        frame = self.frame_rect(styled)
        inside = frame.marginsRemoved(QtCore.QMargins(FRAME, FRAME, FRAME, FRAME))
        painter.save()
        painter.fillRect(frame, QtGui.QColor(COLOURS["border"]))
        painter.fillRect(inside, QtGui.QColor(COLOURS["canvas"]))
        image = index.data(PREVIEW)
        if isinstance(image, QtGui.QImage) and not image.isNull():
            pixmap = self._pixmap(image, inside.size(), painter.device().devicePixelRatioF())
            size = pixmap.deviceIndependentSize()
            # Ungeglättet: Jedes Pixel des umgerechneten Bilds landet auf einem des Bildschirms
            painter.setRenderHint(QtGui.QPainter.RenderHint.SmoothPixmapTransform, False)
            painter.setRenderHint(QtGui.QPainter.RenderHint.Antialiasing, False)
            painter.drawPixmap(QtCore.QPointF(inside.x() + (inside.width() - size.width()) / 2,
                                              inside.y() + (inside.height() - size.height()) / 2), pixmap)
        painter.restore()

    def _pixmap(self, image: QtGui.QImage, room: QtCore.QSize, ratio: float) -> QtGui.QPixmap:
        """Das Bild seitenrichtig in room eingepasst, in Pixeln des Bildschirms."""
        key = (image.cacheKey(), room.width(), room.height(), ratio)
        pixmap = self._scaled.get(key)
        if pixmap is None:
            device = QtCore.QSize(round(room.width() * ratio), round(room.height() * ratio))
            pixmap = QtGui.QPixmap.fromImage(image.scaled(
                device, QtCore.Qt.AspectRatioMode.KeepAspectRatio,
                QtCore.Qt.TransformationMode.SmoothTransformation))
            pixmap.setDevicePixelRatio(ratio)
            self._scaled[key] = pixmap
        return pixmap

    def forget(self) -> None:
        """Vergisst die umgerechneten Bilder, bevor sich die Liste neu füllt."""
        self._scaled.clear()


class StartPage(QtWidgets.QWidget):
    """Die Startseite; meldet, welches Projekt geöffnet, gelöscht oder neu angelegt werden soll."""

    open_requested = QtCore.Signal(object)     # Path
    delete_requested = QtCore.Signal(object)   # Path, das Fenster schliesst und löscht
    new_requested = QtCore.Signal()
    browse_requested = QtCore.Signal()

    def __init__(self, workspace: Workspace) -> None:
        super().__init__()
        self.workspace = workspace
        self._previews: dict[tuple, QtGui.QImage | None] = {}     # file_key -> Bild, vom letzten Auffrischen
        self._build()

    def _build(self) -> None:
        """Oben Kopf und Ablaufdiagramm, unten die Projektliste mit ihren Knöpfen."""
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        top = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(top)
        column.setContentsMargins(24, 16, 24, 18)
        column.setSpacing(12)
        column.addWidget(Header("ifcMapping"))
        self.flow = FlowDiagram()
        column.addWidget(self.flow)
        layout.addWidget(top)

        line = QtWidgets.QFrame()
        line.setObjectName("divider")
        line.setFixedHeight(1)
        layout.addWidget(line)

        bottom = QtWidgets.QFrame()
        bottom.setObjectName("zone")
        column = QtWidgets.QVBoxLayout(bottom)
        column.setContentsMargins(24, 14, 24, 14)
        column.setSpacing(12)
        head = QtWidgets.QHBoxLayout()
        head.addWidget(heading("Projekte"), 1)
        new_button = QtWidgets.QPushButton("Neues Projekt …")
        new_button.setObjectName("run")
        new_button.clicked.connect(self.new_requested.emit)
        head.addWidget(new_button)
        browse_button = QtWidgets.QPushButton("Ordner öffnen …")
        browse_button.clicked.connect(self.browse_requested.emit)
        head.addWidget(browse_button)
        column.addLayout(head)

        self.list = QtWidgets.QListWidget()
        self.list.setAlternatingRowColors(True)
        self.delegate = PreviewDelegate(self.list)
        self.list.setItemDelegate(self.delegate)
        self.list.itemDoubleClicked.connect(lambda item: self._open(item))
        self.list.itemSelectionChanged.connect(self._update_buttons)
        column.addWidget(self.list, 1)

        row = QtWidgets.QHBoxLayout()
        row.addWidget(muted("Projekte unter projects/ erscheinen von selbst, andere über „Ordner öffnen“. "
                            "Die Vorgaben unter variants/ verändert die App nie; ein Projekt passt "
                            "sie in einer eigenen Kopie an."), 1)
        self.forget_button = QtWidgets.QPushButton("Aus der Liste entfernen")
        self.forget_button.setObjectName("small")
        self.forget_button.clicked.connect(self._forget)
        row.addWidget(self.forget_button)
        self.delete_button = QtWidgets.QPushButton("Projekt löschen …")
        self.delete_button.setObjectName("small")
        self.delete_button.setToolTip("Den Projektordner mit allem darin löschen")
        self.delete_button.clicked.connect(self._delete)
        row.addWidget(self.delete_button)
        self.open_button = QtWidgets.QPushButton("Öffnen")
        self.open_button.setObjectName("run")
        self.open_button.clicked.connect(lambda: self._open(self.list.currentItem()))
        row.addWidget(self.open_button)
        column.addLayout(row)
        layout.addWidget(bottom, 1)
        self._update_buttons()

    def refresh(self) -> None:
        """Füllt die Projektliste neu: Vorschaubild, Name, Schrittstatus, Konfiguration
        und Ordner."""
        self.list.clear()
        self.delegate.forget()
        previews: dict[tuple, QtGui.QImage | None] = {}
        for folder in self.workspace.known_projects():
            try:
                project = Project.load(folder)
            except Exception:                            # noqa: BLE001
                continue
            item = QtWidgets.QListWidgetItem()
            item.setData(QtCore.Qt.ItemDataRole.UserRole, str(folder))
            item.setData(PREVIEW, self._preview(project.preview_path, previews))
            states = " · ".join(
                f"{i} {STATUS_WORDS[project.status_of(s)]}" for i, s in enumerate(STEPS, 1))
            try:
                variant_name = project.load_variant().name
            except Exception:                        # noqa: BLE001
                variant_name = project.variant
            config = (f"eigene Konfiguration, aus {variant_name}" if project.has_own_variant
                      else f"Vorgabe {variant_name}")
            item.setText(f"{project.name}\n{states} · {config} · {short_path(Path(folder))}")
            item.setToolTip(f"{folder}\nzuletzt geändert {project.modified}")
            done = sum(1 for s in STEPS if project.status_of(s) == "done")
            tint(item, "done" if done == len(STEPS) else "text")
            self.list.addItem(item)
        self._previews = previews                         # nur, was die Liste jetzt zeigt
        self._update_buttons()

    def _preview(self, path: Path, previews: dict) -> QtGui.QImage | None:
        """Das Vorschaubild unter path, oder None.  Ist die Datei noch dieselbe wie
        beim letzten Auffrischen, bleibt das gelesene Bild, sonst wird sie neu gelesen;
        previews sammelt, was die Liste diesmal zeigt."""
        key = file_key(path)
        if key is None:
            return None
        if key in self._previews:
            image = self._previews[key]
        else:
            image = QtGui.QImage(str(path))
            image = None if image.isNull() else image
        previews[key] = image
        return image

    def current_folder(self) -> Path | None:
        """Der Ordner des gewählten Projekts, oder None."""
        item = self.list.currentItem()
        return Path(item.data(QtCore.Qt.ItemDataRole.UserRole)) if item else None

    def _update_buttons(self) -> None:
        """Ein Projekt unter projects/ findet die Suche jedes Mal, darum lässt es sich
        nur löschen, nicht vergessen; eines von anderswo kann aus der Liste genommen
        werden."""
        folder = self.current_folder()
        has = folder is not None
        self.open_button.setEnabled(has)
        self.delete_button.setEnabled(has)
        scanned = has and self.workspace.is_scanned(folder)
        self.forget_button.setEnabled(has and not scanned)
        self.forget_button.setToolTip(
            "Liegt unter projects/ und erscheint darum immer; zum Entfernen löschen"
            if scanned else "Nur aus der Liste nehmen, der Ordner bleibt")

    def _open(self, item: QtWidgets.QListWidgetItem | None) -> None:
        """Verlangt das Öffnen des Projekts dieser Zeile."""
        if item is None:
            return
        self.open_requested.emit(Path(item.data(QtCore.Qt.ItemDataRole.UserRole)))

    def _forget(self) -> None:
        """Nimmt das gewählte Projekt aus der Liste, der Ordner bleibt."""
        folder = self.current_folder()
        if folder is None:
            return
        self.workspace.forget(folder)
        self.refresh()

    def _delete(self) -> None:
        """Verlangt das Löschen des gewählten Projekts; das Fenster fragt nach."""
        folder = self.current_folder()
        if folder is not None:
            self.delete_requested.emit(folder)
