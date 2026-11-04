"""
translation — die eigenen Texte von Qt auf Deutsch: die Standardknöpfe von
QMessageBox und QDialogButtonBox (Ja, Nein, Abbrechen, OK, Speichern,
Verwerfen, Schliessen), die Kontextmenüs der Textfelder (Kopieren, Einfügen,
Alles auswählen), die Namen der Tasten (Strg) und die Dialoge, die Qt selbst
zeichnet.

Qt bringt die Übersetzung als qtbase_de.qm in seinem Übersetzungsordner mit,
bei PySide6 unter PySide6/translations.  Gelesen wird sie in Schweizer
Schreibweise wie der Rest der Oberfläche: jedes ß als ss.  Fehlt die Datei,
bleibt es still beim Englischen.  Die App und die drei eigenständigen Fenster
rufen install_translations(app) gleich nach dem Anlegen der Anwendung auf.
"""

from __future__ import annotations

from PySide6 import QtCore

CATALOGUE = "qtbase_de"                 # die Texte von QtCore, QtGui und QtWidgets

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
    """Setzt qtbase_de in der Anwendung ein, damit Qt seine eigenen Texte deutsch
    schreibt.  False, wenn die Datei fehlt oder nicht lädt; dann bleiben sie
    englisch, ohne Meldung.  Ein zweiter Aufruf setzt nichts doppelt ein."""
    if any(translator.parent() is app for translator in _installed):
        return True
    translator = SwissTranslator()
    if not translator.load(CATALOGUE, translations_folder()):
        return False
    translator.setParent(app)
    app.installTranslator(translator)
    _installed.append(translator)
    return True
