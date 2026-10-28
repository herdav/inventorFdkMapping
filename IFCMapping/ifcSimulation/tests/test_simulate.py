"""
The simulation tests against testanlage.json: the hand-written twin of the
enriched IFC, the same 26 components.  The section insulator ST_AD is an
IfcSwitchingDevice / SWITCHDISCONNECTOR as the catalogue maps OBJ_FS_27,
but without a knife ("Trennmesser eingebaut" = FALSE), as the mapping
writes it: `insulating`, no position, never conducts.

    python -m unittest ifcSimulation.tests.test_simulate      (from IFCMapping/)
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
    return INDEX.by_name[name]["gid"]


def sector(name: str) -> str:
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
        """S_4 open takes sector B off tension although FD_A next to it is
        live: the separator between them is a switching device by class
        but has no knife, so it has no position and never bridges,
        whatever a state says about it."""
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
        """One row per combination of the switching devices, in counting
        order: all open first, all closed last.  The separator without a
        knife has no position and so no column."""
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
