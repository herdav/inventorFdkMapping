"""
translation: die eigenen Texte von Qt auf Deutsch.  Das sind die Standardknöpfe von
QMessageBox und QDialogButtonBox (Ja, Nein, Abbrechen, OK, Speichern, Verwerfen,
Schliessen), die Kontextmenüs der Textfelder (Kopieren, Einfügen, Alles auswählen),
die Namen der Tasten (Strg) und die Dialoge, die Qt selbst zeichnet.  Dazu kommen
die Texte von QtWebEngine in der Ansicht der Hilfe (Zurück, Kopieren, Alles auswählen).

Qt bringt die Übersetzungen als qtbase_de.qm und qtwebengine_de.qm mit, bei PySide6
unter PySide6/translations.  Gelesen werden sie in Schweizer Schreibweise wie der
Rest der Oberfläche: jedes ß als ss.  Fehlt eine Datei, bleiben diese Texte still
englisch.  Die App und die drei eigenständigen Fenster rufen install_translations(app)
gleich nach dem Anlegen der Anwendung auf.
"""

from __future__ import annotations

from PySide6 import QtCore

CATALOGUES = ("qtbase_de", "qtwebengine_de")    # die Texte von QtCore, QtGui, QtWidgets und von QtWebEngine

_installed: list[QtCore.QTranslator] = []   # hält die eingesetzten Übersetzer, solange die Anwendung läuft


class SwissTranslator(QtCore.QTranslator):
    """Eine Übersetzung von Qt in Schweizer Schreibweise: ss statt ß."""

    def translate(self, context: str, source: str, disambiguation: str | None = None,
                  n: int = -1) -> str | None:
        """Der Text aus der Übersetzung, mit ss statt ß.  None, wo sie ihn nicht kennt.
        Ein leerer Text gälte für Qt als Übersetzung.  Bei None fragt Qt den nächsten
        Übersetzer, sonst nimmt es den englischen Text."""
        text = super().translate(context, source, disambiguation, n)
        return text.replace("ß", "ss") if text else None


def translations_folder() -> str:
    """Der Ordner, in dem Qt seine Übersetzungen mitbringt."""
    return QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)


def install_translations(app: QtCore.QCoreApplication) -> bool:
    """Setzt jede Übersetzung aus CATALOGUES ein, die sich laden lässt.  False, wenn
    keine lädt; dann bleiben die Texte von Qt still englisch.  Ein zweiter Aufruf
    setzt nichts doppelt ein."""
    if any(translator.parent() is app for translator in _installed):
        return True
    for catalogue in CATALOGUES:
        translator = SwissTranslator()
        if translator.load(catalogue, translations_folder()):
            translator.setParent(app)
            app.installTranslator(translator)
            _installed.append(translator)
    return any(translator.parent() is app for translator in _installed)
