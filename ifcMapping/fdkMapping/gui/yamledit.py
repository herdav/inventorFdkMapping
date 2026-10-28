"""
PlantYamlEditor: plant.yaml als Text, mit Syntaxprüfung vor dem Speichern.
Die Abschnitte control, drives und assembly werden von Hand geschrieben,
hier werden sie geschrieben.
"""

from __future__ import annotations

from common.editor import TextFileEditor, yaml_validator


class PlantYamlEditor(TextFileEditor):
    """Der Texteditor für plant.yaml mit YAML-Prüfung."""

    def __init__(self) -> None:
        super().__init__(validator=yaml_validator,
                         placeholder="Noch keine plant.yaml. Schritt 1 erzeugt sie "
                                     "aus der Zeichnung.",
                         save_text="plant.yaml speichern")
