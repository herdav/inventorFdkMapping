"""
view — die Seite im Fenster der Hilfe: ein QWebEngineView, der nur zeigt, was
render.py baut, und nichts aus dem Netz lädt.

Ein Klick auf einen Link lädt nichts, er geht als link_clicked an das Fenster,
das entscheidet, wohin er führt; einer mit Strg, Umschalt oder der mittleren
Maustaste, für den Chromium ein neues Fenster will, ebenso.  show_document()
lädt ein Dokument und stellt es an einen Anker oder eine Stelle; ready kommt,
sobald es dort steht.  find() markiert die Treffer einer Suche, found meldet
sie.  Ein Wechsel des Themes setzt den Grund und tauscht das Stylesheet in der
geladenen Seite aus: Dokument und Stelle bleiben.

Das Fenster braucht nur, was hier öffentlich ist; eine andere Ansicht (etwa ein
QTextBrowser) könnte an die Stelle treten, wenn sie dasselbe bietet.  Die
Ansicht gehört in ein eigenes Fenster: Im selben Fenster wie die 3D-Ansicht
(ein QOpenGLWidget) bekäme diese keinen OpenGL-Kontext mehr.
"""

from __future__ import annotations

import json

from PySide6 import QtCore, QtGui, QtWebEngineCore, QtWebEngineWidgets, QtWidgets

from app.help import render
from app.help.style import PAGE, css
from common.theme import COLOURS, notifier
from common.variant import ROOT

Page = QtWebEngineCore.QWebEnginePage
Setting = QtWebEngineCore.QWebEngineSettings.WebAttribute
LOCAL = ("file", "data", "qrc")            # woher die Seite etwas laden darf


class LocalOnly(QtWebEngineCore.QWebEngineUrlRequestInterceptor):
    """Lässt nur laden, was auf dem Rechner liegt; ein Bild aus dem Netz bleibt weg."""

    def interceptRequest(self, info) -> None:                  # noqa: N802  Qt-Name
        if info.requestUrl().scheme() not in LOCAL:
            info.block(True)


class HelpPage(Page):
    """Lädt nur, was das Fenster ihr gibt (setHtml); ein Klick auf einen Link geht
    als link_clicked hinaus, statt zu laden, auch einer, für den Chromium ein neues
    Fenster verlangt (Strg, Umschalt, mittlere Maustaste).  Ihr eigener Verlauf
    bleibt unbenutzt.  Wer link_clicked empfängt, muss es über die
    Ereignisschleife tun: Eine neue Seite mitten in der Anfrage zu laden, bringt
    QtWebEngine zum Absturz."""

    link_clicked = QtCore.Signal(QtCore.QUrl)

    def __init__(self, parent: QtCore.QObject | None = None) -> None:
        super().__init__(parent)
        self.newWindowRequested.connect(self._new_window)

    def acceptNavigationRequest(self, url: QtCore.QUrl, kind, main_frame: bool) -> bool:   # noqa: N802
        if kind == Page.NavigationType.NavigationTypeTyped and url.scheme() == "data":
            return True
        if kind == Page.NavigationType.NavigationTypeLinkClicked:
            self.link_clicked.emit(url)
        return False

    def _new_window(self, request: QtWebEngineCore.QWebEngineNewWindowRequest) -> None:
        """Ein Link für ein neues Fenster: wie ein Klick, ohne Fenster (die Anfrage
        bleibt unbeantwortet und verfällt)."""
        self.link_clicked.emit(request.requestedUrl())


