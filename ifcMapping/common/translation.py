"""
translation — die eigenen Texte von Qt auf Deutsch: die Standardknöpfe von
QMessageBox und QDialogButtonBox (Ja, Nein, Abbrechen, OK, Speichern,
Verwerfen, Schliessen), die Kontextmenüs der Textfelder (Kopieren, Einfügen,
Alles auswählen), die Namen der Tasten (Strg) und die Dialoge, die Qt selbst
zeichnet; dazu die Texte von QtWebEngine, der Ansicht der Hilfe (Zurück,
Kopieren, Alles auswählen).

Qt bringt die Übersetzungen als qtbase_de.qm und qtwebengine_de.qm in seinem
Übersetzungsordner mit, bei PySide6 unter PySide6/translations.  Gelesen
werden sie in Schweizer Schreibweise wie der Rest der Oberfläche: jedes ß als
ss.  Fehlt eine Datei, bleibt es dort still beim Englischen.  Die App und die
drei eigenständigen Fenster rufen install_translations(app) gleich nach dem
Anlegen der Anwendung auf.
"""

from __future__ import annotations

from PySide6 import QtCore

CATALOGUES = ("qtbase_de", "qtwebengine_de")    # die Texte von QtCore, QtGui, QtWidgets und von QtWebEngine

_installed: list[QtCore.QTranslator] = []   # hält die eingesetzten Übersetzer, solange die Anwendung läuft


class SwissTranslator(QtCore.QTranslator):
    """Eine Übersetzung von Qt in Schweizer Schreibweise: ss statt ß."""

    def translate(self, context: str, source: str, disambiguation: str | None = None,
                  n: int = -1) -> str | None:
        """Der Text aus der Übersetzung, mit ss statt ß.  None, wo sie ihn nicht kennt:
        Ein leerer Text gälte für Qt als Übersetzung, None lässt Qt den nächsten
        Übersetzer fragen und sonst den englischen Text nehmen."""
        text = super().translate(context, source, disambiguation, n)
        return text.replace("ß", "ss") if text else None


def translations_folder() -> str:
    """Der Ordner, in dem Qt seine Übersetzungen mitbringt."""
    return QtCore.QLibraryInfo.path(QtCore.QLibraryInfo.LibraryPath.TranslationsPath)


def install_translations(app: QtCore.QCoreApplication) -> bool:
    """Setzt jede Übersetzung aus CATALOGUES in der Anwendung ein, die da ist und
    lädt, damit Qt seine eigenen Texte deutsch schreibt.  False, wenn keine lädt;
    dann bleiben sie englisch, ohne Meldung.  Ein zweiter Aufruf setzt nichts
    doppelt ein."""
    if any(translator.parent() is app for translator in _installed):
        return True
    for catalogue in CATALOGUES:
        translator = SwissTranslator()
        if translator.load(catalogue, translations_folder()):
            translator.setParent(app)
            app.installTranslator(translator)
            _installed.append(translator)
    return any(translator.parent() is app for translator in _installed)
