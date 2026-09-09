"""
Step 1 on the example drawing: the extraction and the derivation must keep
producing the plant.yaml that fdkMapping was built against.

tests/fixtures/testanlage.dxf is the drawing of the example switching post
reduced to what the reader needs, the layer table and the entities;
testanlage.edits.json next to it holds the manual settings of that project
(the sector keys A, B, C).  tests/fixtures/plant.yaml is what dxfSchema
derived from them.  When a change in dxfSchema shifts the result, this is
where it shows.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

import yaml

from common.report import Report, silent_sink
from dxfSchema.conventions import Conventions
from dxfSchema.export.outputs import write_outputs
from dxfSchema.export.plantyaml import plant_yaml
from dxfSchema.pipeline import load_schema
from dxfSchema.status import open_items

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DXF = FIXTURES / "testanlage.dxf"
EDITS = FIXTURES / "testanlage.edits.json"
EXPECTED = FIXTURES / "plant.yaml"
DRAWN = ("feeds", "connections", "default_states", "sectors")   # what the drawing decides


class DrawingRegression(unittest.TestCase):

    @classmethod
    def setUpClass(cls) -> None:
        cls.report = Report(sink=silent_sink)
        cls.schema = load_schema(DXF, EDITS, cls.report, None, Conventions())
        cls.expected = yaml.safe_load(EXPECTED.read_text(encoding="utf-8"))
        cls.derived = yaml.safe_load(plant_yaml(cls.schema, {}, None, EDITS.name))

    def test_the_drawing_is_read_completely(self) -> None:
        self.assertEqual(len(self.schema.switches), 4)
        self.assertEqual(len(self.schema.separators), 1)
        self.assertEqual(len(self.schema.sectors), 3)
        self.assertEqual(open_items(self.schema), [], "every link is set")
        self.assertFalse(self.report.errors, self.report.errors)

    def test_plant_yaml_matches_the_fixture(self) -> None:
        for section in DRAWN:
            self.assertEqual(self.derived[section], self.expected[section], section)
        self.assertEqual(self.derived["plant"]["name"], self.expected["plant"]["name"])
        self.assertEqual(self.derived["plant"].get("chainage"), self.expected["plant"].get("chainage"))

    def test_edits_decide_the_sector_keys(self) -> None:
        """The layer names say Cyan, Magenta, Grün; the keys A, B, C are a
        manual setting and must survive every read."""
        keys = {self.schema.sector_key(sec) for sec in self.schema.sectors}
        self.assertEqual(keys, {"A", "B", "C"})
        for sec in self.schema.sectors:
            self.assertTrue(sec.key.edited, sec.id)

    def test_outputs_are_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            written = write_outputs(self.schema, Path(tmp), Report(sink=silent_sink), EDITS.name)
            names = {p.name for p in written}
            self.assertLessEqual({"schema.json", "schema.svg", "bericht.md"}, names)
            data = json.loads((Path(tmp) / "schema.json").read_text(encoding="utf-8"))
            self.assertIn("switches", data)
            self.assertIn("<svg", (Path(tmp) / "schema.svg").read_text(encoding="utf-8")[:200])


if __name__ == "__main__":
    unittest.main()
