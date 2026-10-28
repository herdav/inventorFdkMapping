"""
Schritt 1 an den Beispielzeichnungen: Herauslösen und Herleiten müssen
weiterhin die plant.yaml ergeben, gegen die fdkMapping gebaut wurde.

tests/fixtures/testanlage.dxf ist die Zeichnung des Beispiel-Schaltpostens,
reduziert auf das, was der Leser braucht, die Layertabelle und die Entities,
dazu ein Text SPL_1 an der Speiseleitung; testanlage.edits.json daneben
enthält die manuellen Setzungen dieses Projekts (die Sektorschlüssel A, B, C).
tests/fixtures/plant.yaml ist, was dxfSchema daraus hergeleitet hat.  Wenn
eine Änderung in dxfSchema das Ergebnis verschiebt, zeigt es sich hier.

tests/fixtures/zweigeruest.dxf ist ein Posten mit zwei Gerüsten: zwei
Sammelschienen, ein von beiden gespeister Sektor, ein schräger Streckentrenner
zwischen zwei Stichen, eine doppelt verwendete Schalterbeschriftung und ein
Speisefeld am zweiten Gerüst, das die Setzungen zum Abgang erklären.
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
from dxfSchema.export.plantyaml import export_plant_yaml, plant_yaml
from dxfSchema.model import OPEN, ROLE_FEED, ROLE_OUT, label_adds
from dxfSchema.pipeline import load_schema
from dxfSchema.simulate import reset_states, simulate
from dxfSchema.status import OPEN_LEVELS, open_items, sector_status

FIXTURES = Path(__file__).resolve().parent / "fixtures"
DXF = FIXTURES / "testanlage.dxf"
EDITS = FIXTURES / "testanlage.edits.json"
EXPECTED = FIXTURES / "plant.yaml"
DRAWN = ("feeds", "connections", "default_states", "sectors")   # was die Zeichnung entscheidet
TWO_FRAMES = FIXTURES / "zweigeruest.dxf"
TWO_FRAMES_EDITS = FIXTURES / "zweigeruest.edits.json"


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
        self.assertEqual(self.schema.busbar_names(), ["SS_1"])
        self.assertEqual(open_items(self.schema), [], "every link is set")
        self.assertFalse(self.report.errors, self.report.errors)

    def test_plant_yaml_matches_the_fixture(self) -> None:
        for section in DRAWN:
            self.assertEqual(self.derived[section], self.expected[section], section)
        self.assertEqual(self.derived["plant"]["name"], self.expected["plant"]["name"])
        self.assertEqual(self.derived["plant"].get("chainage"), self.expected["plant"].get("chainage"))
        self.assertNotIn("ports", self.derived, "no loose port in a one-frame post")

    def test_the_feeder_line_is_a_part_of_its_own(self) -> None:
        """Ein Text SPL_1 am Leiter oberhalb des Speisefelds benennt die
        Speiseleitung: Die Einspeisung wandert auf ihren freien Port, und sie
        liefert auf das Feld.  Der Anlagenname kommt weiterhin aus dem anderen Text."""
        s = self.schema
        s1 = s.switch("S_1")
        self.assertEqual(s.line_name(s1), "SPL_1")
        self.assertEqual(s1.line.source, "org")
        self.assertIsNone(s.line_name(s.switch("S_2")), "a bay has no feeder line")
        self.assertEqual(self.derived["feeds"], ["SPL_1.in"])
        self.assertIn(["SPL_1.out", "S_1.in"], self.derived["connections"])
        self.assertEqual(s.plant_name(), "SP 1")
        self.assertTrue(simulate(s).switches["S_1"], "fed through the line")

    def test_every_busbar_is_a_sector(self) -> None:
        """Der Sammelschienensektor: die Sammelschiene und die Felder daran als
        Mitglieder, der abgehende Port des Speisefelds als Einspeisung, die
        Einspeisefarbe als Darstellungsfarbe (der Katalog will die Farbe des Schemas)."""
        bus = self.derived["sectors"]["SS_1"]
        self.assertTrue(bus["busbar"])
        self.assertEqual(bus["members"], ["SS_1", "S_2", "S_3", "S_4"])
        self.assertEqual(bus["source"], "S_1.out")
        self.assertEqual(bus["colour"], Conventions().busbar_colour)
        self.assertEqual(bus["long_name"], "Sektor SS_1")

    def test_a_separator_has_no_position(self) -> None:
        """Ein Streckentrenner leitet nie: Für ihn wird keine Grundstellung
        geschrieben, und die Simulation hält Sektor A und B mit offenem S_4
        getrennt, obwohl der Trenner zwischen ihnen sitzt."""
        self.assertEqual(self.derived["default_states"], {})
        s = self.schema
        s.switch("S_4").state = OPEN
        try:
            sim = simulate(s)
            live = {s.sector_key(sec): sim.sectors[sec.id] for sec in s.sectors}
            self.assertEqual(live, {"A": True, "B": False, "C": True})
        finally:
            reset_states(s)

    def test_edits_decide_the_sector_keys(self) -> None:
        """Die Layernamen sagen Cyan, Magenta, Grün; die Schlüssel A, B, C sind eine
        manuelle Setzung und müssen jedes Lesen überstehen."""
        keys = {self.schema.sector_key(sec) for sec in self.schema.sectors}
        self.assertEqual(keys, {"A", "B", "C"})
        for sec in self.schema.sectors:
            self.assertTrue(sec.key.edited, sec.id)

    def test_a_label_in_brackets_only_when_it_adds_something(self) -> None:
        """Der Layer sagt Grün, der Schlüssel ist Gruen: «Sektor Gruen» braucht kein
        «(Grün)».  Ein Schlüssel, den die Beschriftung nicht buchstabiert, behält
        seine Klammer."""
        self.assertFalse(label_adds("Grün", "Sektor Gruen"))
        self.assertFalse(label_adds("Cyan", "Sektor Cyan"))
        self.assertTrue(label_adds("Cyan", "Sektor A"))
        for sec in self.schema.sectors:
            self.assertEqual(self.schema.sector_caption(sec), self.schema.sector_long_name(sec),
                             "label and key are set by hand to the same word")

    def test_outputs_are_written(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            written = write_outputs(self.schema, Path(tmp), Report(sink=silent_sink), EDITS.name)
            names = {p.name for p in written}
            self.assertLessEqual({"schema.json", "schema.svg", "bericht.md"}, names)
            data = json.loads((Path(tmp) / "schema.json").read_text(encoding="utf-8"))
            self.assertIn("switches", data)
            self.assertEqual(data["switches"][0]["line"]["value"], "SPL_1")
            self.assertEqual([b["key"] for b in data["busbar_sectors"]], ["SS_1"])
            self.assertTrue(all(sep["insulating"] for sep in data["separators"]))
            self.assertIn("<svg", (Path(tmp) / "schema.svg").read_text(encoding="utf-8")[:200])


class TwoFrames(unittest.TestCase):
    """Ein Posten mit zwei Gerüsten.  Jede Tatsache unten ist eine, die die
    Zeichnung mit einem Gerüst nicht zeigen kann; die Fixture wurde aus einer
    echten Zeichnung reduziert, darum ist auch die Schlampigkeit darin (lose
    Stiche, eine doppelte Beschriftung) echt."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.messages: list[tuple[str, str]] = []
        cls.report = Report(sink=lambda level, text: cls.messages.append((level, text)))
        cls.schema = load_schema(TWO_FRAMES, TWO_FRAMES_EDITS, cls.report, None, Conventions())
        cls.plant = yaml.safe_load(plant_yaml(cls.schema, {}, None, TWO_FRAMES_EDITS.name))
        cls.pairs = {tuple(c) for c in cls.plant["connections"]}

    def names(self) -> list[str]:
        """Die Namen aller Schalter in der Reihenfolge der Zeichnung."""
        return [self.schema.switch_name(sw) for sw in self.schema.switches]

    def test_two_busbars_counted_from_the_left(self) -> None:
        s = self.schema
        self.assertEqual(s.busbar_names(), ["SS_1", "SS_2"])
        self.assertLess(s.busbars[0]["a"][0], s.busbars[1]["a"][0])
        self.assertEqual([s.switch_name(sw) for sw in s.switches_on(0)], ["S_1", "S_2", "S_3", "S_4"])
        self.assertEqual([s.switch_name(sw) for sw in s.switches_on(1)], ["S_5", "S_6", "S_7", "S_8"])

    def test_every_switch_hangs_on_its_own_busbar(self) -> None:
        self.assertIn(("SS_1.out2", "S_2.in"), self.pairs)
        self.assertIn(("SS_2.out5", "S_5.in"), self.pairs)
        self.assertIn(("SS_2.out7", "S_7.in"), self.pairs)
        second = {"S_5.in", "S_6.in", "S_7.in", "S_8.in"}
        self.assertFalse([c for c in self.pairs if c[0].startswith("SS_1.") and c[1] in second])
        # die Hinweise zum Versatz vergleichen mit der eigenen Sammelschiene des Schalters, nicht der ersten
        beside = [t for _, t in self.messages if "neben der Sammelschiene" in t]
        self.assertTrue(beside, "the drawing is a little off, the notes say so")
        self.assertFalse([t for t in beside if "0.5" in t],
                         "the second frame sits on its own busbar, not half a unit off SS_1")

    def test_a_sector_fed_from_both_frames_names_both_feeds(self) -> None:
        """Zweiseitige Speisung: Jedes speisende Feld wird ein Speiseport des
        Sektors, so bekommt das Modell ein IfcRelAssignsToProduct pro Seite."""
        s = self.schema
        sector_c = next(sec for sec in s.sectors if s.sector_key(sec) == "C")
        self.assertEqual([s.switch_name(sw) for sw in s.fed_by(sector_c)], ["S_3", "S_7"])
        level, text = sector_status(s, sector_c)
        self.assertNotIn(level, OPEN_LEVELS, text)
        self.assertEqual(self.plant["sectors"]["C"]["source"], ["S_3.out", "S_7.out"])
        self.assertEqual(self.plant["sectors"]["A"]["source"], "S_2.out", "one feed stays a scalar")
        self.assertIn(("S_7.out", "FD_C.feed"), self.pairs)

    def test_the_second_frame_is_a_busbar_sector_fed_through_its_bays(self) -> None:
        """SS_2 hat kein eigenes Speisefeld: Die Spannung erreicht sie über die
        Felder, deren Sektoren auch vom ersten Gerüst gespeist werden, darum wird
        der Sammelschienensektor an ihren eingehenden Ports geschaltet."""
        sectors = self.plant["sectors"]
        self.assertEqual(sectors["SS_1"]["source"], "S_1.out")
        self.assertEqual(sectors["SS_1"]["members"], ["SS_1", "S_2", "S_3", "S_4"])
        self.assertEqual(sectors["SS_2"]["source"], ["S_6.in", "S_7.in"])
        self.assertEqual(sectors["SS_2"]["members"], ["SS_2", "S_5", "S_6", "S_7", "S_8"],
                         "the outgoing supply bay is a member too")
        self.assertTrue(all(sectors[k]["busbar"] for k in ("SS_1", "SS_2")))
        self.assertTrue(simulate(self.schema).busbars["SS_2"])

    def test_the_diagonal_insulator_is_read_along_its_axis(self) -> None:
        s = self.schema
        names = {s.separator_name(sep): sep for sep in s.separators}
        self.assertEqual(set(names), {"ST_A-B", "ST_C-B"}, "keys joined by a hyphen")
        diagonal = names["ST_C-B"]
        self.assertEqual(diagonal.a.source, "org", "both sides come from the drawing")
        self.assertEqual((s.sector_key(s.sector(diagonal.a.org)),
                          s.sector_key(s.sector(diagonal.b.org))), ("C", "B"))
        self.assertEqual(self.plant["default_states"], {}, "an insulator has no position")

    def test_an_outgoing_supply_is_no_feed(self) -> None:
        s = self.schema
        s8 = s.switch("S_8")
        self.assertEqual(s.switch_role(s8), ROLE_OUT)
        self.assertEqual(s8.role.org, ROLE_FEED, "the drawing alone would call it a feed")
        self.assertEqual(self.plant["feeds"], ["S_1.in"], "no feeder line text in this drawing")
        self.assertEqual(self.plant["ports"], ["S_8.out"], "the far terminal keeps its port")
        self.assertIn(("SS_2.out8", "S_8.in"), self.pairs)
        self.assertTrue(simulate(s).switches["S_8"], "closed and fed backwards through sector C")
        for ident in ("S_5", "S_2_2", "S_7"):        # ids sind die Namen der Zeichnung
            s.switch(ident).state = OPEN
        try:
            self.assertFalse(simulate(s).switches["S_8"], "nothing reaches the second busbar")
        finally:
            reset_states(s)

    def test_a_template_drive_of_a_vanished_switch_is_dropped(self) -> None:
        """Die vorherige plant.yaml nannte noch den Antrieb von S_2_2; nach der
        Umbenennung in S_6 hat dieser Eintrag keinen Schalter und darf nicht
        zurückkommen."""
        with tempfile.TemporaryDirectory() as tmp:
            template = Path(tmp) / "plant-0.yaml"
            template.write_text("drives:\n  S_1:\n  S_2_2:\n  S_6:\n", encoding="utf-8")
            target = Path(tmp) / "config" / "plant.yaml"
            export_plant_yaml(self.schema, target, Report(sink=silent_sink), template,
                              TWO_FRAMES_EDITS.name)
            plant = yaml.safe_load(target.read_text(encoding="utf-8"))
        self.assertEqual(list(plant["drives"]), ["S_1", "S_6"])

    def test_a_duplicated_label_is_reported_and_renamed(self) -> None:
        self.assertEqual(self.names(), ["S_1", "S_2", "S_3", "S_4", "S_5", "S_6", "S_7", "S_8"])
        self.assertEqual(self.schema.switch("S_2_2").name.org, "S_2_2", "the drawing labels it 2 as well")
        warnings = [t for level, t in self.messages if level == "warn"]
        self.assertTrue(any("kommt 2-mal vor" in t for t in warnings), warnings)
        self.assertEqual(open_items(self.schema), [])
        self.assertFalse(self.report.errors, self.report.errors)


if __name__ == "__main__":
    unittest.main()
