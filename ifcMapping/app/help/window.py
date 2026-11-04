"""
window — das Fenster der Hilfe, eines pro Anwendung (show_help).  Links der
Baum: die Dokumente aus docs.DOCUMENTS, unter jedem seine Kapitel (##, darunter
###); rechts das Dokument, darüber auf Strg+F die Suche.

Ein Klick auf ein Dokument zeigt es von oben, ein Klick auf ein Kapitel springt
dorthin.  Ein Link zu einem der Dokumente öffnet es hier, mit oder ohne Anker,
eine Adresse im Netz geht an den Browser des Systems, eine andere Datei an das
Programm, das das System für sie nimmt.  Jeder Sprung kommt in den Verlauf:
Alt+Links und Alt+Rechts oder die Maustasten Zurück und Vor gehen darin, und
der Baum zeigt, wo man ist.  Ein Wechsel des Themes färbt Fenster, Baum und
Seite sofort um; Dokument und Stelle bleiben.

Das Fenster hält die Anwendung nicht offen und wird gelöscht, bevor sie endet.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from PySide6 import QtCore, QtGui, QtWidgets

from app.help import docs
from app.help.findbar import FindBar
from app.help.view import DocumentView
from common.widgets import open_path

PLACE = QtCore.Qt.ItemDataRole.UserRole          # (Dokument, Anker) eines Eintrags im Baum
TITLE = "ifcMapping: Hilfe"


@dataclass
class Place:
    """Ein Eintrag im Verlauf: Dokument und Anker; die Stelle, sobald man weitergeht."""

    document: str
    anchor: str = ""
    scroll: float | None = None


class HelpWindow(QtWidgets.QWidget):
    """Baum und Dokument nebeneinander; open() geht an ein Ziel, back() und
    forward() durch den Verlauf."""

    def __init__(self) -> None:
        super().__init__(None, QtCore.Qt.WindowType.Window)
        self.setWindowTitle(TITLE)
        self.setAttribute(QtCore.Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.resize(1100, 800)
        self.placed = False                          # schon einmal über das Hauptfenster gesetzt
        self.history: list[Place] = []
        self.position = -1
        self.items: dict[tuple[str, str], QtWidgets.QTreeWidgetItem] = {}
        self.expanded = ""                           # das Dokument, das der Baum für das Fenster aufgeklappt hat

        self.tree = self._build_tree()
        self.view = DocumentView()
        self.view.link_clicked.connect(self.follow)
        self.view.ready.connect(self._watch_page)
        self.find_bar = FindBar()
        self.find_bar.search.connect(self.view.find)
        self.find_bar.closed.connect(self._find_closed)
        self.view.found.connect(self.find_bar.show_result)

        right = QtWidgets.QWidget()
        column = QtWidgets.QVBoxLayout(right)
        column.setContentsMargins(0, 0, 0, 0)
        column.setSpacing(0)
        column.addWidget(self.find_bar)
        column.addWidget(self.view, 1)
        splitter = QtWidgets.QSplitter()
        splitter.addWidget(self.tree)
        splitter.addWidget(right)
        splitter.setChildrenCollapsible(False)
        splitter.setStretchFactor(1, 1)
        splitter.setSizes([280, 820])
        layout = QtWidgets.QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(splitter)

        self.back_action = self._action("Zurück", "Alt+Left", self.back)
        self.forward_action = self._action("Vorwärts", "Alt+Right", self.forward)
        self.view.addActions([self.back_action, self.forward_action])
        self._action("Suchen", QtGui.QKeySequence.StandardKey.Find, self.find_bar.open)
        self._action("Weitersuchen", QtGui.QKeySequence.StandardKey.FindNext, self.find_bar.find_next)
        self._action("Rückwärts suchen", QtGui.QKeySequence.StandardKey.FindPrevious, self.find_bar.find_previous)
        self._update_actions()

    def _build_tree(self) -> QtWidgets.QTreeWidget:
        """Ein Eintrag pro Dokument, halbfett, darunter seine Kapitel; ein Kapitel
        mit Unterkapiteln ist aufgeklappt, ein Dokument erst, wenn es gezeigt wird."""
        tree = QtWidgets.QTreeWidget()
        tree.setHeaderHidden(True)
        tree.setColumnCount(1)
        tree.setMinimumWidth(180)
        tree.ensurePolished()                        # die Schrift des Stylesheets, nicht die der Plattform
        bold = QtGui.QFont(tree.font())
        bold.setWeight(QtGui.QFont.Weight.DemiBold)
        for document in docs.DOCUMENTS:
            top = self._item(tree, document.label, document.path, "")
            top.setFont(0, bold)
            top.setToolTip(0, document.path)
            section = top
            for heading in docs.chapters(document.path):
                item = self._item(top if heading.level == 2 else section, heading.title,
                                  document.path, heading.anchor)
                if heading.level == 2:
                    section = item
                elif section is not top:
                    section.setExpanded(True)
        tree.itemClicked.connect(self._chosen)
        tree.itemActivated.connect(self._chosen)
        tree.viewport().installEventFilter(self)
        return tree

    def _item(self, parent, title: str, document: str, anchor: str) -> QtWidgets.QTreeWidgetItem:
        """Ein Eintrag im Baum, der weiss, wohin er führt; der Tooltip zeigt den
        ganzen Titel, falls der Baum ihn kürzt."""
        item = QtWidgets.QTreeWidgetItem(parent, [title])
        item.setData(0, PLACE, (document, anchor))
        item.setToolTip(0, title)
        self.items[(document, anchor)] = item
        return item

    def _action(self, text: str, keys, slot) -> QtGui.QAction:
        """Eine Tastenkombination, die im ganzen Fenster gilt."""
        action = QtGui.QAction(text, self)
        action.setShortcut(QtGui.QKeySequence(keys))
        action.triggered.connect(slot)
        self.addAction(action)
        return action

    # ── Gehen ─────────────────────────────────────────────────────────────────

    def current(self) -> Place | None:
        """Wo das Fenster steht."""
        return self.history[self.position] if self.position >= 0 else None

    def open(self, document: str, anchor: str = "") -> None:
        """Geht zu document, an den Anker oder ohne ihn an den Anfang, und nimmt
        den Sprung in den Verlauf auf; dasselbe Ziel noch einmal springt nur."""
        before = self.current()
        if before is not None and (before.document, before.anchor) == (document, anchor):
            self.view.scroll_to(anchor)
            self._select(before)
            return
        if before is not None:
            before.scroll = self.view.scroll_position()
        del self.history[self.position + 1:]
        self.history.append(Place(document, anchor))
        self.position += 1
        self._show(before, self.history[self.position])

    def back(self) -> None:
        """Einen Schritt zurück im Verlauf, an die Stelle, an der man ging."""
        self._step(-1)

    def forward(self) -> None:
        """Einen Schritt vor im Verlauf."""
        self._step(+1)

    def _step(self, offset: int) -> None:
        """Geht im Verlauf; der Eintrag, den man verlässt, merkt sich die Stelle."""
        if not 0 <= self.position + offset < len(self.history):
            return
        before = self.history[self.position]
        before.scroll = self.view.scroll_position()
        self.position += offset
        self._show(before, self.history[self.position])

    def _show(self, before: Place | None, place: Place) -> None:
        """Zeigt einen Eintrag des Verlaufs: im selben Dokument nur ein Sprung."""
        if before is not None and before.document == place.document:
            self.view.scroll_to(place.anchor, place.scroll)
        else:
            self.view.show_document(docs.read(place.document), place.document, place.anchor, place.scroll)
            self.find_bar.reset()
        self._select(place)
        self._update_actions()

    def follow(self, url: QtCore.QUrl) -> None:
        """Folgt einem Link der Seite: ein Dokument der Hilfe hier, eine Adresse im
        Netz im Browser, eine andere Datei mit dem Programm, das das System dafür nimmt."""
        place = self.current()
        goal = docs.target(url.toEncoded().data().decode("ascii"), place.document if place else "")
        if goal.kind == "document":
            self.open(goal.path, goal.anchor)
        elif goal.kind == "web":
            QtGui.QDesktopServices.openUrl(url)
        else:
            open_path(self, Path(goal.path))

    def _chosen(self, item: QtWidgets.QTreeWidgetItem, _column: int = 0) -> None:
        """Ein Klick im Baum: ein Dokument von oben, ein Kapitel an seinem Anker."""
        self.open(*item.data(0, PLACE))

    def _select(self, place: Place) -> None:
        """Markiert im Baum das Kapitel, zu dem es ging, sonst das Dokument.  Das
        gezeigte Dokument klappt auf, das zuvor gezeigte wieder zu; was man selbst
        aufgeklappt hat, bleibt."""
        if place.document != self.expanded:
            if self.expanded:
                self.items[(self.expanded, "")].setExpanded(False)
            self.items[(place.document, "")].setExpanded(True)
            self.expanded = place.document
        item = self.items.get((place.document, place.anchor), self.items[(place.document, "")])
        self.tree.setCurrentItem(item)
        self.tree.scrollToItem(item)

    def _update_actions(self) -> None:
        """Zurück und Vorwärts gelten nur, wo der Verlauf weitergeht."""
        self.back_action.setEnabled(self.position > 0)
        self.forward_action.setEnabled(self.position < len(self.history) - 1)

    # ── Suche, Maus ───────────────────────────────────────────────────────────

    def _find_closed(self) -> None:
        """Die Suche ist zu: Markierungen weg, der Fokus zurück in den Text."""
        self.view.find("")
        self.view.setFocus()

    def _watch_page(self) -> None:
        """Die Maustasten Zurück und Vor auch über der Seite (das Widget, das ihre
        Eingaben bekommt, legt QtWebEngine erst mit der Seite an)."""
        proxy = self.view.focusProxy()
        if proxy is not None:
            proxy.installEventFilter(self)

    def eventFilter(self, watched: QtCore.QObject, event: QtCore.QEvent) -> bool:   # noqa: N802
        """Die Maustasten Zurück und Vor gehen im Verlauf, über dem Baum und über der Seite."""
        if event.type() == QtCore.QEvent.Type.MouseButtonPress and self._mouse_step(event):
            return True
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event: QtGui.QMouseEvent) -> None:        # noqa: N802
        """Dasselbe über allem anderen im Fenster, etwa der Suchleiste."""
        if not self._mouse_step(event):
            super().mousePressEvent(event)

    def _mouse_step(self, event: QtGui.QMouseEvent) -> bool:
        """Zurück oder vor, wenn die Taste dafür gedrückt ist."""
        if event.button() == QtCore.Qt.MouseButton.BackButton:
            self.back()
        elif event.button() == QtCore.Qt.MouseButton.ForwardButton:
            self.forward()
        else:
            return False
        return True


_window: HelpWindow | None = None


def help_window() -> HelpWindow:
    """Das Fenster der Hilfe; der erste Aufruf legt es an, noch verborgen."""
    global _window
    if _window is None:
        _window = HelpWindow()
        QtWidgets.QApplication.instance().aboutToQuit.connect(discard)
    return _window


def show_help(goal: str = docs.HOME, parent: QtWidgets.QWidget | None = None) -> HelpWindow:
    """Zeigt die Hilfe bei goal, einem Dokument wie in docs.DOCUMENTS, wahlweise mit
    #Anker («ARCHITECTURE.md#7-python-schnittstellen-die-die-app-verwendet»).
    Steht das Fenster schon in diesem Dokument und nennt goal keinen Anker,
    bleibt es, wo es ist.  Beim ersten Mal steht es mittig über parent, danach
    kommt es dort nach vorn, wo es war, und so, wie es war: Minimiert kommt es
    zurück wie aus der Taskleiste, maximiert also maximiert."""
    window = help_window()
    place = docs.target(goal)
    if place.kind != "document":
        place = docs.target(docs.HOME)
    current = window.current()
    if current is None or current.document != place.path or place.anchor:
        window.open(place.path, place.anchor)
    if not window.placed and parent is not None:
        frame = window.frameGeometry()
        frame.moveCenter(parent.window().frameGeometry().center())
        window.move(frame.topLeft())
    window.placed = True
    if window.isMinimized():
        window.setWindowState((window.windowState() & ~QtCore.Qt.WindowState.WindowMinimized)
                              | QtCore.Qt.WindowState.WindowActive)
    window.show()
    window.raise_()
    window.activateWindow()
    window.view.setFocus()
    return window


def discard() -> None:
    """Schliesst und löscht das Fenster, bevor die Anwendung endet; die Seite
    geht so vor dem Profil von QtWebEngine, das sie hält."""
    global _window
    if _window is not None:
        _window.close()
        _window.deleteLater()
        _window = None
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.Type.DeferredDelete)
