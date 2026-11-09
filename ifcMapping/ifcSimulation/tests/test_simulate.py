"""
Die Simulationstests gegen testanlage.json: das von Hand geschriebene Abbild
des angereicherten IFC mit denselben 26 Bauteilen. Der Streckentrenner ST_AD
ist ein IfcSwitchingDevice / SWITCHDISCONNECTOR wie im Katalog OBJ_FS_27. Er
hat aber kein Messer («Trennmesser eingebaut» = FALSE), so wie das Mapping ihn
schreibt: `insulating`, keine Stellung, leitet nie.

    python -m unittest ifcSimulation.tests.test_simulate      (aus ifcMapping/)
"""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))

from ifcSimulation.graph import default_state          # noqa: E402
from ifcSimulation.model import Index, natural_key     # noqa: E402
from ifcSimulation.simulate import (DEAD, LIVE, MAX_COMBINED, OUTSIDE,  # noqa: E402
                              combinations, islands, row_of, simulate)

MODEL = json.loads((HERE / "testanlage.json").read_text(encoding="utf-8"))
INDEX = Index(MODEL)


def by_name(name: str) -> str:
    """Die gid des Elements mit dieser Bezeichnung."""
    return INDEX.by_name[name]["gid"]


def sector(name: str) -> str:
    """Die gid des Sektors mit diesem Namen."""
    return next(s["gid"] for s in INDEX.sectors if s["name"] == name)


class SimulateTests(unittest.TestCase):

    def test_default_state_all_sectors_live(self):
        sim = simulate(INDEX, default_state(MODEL))
        for s in "ABC":
            self.assertEqual(sim.sector_state[sector("Sektor " + s)], LIVE, "Sektor " + s)

    def test_s2_open_isolates_only_sector_a(self):
        state = {**default_state(MODEL), by_name("S_2"): "open"}
        sim = simulate(INDEX, state)
        self.assertEqual(sim.sector_state[sector("Sektor A")], DEAD)
        self.assertEqual(sim.sector_state[sector("Sektor B")], LIVE)
        self.assertEqual(sim.sector_state[sector("Sektor C")], LIVE)
        self.assertEqual(sim.element_state[by_name("FD_A")], DEAD)

    def test_separator_without_knife_never_conducts(self):
        """S_4 offen nimmt Sektor B ausser Spannung, obwohl FD_A daneben unter
        Spannung steht. Der Trenner dazwischen ist der Klasse nach ein Schaltgerät.
        Er hat aber kein Messer, also keine Stellung. Er überbrückt nie, egal was
        ein Zustand über ihn sagt."""
        separator = INDEX.by_name["ST_AD"]
        self.assertEqual(separator["class"], "IfcSwitchingDevice")
        self.assertTrue(separator["insulating"])
        self.assertFalse(separator["switchable"])
        self.assertNotIn(by_name("ST_AD"), [e["gid"] for e in INDEX.switchable()])
        off = {**default_state(MODEL), by_name("S_4"): "open"}
        self.assertEqual(simulate(INDEX, off).sector_state[sector("Sektor B")], DEAD)
        self.assertEqual(simulate(INDEX, off).element_state[by_name("FD_A")], LIVE)
        bridged = {**off, by_name("ST_AD"): "closed"}
        self.assertEqual(simulate(INDEX, bridged).element_state[by_name("FD_B")], DEAD,
                         "ein Streckentrenner leitet nie, auch nicht mit einer Stellung im Szenario")

    def test_feed_bay_open_kills_everything(self):
        state = {**default_state(MODEL), by_name("S_1"): "open"}
        sim = simulate(INDEX, state)
        for s in "ABC":
            self.assertEqual(sim.sector_state[sector("Sektor " + s)], DEAD)
        self.assertEqual(sim.element_state[by_name("SS_1")], DEAD)

    def test_control_network_carries_no_tension(self):
        sim = simulate(INDEX, default_state(MODEL))
        self.assertEqual(sim.element_state[by_name("SA_1")], OUTSIDE)
        self.assertEqual(sim.element_state[by_name("MA_1")], OUTSIDE)

    def test_no_islands(self):
        self.assertEqual(islands(INDEX), [])

    def test_logic_table_has_every_combination_once(self):
        """Eine Zeile pro Kombination der Schaltgeräte, in Zählreihenfolge: zuerst
        alles offen, zuletzt alles geschlossen.  Der Trenner ohne Messer hat keine
        Stellung und darum keine Spalte."""
        devices, states = combinations(INDEX)
        names = [d["name"] for d in devices]
        self.assertEqual(names, sorted(names, key=natural_key))
        self.assertNotIn("ST_AD", names)
        self.assertEqual(len(states), 2 ** len(devices))
        self.assertEqual(len({tuple(sorted(s.items())) for s in states}), len(states))
        self.assertEqual(set(states[0].values()), {"open"})
        self.assertEqual(set(states[-1].values()), {"closed"})
        for number, state in enumerate(states):
            self.assertEqual(row_of(devices, state), number)
        for s in "ABC":
            self.assertEqual(simulate(INDEX, states[0]).sector_state[sector("Sektor " + s)], DEAD)
            self.assertEqual(simulate(INDEX, states[-1]).sector_state[sector("Sektor " + s)], LIVE)

    def test_logic_table_refuses_too_many_devices(self):
        many = Index({"elements": [{"gid": f"g{i}", "name": f"S_{i}", "switchable": True}
                                   for i in range(MAX_COMBINED + 1)]})
        with self.assertRaises(ValueError):
            combinations(many)


if __name__ == "__main__":
    unittest.main()
