"""
PlantYamlEditor: plant.yaml as text, with a syntax check before saving.
The sections control, drives and assembly are hand-written, this is where
they get written.
"""

from __future__ import annotations

from common.editor import TextFileEditor, yaml_validator


class PlantYamlEditor(TextFileEditor):

    def __init__(self) -> None:
        super().__init__(validator=yaml_validator,
                         placeholder="Noch keine plant.yaml. Schritt 1 erzeugt sie "
                                     "aus der Zeichnung.",
                         save_text="plant.yaml speichern")