class DocumentView(QtWebEngineWidgets.QWebEngineView):
    """Die Seite eines Dokuments, im Stylesheet des geltenden Themes."""

    link_clicked = QtCore.Signal(QtCore.QUrl)
    ready = QtCore.Signal()                 # die Seite ist geladen und steht am Anker oder an der Stelle
    found = QtCore.Signal(int, int)         # der gezeigte Treffer (ab 1) und alle Treffer

    def __init__(self, parent: QtWidgets.QWidget | None = None) -> None:
        super().__init__(parent)
        self.css = css(COLOURS)
        self._goal: tuple[str, float | None, str] | None = None    # Anker, Stelle, Stylesheet der Seite im Laden
        page = HelpPage(self)
        self._interceptor = LocalOnly(page)                          # lebt so lange wie die Seite
        page.setUrlRequestInterceptor(self._interceptor)
        page.setBackgroundColor(QtGui.QColor(COLOURS[PAGE]))     # vor dem ersten Laden: kein weisser Blitz
        for setting in (Setting.NavigateOnDropEnabled, Setting.AutoLoadIconsForPage,
                        Setting.LocalStorageEnabled, Setting.PdfViewerEnabled, Setting.ErrorPageEnabled):
            page.settings().setAttribute(setting, False)
        page.link_clicked.connect(self.link_clicked, QtCore.Qt.ConnectionType.QueuedConnection)
        page.findTextFinished.connect(self._found)
        self.setPage(page)
        self.loadFinished.connect(self._loaded)
        notifier.changed.connect(self.follow_theme)

    # ── Seite und Stelle ──────────────────────────────────────────────────────

    def show_document(self, text: str, document: str, anchor: str = "", scroll: float | None = None) -> None:
        """Lädt den Markdown-Text eines Dokuments; steht die Seite, springt sie an die
        Stelle scroll (CSS-Pixel von oben), sonst an den Anker, sonst nach oben."""
        self._goal = (anchor, scroll, self.css)
        self.setHtml(render.page(text, document, self.css), QtCore.QUrl.fromLocalFile(f"{ROOT}/"))

    def scroll_to(self, anchor: str = "", scroll: float | None = None) -> None:
        """Springt in der geladenen Seite wie show_document."""
        if scroll is not None:
            script = f"window.scrollTo(0, {float(scroll)});"
        elif anchor:
            script = (f"var e = document.getElementById({json.dumps(anchor)});"
                      "if (e) { e.scrollIntoView(); } else { window.scrollTo(0, 0); }")
        else:
            script = "window.scrollTo(0, 0);"
        self.page().runJavaScript(script, 0, self._placed)

    def scroll_position(self) -> float:
        """Wie weit die Seite gerollt ist, in CSS-Pixeln von oben."""
        return self.page().scrollPosition().y()

    def _loaded(self, ok: bool) -> None:
        """Die Seite steht: das Stylesheet nachführen, falls das Theme beim Laden
        wechselte, dann an den Anker oder die Stelle.  Ein Link, den die Seite
        nicht lädt, meldet sich hier mit ok = False; das ist nicht die neue Seite."""
        if not ok or self._goal is None:
            return
        anchor, scroll, built = self._goal
        self._goal = None
        if built != self.css:
            self._restyle()
        self.scroll_to(anchor, scroll)

    def _placed(self, _result=None) -> None:
        """Der Sprung ist gemacht."""
        self.ready.emit()

    # ── Suche ─────────────────────────────────────────────────────────────────

    def find(self, text: str, backward: bool = False) -> None:
        """Markiert jeden Treffer von text und zeigt den nächsten (oder vorigen);
        ein leerer Text nimmt die Markierungen weg."""
        flags = Page.FindFlag.FindBackward if backward else Page.FindFlag(0)
        self.page().findText(text, flags)

    def _found(self, result: QtWebEngineCore.QWebEngineFindTextResult) -> None:
        """Gibt weiter, was die Seite gezählt hat."""
        self.found.emit(result.activeMatch(), result.numberOfMatches())

    # ── Theme und Menü ────────────────────────────────────────────────────────

    def follow_theme(self, _name: str = "") -> None:
        """Die Farben des geltenden Themes: der Grund sofort, das Stylesheet in der Seite."""
        self.css = css(COLOURS)
        self.page().setBackgroundColor(QtGui.QColor(COLOURS[PAGE]))
        self._restyle()

    def _restyle(self) -> None:
        """Tauscht das Stylesheet der geladenen Seite aus, ohne sie neu zu laden."""
        self.page().runJavaScript(f"document.getElementById({json.dumps(render.STYLE_ID)})"
                                  f".textContent = {json.dumps(self.css)};")

    def contextMenuEvent(self, event: QtGui.QContextMenuEvent) -> None:   # noqa: N802
        """Ein kurzes Menü: die Aktionen, die das Fenster der Seite gibt (Zurück,
        Vorwärts), Kopieren und Alles auswählen."""
        menu = QtWidgets.QMenu(self)
        menu.addActions(self.actions())
        menu.addSeparator()
        copy = menu.addAction("Kopieren", lambda: self.page().triggerAction(Page.WebAction.Copy))
        copy.setEnabled(self.page().hasSelection())
        menu.addAction("Alles auswählen", lambda: self.page().triggerAction(Page.WebAction.SelectAll))
        menu.exec(event.globalPos())
        menu.deleteLater()
