"""
The contracts between the three packages, as tests.  ARCHITECTURE.md names
them; this file makes sure nobody breaks one without noticing.

    plant.yaml    written by dxfSchema, read by fdkMapping
    model.json    written by fdkMapping, read by ifcSimulation (ifcSimulation-model/1)
    enriched IFC  written by fdkMapping, read by ifcSimulation
    variant.yaml  read by all three through their Conventions

Fixtures in tests/fixtures are real outputs of the schaltposten example,
small enough to live in the repository.  The IFC contract is tested on an
IFC built right here with ifcopenshell, and, when the local example project
is present, on the real chain end to end.

Run from the IFCMapping folder:  python -m unittest discover
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

import yaml

from common.report import Report, silent_sink
from common.variant import find_variants
from dxfSchema.conventions import Conventions as DrawingConventions
from fdkMapping.config import (MAPPING_COLUMNS, load_mapping, load_plant, lookup_type,
                               of_sector, sources_of, split_counter)
from fdkMapping.conventions import Conventions as MappingConventions
from fdkMapping import modeljson as writer
from ifcSimulation import modeljson as reader
from ifcSimulation.conventions import Conventions as SimConventions
from ifcSimulation.graph import default_state
from ifcSimulation.gui.inspector import path_to
from ifcSimulation.ids import parse_ids, run_ids
from ifcSimulation.ifc import read_ifc
from ifcSimulation.model import Index
from ifcSimulation.simulate import DEAD, LIVE, simulate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURES = HERE / "fixtures"
EXAMPLE = ROOT / "projects" / "Testanlage-1"

# The top-level sections of plant.yaml.  dxfSchema writes the first six
# from the drawing (ports only when a supply bay leaves the sheet as an
# outgoing line) and carries the last three over (or derives them);
# fdkMapping reads what it needs from them and nothing else.
PLANT_SECTIONS = {"plant", "feeds", "connections", "ports", "default_states", "sectors",
                  "control", "drives", "assembly"}
PLANT_REQUIRED = PLANT_SECTIONS - {"ports"}
PORT_ID = re.compile(r"^[A-Za-z0-9_\-]+\.[A-Za-z0-9_]+$")      # ST_Cyan-Gruen.p1


def variant():
    found = [v for v in find_variants() if v.id == "schaltposten"]
    return found[0] if found else None


# ── plant.yaml ───────────────────────────────────────────────────────────

class PlantYamlContract(unittest.TestCase):

    def setUp(self) -> None:
        self.plant = load_plant(FIXTURES / "plant.yaml")

    def test_sections_are_the_agreed_ones(self) -> None:
        self.assertLessEqual(PLANT_REQUIRED, set(self.plant))
        self.assertLessEqual(set(self.plant), PLANT_SECTIONS)

    def test_fdkmapping_reads_only_agreed_sections(self) -> None:
        """Every plant.get("x") / plant["x"] in fdkMapping names a section
        dxfSchema writes."""
        read = set()
        for source in (ROOT / "fdkMapping").glob("*.py"):
            text = source.read_text(encoding="utf-8")
            read |= set(re.findall(r'plant\.get\("(\w+)"', text))
            read |= set(re.findall(r'plant\["(\w+)"\]', text))
        self.assertTrue(read, "fdkMapping reads nothing from plant.yaml?")
        self.assertLessEqual(read, PLANT_SECTIONS, f"unknown sections read: {read - PLANT_SECTIONS}")

    def test_conventions_agree_on_sections(self) -> None:
        self.assertLessEqual(set(DrawingConventions().kept_sections), PLANT_SECTIONS)
        self.assertLessEqual(set(MappingConventions().network_map), PLANT_SECTIONS)

    def test_wiring_uses_port_ids(self) -> None:
        for port in self.plant["feeds"]:
            self.assertRegex(port, PORT_ID)
        for a, b in self.plant["connections"]:
            self.assertRegex(a, PORT_ID)
            self.assertRegex(b, PORT_ID)
        for a, b in self.plant.get("control") or []:
            self.assertRegex(a, PORT_ID)
            self.assertRegex(b, PORT_ID)

    def test_sectors_carry_name_colour_source(self) -> None:
        """A sector names the ports it is switched at: `source` is one port
        id or a list of them.  A busbar sector (`busbar: true`) names its
        members and carries the feed colour as its Darstellungsfarbe."""
        busbars = 0
        for key, sector in self.plant["sectors"].items():
            self.assertEqual(sector["long_name"], DrawingConventions().long_name(key))
            self.assertTrue(sources_of(sector), key)
            for port in sources_of(sector):
                self.assertRegex(port, PORT_ID)
            self.assertRegex(sector["colour"], r"^#[0-9a-fA-F]{6}$")
            if sector.get("busbar"):
                busbars += 1
                self.assertEqual(sector["colour"], DrawingConventions().busbar_colour)
                self.assertIn(key, sector["members"], "the busbar is a member of its own sector")
        self.assertEqual(busbars, 1, "one frame, one busbar sector")
        self.assertEqual(sources_of({"source": "S_1.out"}), ["S_1.out"])
        self.assertEqual(sources_of({"source": ["S_3.out", "S_7.out"]}), ["S_3.out", "S_7.out"])
        self.assertEqual(sources_of({"sources": ["S_3.out"]}), ["S_3.out"], "an older spelling")
        self.assertEqual(sources_of({}), [])

    def test_default_states_name_open_devices(self) -> None:
        for name, state in self.plant["default_states"].items():
            self.assertEqual(str(state).lower(), "open", name)


class LoosePortsContract(unittest.TestCase):
    """Contract A `ports` and Contract C `feeds` (R8): every connected port
    is SOURCEANDSINK, only the free ends carry a direction.  A terminal
    without a partner (the outgoing line of a supply bay) becomes a SINK
    port, the feed-in a SOURCE, and ifcSimulation does not mistake the one for
    the other."""

    def test_a_loose_port_is_a_sink_and_no_feed(self) -> None:
        import ifcopenshell
        import ifcopenshell.guid
        from fdkMapping.ports import build_ports

        f = ifcopenshell.file(schema="IFC4X3")

        def entity(cls, **kw):
            return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

        project = entity("IfcProject", Name="Test")
        site = entity("IfcSite", Name="Gelaende")
        entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
        switch = entity("IfcSwitchingDevice", Name="S_8", PredefinedType="SWITCHDISCONNECTOR")
        busbar = entity("IfcCableSegment", Name="SS_2", PredefinedType="BUSBARSEGMENT")
        entity("IfcRelContainedInSpatialStructure", RelatingStructure=site,
               RelatedElements=[switch, busbar])
        plant = {"feeds": ["SS_2.in"], "connections": [["SS_2.out8", "S_8.in"]],
                 "ports": ["S_8.out"]}
        ports, per_component, port_system = build_ports(
            f, {"S_8": switch, "SS_2": busbar}, plant, MappingConventions(),
            Report(sink=silent_sink))
        self.assertEqual(set(ports), {"SS_2.in", "SS_2.out8", "S_8.in", "S_8.out"})
        self.assertEqual(ports["S_8.out"].FlowDirection, "SINK")
        self.assertEqual(ports["SS_2.in"].FlowDirection, "SOURCE")
        self.assertEqual(ports["SS_2.out8"].FlowDirection, "SOURCEANDSINK", "connected: both ways")
        self.assertEqual(ports["S_8.in"].FlowDirection, "SOURCEANDSINK")
        self.assertEqual(len(per_component["S_8"]), 2, "the switch keeps two terminals")
        self.assertEqual(port_system["S_8.out"], MappingConventions().power)

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "loose.ifc"
            f.write(str(path))
            loaded = read_ifc(path, SimConventions(), with_geometry=False)
        self.assertEqual(loaded.model["feeds"], ["SS_2.in"],
                         "the untouched SINK is a dead end, not a feed")
        index = Index(loaded.model)
        sim = simulate(index, {})
        self.assertIn("S_8.out", sim.live, "closed, so the loose terminal is live")
        sim = simulate(index, {index.by_name["S_8"]["gid"]: "open"})
        self.assertNotIn("S_8.out", sim.live)


class NamingTolerance(unittest.TestCase):
    """What fdkMapping forgives in the names Inventor hands over, and what
    a position in plant.yaml becomes in model.json."""

    def test_a_counted_type_name_reads_as_its_base_type(self) -> None:
        mapping = {"Fahrdraht": {"fdk_id": "OBJ_FS_23"}, "Mast-2": {"fdk_id": "X"}}
        self.assertEqual(lookup_type(mapping, "Fahrdraht"), (mapping["Fahrdraht"], False))
        self.assertEqual(lookup_type(mapping, "Fahrdraht-3"), (mapping["Fahrdraht"], True))
        self.assertEqual(lookup_type(mapping, "Mast-2"), (mapping["Mast-2"], False), "exact wins")
        self.assertEqual(lookup_type(mapping, "Gestaenge"), (None, False))

    def test_a_further_piece_belongs_to_its_sector(self) -> None:
        for name, key in (("FD_A", "A"), ("FD_A_2", "A"), ("FD_A:2", "A"),
                          ("FD_1", "1"), ("FD_1:2", "1")):
            self.assertTrue(of_sector(name, key), name)
        for name, key in (("FD_AB", "A"), ("FD_11", "1"), ("FD_B", "A"), ("FD_A2", "A")):
            self.assertFalse(of_sector(name, key), name)
        self.assertEqual(split_counter("FD_A:2"), ("FD_A", 2))
        self.assertEqual(split_counter("FD_A"), ("FD_A", None))

    def test_a_plant_name_stands_for_its_first_piece(self) -> None:
        """The model may carry only counted pieces (FD_Blau:1, FD_Blau:2);
        plant.yaml speaks of FD_Blau, and that is the first piece."""
        from common.names import known_as, piece_names
        from fdkMapping.config import resolve_designation
        names = ["FD_Blau:2", "FD_Blau:1", "FD_Cyan:1", "FS_Blau", "S_1"]
        self.assertEqual(piece_names("FD_Blau", names), ["FD_Blau:1", "FD_Blau:2"])
        self.assertEqual(known_as("FD_Blau", names), "FD_Blau:1")
        self.assertEqual(known_as("FS_Blau", names), "FS_Blau", "the exact name wins")
        self.assertIsNone(known_as("FD_Gruen", names))
        self.assertIsNone(known_as("FD_Bla", names), "no prefix matching")
        model = {n: object() for n in names}
        element, actual = resolve_designation(model, "FD_Blau")
        self.assertIs(element, model["FD_Blau:1"])
        self.assertEqual(actual, "FD_Blau:1")
        self.assertEqual(resolve_designation(model, "FD_Gruen"), (None, "FD_Gruen"))

    def test_default_positions_belong_to_switching_devices_only(self) -> None:
        rows = {"S_1": {"switchable": "yes", "predefined_type": "SWITCHDISCONNECTOR"},
                "ST_AB": {"switchable": "no", "predefined_type": "SWITCHDISCONNECTOR"},
                "SS_1": {"switchable": "no", "predefined_type": "BUSBARSEGMENT"}}
        gids = {"S_1": "g1", "ST_AB": "g2", "SS_1": "g3"}
        conv = MappingConventions()
        plant = {"default_states": {"S_1": "open", "ST_AB": "closed", "SS_1": "open", "S_9": "open"}}
        self.assertEqual(writer.default_positions(plant, rows, gids, conv), {"g1": "open"},
                         "a separator without a knife has no position, an unknown name none either")
        plant = {"default_states": {"S_1": "closed", "ST_AB": "open"}}
        self.assertEqual(writer.default_positions(plant, rows, gids, conv), {},
                         "closed is the norm and is not written")


def build_proxy_ifc(path: Path) -> None:
    """An export the way Inventor and Revit hand it over: proxies typed
    '<assembly>:<type>' and named '<assembly>:<designation>:<id>', with a
    copied type (Fahrdraht-2), a counted occurrence (FD_A:2), an occurrence
    nobody renamed (Gestaenge:4) and a designation used twice (S_1)."""
    import ifcopenshell
    import ifcopenshell.guid

    f = ifcopenshell.file(schema="IFC4X3")

    def entity(cls, **kw):
        return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

    project = entity("IfcProject", Name="Test")
    site = entity("IfcSite", Name="Gelaende")
    entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
    types = {name: entity("IfcBuildingElementProxyType", Name=f"SP:{name}")
             for name in ("Fahrdraht", "Fahrdraht-2", "Gestaenge", "Leistungsschalter")}
    made = []
    for type_name, full_name in (("Fahrdraht", "SP:FD_A:101"), ("Fahrdraht-2", "SP:FD_A:2:102"),
                                 ("Gestaenge", "SP:Gestaenge:4:103"),
                                 ("Leistungsschalter", "SP:S_1:104"),
                                 ("Leistungsschalter", "SP:S_1:105")):
        element = entity("IfcBuildingElementProxy", Name=full_name)
        entity("IfcRelDefinesByType", RelatedObjects=[element], RelatingType=types[type_name])
        made.append(element)
    entity("IfcRelContainedInSpatialStructure", RelatingStructure=site, RelatedElements=made)
    f.write(str(path))


class InventoryContract(unittest.TestCase):
    """What the Modell tab of step 2 shows: the export before the mapping,
    typed and named the way Inventor hands it over."""

    def test_inventory_groups_types_and_judges_names(self) -> None:
        from fdkMapping.inventory import ERROR, NOTE, OK, WARN, read_inventory
        mapping = {"Fahrdraht": {"fdk_id": "OBJ_FS_23", "fdk_name": "Fahrdraht",
                                 "ifc_class": "IfcCableSegment", "predefined_type": "CONTACTWIRESEGMENT"},
                   "Leistungsschalter": {"fdk_id": "OBJ_FS_158", "fdk_name": "Leistungsschalter",
                                         "ifc_class": "IfcSwitchingDevice",
                                         "predefined_type": "SWITCHDISCONNECTOR"}}
        plant = {"feeds": ["S_1.in"], "connections": [["S_1.out", "FD_A.feed"], ["SS_9.out1", "S_1.in"]],
                 "sectors": {"A": {"source": "S_1.out"}}}
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "export.ifc"
            build_proxy_ifc(path)
            inv = read_inventory(path, mapping, plant, MappingConventions())
        groups = {g.revit_type: g for g in inv.groups}
        self.assertEqual(set(groups), {"Fahrdraht", "Fahrdraht-2", "Gestaenge", "Leistungsschalter"})
        self.assertEqual((groups["Fahrdraht"].status, groups["Fahrdraht"].via_base), (OK, False))
        self.assertEqual((groups["Fahrdraht-2"].status, groups["Fahrdraht-2"].via_base), (NOTE, True))
        self.assertEqual(groups["Gestaenge"].status, WARN, "not in mapping.csv")
        self.assertIn("OBJ_FS_23", groups["Fahrdraht-2"].target)
        by_name = {o.designation: o for g in inv.groups for o in g.occurrences}
        self.assertEqual(by_name["FD_A"].status, OK)
        self.assertEqual(by_name["FD_A"].wired, ["connections"])
        self.assertEqual(by_name["FD_A:2"].status, NOTE, "a further piece of FD_A")
        self.assertEqual(by_name["Gestaenge:4"].status, WARN, "never renamed in Inventor")
        self.assertEqual(by_name["S_1"].status, ERROR, "two occurrences share the designation")
        self.assertEqual(by_name["S_1"].wired, ["connections", "feeds", "sectors"])
        self.assertEqual(inv.missing, [("SS_9", "connections")])
        counts = inv.counts()
        self.assertEqual((counts["types"], counts["occurrences"], counts["unmapped"],
                          counts["via_base"], counts["duplicates"], counts["missing"]),
                         (4, 5, 1, 1, 2, 1))


class SecondFeederColour(unittest.TestCase):
    """A sector fed from two busbars names only the first bay as its
    originPort; the state lens still paints the second bay in the sector's
    colour, because its port is wired to the sector's contact wire.  The
    busbar between bays of several sectors stays plain."""

    def test_the_second_feeder_takes_the_sector_colour(self) -> None:
        import ifcopenshell
        import ifcopenshell.guid
        from ifcSimulation.lenses import Context, state_colour

        f = ifcopenshell.file(schema="IFC4X3")

        def entity(cls, **kw):
            return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

        def ports(owner, *specs):
            made = [entity("IfcDistributionPort", Name=n, FlowDirection=flow, SystemType="ELECTRICAL")
                    for n, flow in specs]
            entity("IfcRelNests", RelatingObject=owner, RelatedObjects=made)
            return made

        project = entity("IfcProject", Name="Test")
        site = entity("IfcSite", Name="Gelaende")
        entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
        bus = entity("IfcCableSegment", Name="SS_1", PredefinedType="BUSBARSEGMENT")
        s3 = entity("IfcSwitchingDevice", Name="S_3", PredefinedType="SWITCHDISCONNECTOR")
        s7 = entity("IfcSwitchingDevice", Name="S_7", PredefinedType="SWITCHDISCONNECTOR")
        s9 = entity("IfcSwitchingDevice", Name="S_9", PredefinedType="SWITCHDISCONNECTOR")
        wire = entity("IfcCableSegment", Name="FD_C", PredefinedType="CONTACTWIRESEGMENT")
        wire_d = entity("IfcCableSegment", Name="FD_D", PredefinedType="CONTACTWIRESEGMENT")
        entity("IfcRelContainedInSpatialStructure", RelatingStructure=site,
               RelatedElements=[bus, s3, s7, s9, wire, wire_d])
        bus_in, out3, out7, out9 = ports(bus, ("in", "SINK"), ("out3", "SOURCE"),
                                         ("out7", "SOURCE"), ("out9", "SOURCE"))
        in3, s3_out = ports(s3, ("in", "SINK"), ("out", "SOURCE"))
        in7, s7_out = ports(s7, ("in", "SINK"), ("out", "SOURCE"))
        in9, s9_out = ports(s9, ("in", "SINK"), ("out", "SOURCE"))
        (feed,) = ports(wire, ("feed", "SINK"))
        (feed_d,) = ports(wire_d, ("feed", "SINK"))
        for a, b in ((out3, in3), (out7, in7), (out9, in9), (s3_out, feed), (s7_out, feed), (s9_out, feed_d)):
            entity("IfcRelConnectsPorts", RelatingPort=a, RelatedPort=b)
        for name, member, origin, colour in (("Sektor C", wire, s3_out, "#1f96a8"),
                                             ("Sektor D", wire_d, s9_out, "#2f5fbf")):
            sector = entity("IfcSystem", Name=name)
            entity("IfcRelAssignsToGroup", RelatingGroup=sector, RelatedObjects=[member])
            entity("IfcRelAssignsToProduct", RelatingProduct=origin, RelatedObjects=[sector])
            value = f.create_entity("IfcPropertySingleValue", Name="Darstellungsfarbe Sektor",
                                    NominalValue=f.create_entity("IfcLabel", colour))
            entity("IfcRelDefinesByProperties", RelatedObjects=[sector],
                   RelatingPropertyDefinition=entity("IfcPropertySet", Name="OBJ_FS_86_SPEZ",
                                                     HasProperties=[value]))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "two_feeders.ifc"
            f.write(str(path))
            loaded = read_ifc(path, SimConventions(), with_geometry=False)
        index = Index(loaded.model)
        state: dict = {}
        ctx = Context(index, state, simulate(index, state), SimConventions())
        sector_c = next(s for s in index.sectors if s["name"] == "Sektor C")
        self.assertEqual(sector_c["originPort"], "S_3.out", "the first bay is the origin")
        self.assertIs(ctx.sector_of(index.by_name["S_3"]["gid"]), sector_c)
        self.assertIs(ctx.sector_of(index.by_name["S_7"]["gid"]), sector_c,
                      "the second bay is wired to the same contact wire")
        self.assertIsNone(ctx.sector_of(index.by_name["SS_1"]["gid"]),
                          "the busbar serves bays of two sectors")
        self.assertEqual(state_colour(index.by_name["S_7"], ctx)[0], "#1f96a8", "painted like S_3")
        self.assertEqual(state_colour(index.by_name["SS_1"], ctx)[0], SimConventions().colour_live)


class FeedAssignments(unittest.TestCase):
    """Contract C, R4 and the busbar sector: a sector fed from two frames
    gets one IfcRelAssignsToProduct per feed and is live from either side;
    the busbar sector carries Sammelschienenfunktion and is switched at the
    supply bay; the root system holds what lies upstream of the sectors."""

    def test_two_feeds_two_assignments(self) -> None:
        import ifcopenshell
        import ifcopenshell.guid
        from fdkMapping.checks import run_checks
        from fdkMapping.ports import build_ports
        from fdkMapping.systems import build_root_system, build_sectors

        f = ifcopenshell.file(schema="IFC4X3")

        def entity(cls, **kw):
            return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

        project = entity("IfcProject", Name="Test")
        site = entity("IfcSite", Name="Gelaende")
        entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
        made = {}
        switch_row = {"fdk_id": "OBJ_FS_158", "switchable": "yes", "ifc_class": "IfcSwitchingDevice"}
        rows = {}
        for name, cls, predefined, fdk in (("S_1", "IfcSwitchingDevice", "SWITCHDISCONNECTOR", None),
                                           ("S_3", "IfcSwitchingDevice", "SWITCHDISCONNECTOR", None),
                                           ("S_5", "IfcSwitchingDevice", "SWITCHDISCONNECTOR", None),
                                           ("S_7", "IfcSwitchingDevice", "SWITCHDISCONNECTOR", None),
                                           ("SS_1", "IfcCableSegment", "BUSBARSEGMENT", "OBJ_FS_89"),
                                           ("SS_2", "IfcCableSegment", "BUSBARSEGMENT", "OBJ_FS_89"),
                                           ("FD_C", "IfcCableSegment", "CONTACTWIRESEGMENT", "OBJ_FS_23")):
            made[name] = entity(cls, Name=name, PredefinedType=predefined)
            rows[name] = dict(switch_row) if fdk is None else {
                "fdk_id": fdk, "switchable": "no", "ifc_class": cls}
        entity("IfcRelContainedInSpatialStructure", RelatingStructure=site,
               RelatedElements=list(made.values()))
        # two frames, each with its own supply bay; sector C hangs on both
        plant = {"feeds": ["S_1.in", "S_5.in"],
                 "connections": [["S_1.out", "SS_1.in"], ["SS_1.out3", "S_3.in"],
                                 ["S_5.out", "SS_2.in"], ["SS_2.out7", "S_7.in"],
                                 ["S_3.out", "FD_C.feed"], ["S_7.out", "FD_C.feed"]],
                 "sectors": {"SS_1": {"long_name": "Sektor SS_1", "busbar": True,
                                      "members": ["SS_1", "S_3"], "source": "S_1.out"},
                             "SS_2": {"long_name": "Sektor SS_2", "busbar": True,
                                      "members": ["SS_2", "S_7"], "source": "S_5.out"},
                             "C": {"long_name": "Sektor C", "colour": "#1f96a8",
                                   "source": ["S_3.out", "S_7.out"]}}}
        conv = MappingConventions()
        r = Report(sink=silent_sink)
        ports, per_component, port_system = build_ports(f, made, plant, conv, r)
        systems, perimeters = build_sectors(f, made, rows, plant, ports, conv, r)
        root, upstream = build_root_system(f, made, rows, plant, ports, per_component, port_system,
                                           systems, perimeters, conv, r)
        checks = run_checks(f, rows, plant, ports, per_component, port_system, systems, conv, r)
        self.assertEqual(checks["b1"], 0, "at least one feed each")
        assigned = [rel for rel in f.by_type("IfcRelAssignsToProduct") if systems["C"] in rel.RelatedObjects]
        self.assertEqual({rel.RelatingProduct.Name for rel in assigned}, {"out"})
        self.assertEqual(len(assigned), 2)
        self.assertEqual(upstream, ["S_1", "S_5"], "above the busbar sectors there are only the supply bays")
        spez = [rel.RelatingPropertyDefinition for rel in f.by_type("IfcRelDefinesByProperties")
                if systems["SS_1"] in rel.RelatedObjects
                and rel.RelatingPropertyDefinition.Name == "OBJ_FS_86_SPEZ"]
        self.assertEqual([p.NominalValue.wrappedValue for p in spez[0].HasProperties], ["Ja"])
        self.assertEqual([s.Name for s in f.by_type("IfcRelAggregates")[-1].RelatedObjects],
                         ["Sektor SS_1", "Sektor SS_2", "Sektor C"])

        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "two_feeds.ifc"
            f.write(str(path))
            loaded = read_ifc(path, SimConventions(), with_geometry=False)
        index = Index(loaded.model)
        sector_c = next(s for s in index.sectors if s["name"] == "Sektor C")
        self.assertEqual(sector_c["originPorts"], ["S_3.out", "S_7.out"])
        self.assertEqual(loaded.model["feeds"], ["S_1.in", "S_5.in"])
        s3, s5, s7 = (index.by_name[n]["gid"] for n in ("S_3", "S_5", "S_7"))
        self.assertEqual(simulate(index, {s3: "open"}).sector_state[sector_c["gid"]], LIVE,
                         "fed from the second frame")
        self.assertEqual(simulate(index, {s3: "open", s7: "open"}).sector_state[sector_c["gid"]], DEAD)
        busbar_2 = next(s for s in index.sectors if s["name"] == "Sektor SS_2")
        self.assertTrue(busbar_2["busbar"])
        self.assertEqual(simulate(index, {s5: "open"}).sector_state[busbar_2["gid"]], LIVE,
                         "its own supply open, the second frame is fed backwards through S_7")
        isolated = simulate(index, {s5: "open", s7: "open"})
        self.assertEqual(isolated.sector_state[busbar_2["gid"]], DEAD)
        self.assertEqual(isolated.element_state[index.by_name["SS_2"]["gid"]], DEAD)
        self.assertEqual(isolated.element_state[s7], LIVE,
                         "a member with ports keeps what its ports say: S_7.out hangs on sector C")


# ── model.json ───────────────────────────────────────────────────────────

class ModelJsonContract(unittest.TestCase):

    def test_writer_and_reader_agree_on_the_schema_name(self) -> None:
        self.assertEqual(writer.SCHEMA, reader.SCHEMA)

    def test_fixture_is_in_contract(self) -> None:
        data = json.loads((FIXTURES / "model.json").read_text(encoding="utf-8"))
        self.assertEqual(data["schema"], reader.SCHEMA)
        for key in reader.REQUIRED:
            self.assertIn(key, data)
        port_ids = {p["id"] for p in data["ports"]}
        gids = {e["gid"] for e in data["elements"]}
        for p in data["ports"]:
            self.assertIn(p["el"], gids, p["id"])
            self.assertTrue(p["gid"])
            self.assertIn(p["systemType"], {"ELECTRICAL", "CONTROL"})
        for c in data["connections"]:
            self.assertIn(c["a"], port_ids)
            self.assertIn(c["b"], port_ids)
        for f in data["feeds"]:
            self.assertIn(f, port_ids)
        for gid, position in data["defaultState"].items():
            self.assertIn(gid, gids)
            self.assertEqual(position, "open")
        kinds = {g["kind"] for g in data["groups"]}
        self.assertLessEqual(kinds, {"sector", "drive", "network"})
        group_gids = {g["gid"] for g in data["groups"]}
        for g in data["groups"]:
            if g["kind"] == "sector":
                self.assertTrue(g["originPorts"])
                for port in g["originPorts"]:
                    self.assertIn(port, port_ids)
                self.assertEqual(g["originPort"], g["originPorts"][0], "the first, for older readers")
            elif g["kind"] == "drive":
                self.assertIn(g["drives"], gids)
            else:
                for member in g["members"]:
                    self.assertIn(member, gids)
                for sector in g["sectors"]:
                    self.assertIn(sector, group_gids)
        for e in data["elements"]:
            self.assertIn("insulating", e)
            if e["insulating"]:
                self.assertFalse(e["switchable"], e["name"])

    def test_reader_simulates_the_fixture(self) -> None:
        loaded = reader.load_model_json(FIXTURES / "model.json")
        index = Index(loaded.model)
        self.assertEqual(len(index.sectors), 3)
        state = default_state(loaded.model)
        sim = simulate(index, state)
        self.assertTrue(all(v == LIVE for v in sim.sector_state.values()))
        state[index.by_name["S_2"]["gid"]] = "open"
        sim = simulate(index, state)
        by_name = {index.groups[g]["name"]: s for g, s in sim.sector_state.items()}
        self.assertEqual(by_name["Sektor A"], DEAD)
        self.assertEqual(by_name["Sektor B"], LIVE)
        self.assertTrue(loaded.structure, "a model.json gets a structure tree too")

    def test_adjacency_follows_the_connections(self) -> None:
        """Adjacency list and matrix of step 2 read connections[] only: a
        connection between two parts joins them both ways, the matrix is
        symmetric with an empty diagonal; directed, the feeding way stays."""
        from fdkMapping.adjacency import adjacency, systems_of
        data = json.loads((FIXTURES / "model.json").read_text(encoding="utf-8"))
        self.assertEqual(systems_of(data), ["ELECTRICAL", "CONTROL"])
        owner = {p["id"]: p["el"] for p in data["ports"]}
        names = {e["gid"]: e["name"] for e in data["elements"]}
        pairs = {(names[owner[c["a"]]], names[owner[c["b"]]])
                 for c in data["connections"] if c["systemType"] == "ELECTRICAL"}
        parts = adjacency(data, "element", "ELECTRICAL")
        for a, b in pairs:
            self.assertIn(b, parts.neighbours[a])
            self.assertIn(a, parts.neighbours[b])
        matrix = parts.matrix()
        n = len(parts.nodes)
        self.assertTrue(all(matrix[i][j] == matrix[j][i] for i in range(n) for j in range(n)))
        self.assertTrue(all(matrix[i][i] == 0 for i in range(n)))
        directed = adjacency(data, "element", "ELECTRICAL", directed=True)
        self.assertEqual(directed.edge_count(), len({p for p in pairs if p[0] != p[1]}))
        self.assertEqual(sum(map(sum, directed.matrix())), directed.edge_count())
        incoming = directed.incoming()
        for a, b in pairs:
            if a != b:
                self.assertIn(a, incoming[b], f"{a} feeds {b}")
        ports = adjacency(data, "port", None)
        self.assertEqual(ports.edge_count(), len(data["connections"]))


# ── the enriched IFC ─────────────────────────────────────────────────────

def build_ifc(path: Path) -> None:
    """The smallest IFC that carries the plant logic the way fdkMapping
    writes it: a feeder line (OBJ_FS_68) whose free port is the feed-in,
    one switch feeding one contact wire, one sector system switched at the
    switch outlet, one USERDEFINED zone the sector serves through
    IfcRelReferencedInSpatialStructure, a section insulator that is an
    IfcSwitchingDevice without a knife between that wire and a second one
    that nothing else feeds, a drive whose actuator acts on the switch
    through IfcRelFlowControlElements, and the root IfcDistributionSystem
    over the sector."""
    import ifcopenshell
    import ifcopenshell.guid

    f = ifcopenshell.file(schema="IFC4X3")

    def entity(cls, **kw):
        return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

    def pset(owner, name, props):
        values = [f.create_entity("IfcPropertySingleValue", Name=k,
                                  NominalValue=f.create_entity(
                                      "IfcBoolean" if isinstance(v, bool) else "IfcLabel", v))
                  for k, v in props.items()]
        entity("IfcRelDefinesByProperties", RelatedObjects=[owner],
               RelatingPropertyDefinition=entity("IfcPropertySet", Name=name, HasProperties=values))

    def catalogued(cls, name, fdk, type_name, **kw):
        e = entity(cls, Name=name, **kw)
        if fdk:
            pset(e, "SBB-CFF-FFS", {"ObjectTypeID": fdk, "ObjectTypeName": type_name})
        pset(e, "SBB-CFF-FFS_LO", {"Bezeichnung": name})
        return e

    def ports(owner, *specs):
        made = [entity("IfcDistributionPort", Name=n, FlowDirection=flow, SystemType="ELECTRICAL")
                for n, flow in specs]
        entity("IfcRelNests", RelatingObject=owner, RelatedObjects=made)
        return made

    both = "SOURCEANDSINK"
    project = entity("IfcProject", Name="Test")
    site = entity("IfcSite", Name="Gelaende")
    entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
    line = catalogued("IfcCableSegment", "SPL_1", "OBJ_FS_68", "Hochspannungskabel",
                      PredefinedType="CONDUCTORSEGMENT")
    switch = catalogued("IfcSwitchingDevice", "S_1", "OBJ_FS_158", "Leistungsschalter (FS)",
                        PredefinedType="SWITCHDISCONNECTOR")
    actuator = catalogued("IfcActuator", "MA_1", "OBJ_FS_56", "Motorantrieb",
                          PredefinedType="ELECTRICACTUATOR")
    wire = catalogued("IfcCableSegment", "FD_A", "OBJ_FS_23", "Fahrdraht",
                      PredefinedType="CONTACTWIRESEGMENT")
    zone = catalogued("IfcSpatialZone", "FS_A", None, None,
                      PredefinedType="USERDEFINED", ObjectType="Sektorperimeter")
    separator = catalogued("IfcSwitchingDevice", "ST_AB", "OBJ_FS_27", "Streckentrenner",
                           PredefinedType="SWITCHDISCONNECTOR")
    pset(separator, "OBJ_FS_27_LO", {"Trennmesser eingebaut": False})
    wire_b = catalogued("IfcCableSegment", "FD_B", "OBJ_FS_23", "Fahrdraht",
                        PredefinedType="CONTACTWIRESEGMENT")
    entity("IfcRelContainedInSpatialStructure", RelatingStructure=site,
           RelatedElements=[line, switch, actuator, wire, separator, wire_b])
    line_in, line_out = ports(line, ("in", "SOURCE"), ("out", both))
    sw_in, out = ports(switch, ("in", both), ("out", both))
    feed, end = ports(wire, ("feed", both), ("end", both))
    p1, p2 = ports(separator, ("p1", both), ("p2", both))
    (end_b,) = ports(wire_b, ("end", both))
    entity("IfcRelConnectsPorts", RelatingPort=line_out, RelatedPort=sw_in)
    entity("IfcRelConnectsPorts", RelatingPort=out, RelatedPort=feed)
    entity("IfcRelConnectsPorts", RelatingPort=end, RelatedPort=p1)
    entity("IfcRelConnectsPorts", RelatingPort=p2, RelatedPort=end_b)
    sector = catalogued("IfcSystem", "Sektor A", "OBJ_FS_86", "Sektor")
    pset(sector, "OBJ_FS_86_SPEZ", {"Darstellungsfarbe Sektor": "#ff0000"})
    entity("IfcRelAssignsToGroup", RelatingGroup=sector, RelatedObjects=[wire])
    entity("IfcRelAssignsToProduct", RelatingProduct=out, RelatedObjects=[sector])
    entity("IfcRelReferencedInSpatialStructure", RelatedElements=[sector], RelatingStructure=zone)
    drive = catalogued("IfcSystem", "Schalterantriebssystem S_1", "OBJ_FS_175", "Schalterantriebssystem")
    entity("IfcRelAssignsToGroup", RelatingGroup=drive, RelatedObjects=[actuator])
    entity("IfcRelFlowControlElements", RelatedControlElements=[actuator], RelatingFlowElement=switch)
    root = entity("IfcDistributionSystem", Name="Bahnstrom 15 kV 16,7 Hz", PredefinedType="ELECTRICAL")
    entity("IfcRelAggregates", RelatingObject=root, RelatedObjects=[sector])
    entity("IfcRelAssignsToGroup", RelatingGroup=root, RelatedObjects=[line, switch])
    entity("IfcRelDeclares", RelatingContext=project, RelatedDefinitions=[root, zone, drive])
    f.write(str(path))


class EnrichedIfcContract(unittest.TestCase):
    """What ifcSimulation expects to find in the IFC fdkMapping writes."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.tmp = tempfile.TemporaryDirectory()
        cls.path = Path(cls.tmp.name) / "mini_fdk.ifc"
        build_ifc(cls.path)
        cls.loaded = read_ifc(cls.path, SimConventions(), with_geometry=False)
        cls.index = Index(cls.loaded.model)

    @classmethod
    def tearDownClass(cls) -> None:
        cls.tmp.cleanup()

    def test_elements_ports_and_wiring(self) -> None:
        self.assertEqual(set(self.index.by_name),
                         {"SPL_1", "S_1", "MA_1", "FD_A", "FS_A", "ST_AB", "FD_B"})
        self.assertEqual(set(self.index.ports), {"SPL_1.in", "SPL_1.out", "S_1.in", "S_1.out",
                                                 "FD_A.feed", "FD_A.end", "ST_AB.p1", "ST_AB.p2",
                                                 "FD_B.end"})
        self.assertEqual(self.loaded.model["connections"],
                         [{"a": "SPL_1.out", "b": "S_1.in", "systemType": "ELECTRICAL"},
                          {"a": "S_1.out", "b": "FD_A.feed", "systemType": "ELECTRICAL"},
                          {"a": "FD_A.end", "b": "ST_AB.p1", "systemType": "ELECTRICAL"},
                          {"a": "ST_AB.p2", "b": "FD_B.end", "systemType": "ELECTRICAL"}])
        self.assertTrue(self.index.by_name["S_1"]["switchable"])
        self.assertEqual(self.index.by_name["S_1"]["fdk"], "OBJ_FS_158")

    def test_the_feeder_line_is_the_feed_in(self) -> None:
        """Contract C `feeds`: the free port of a feeder line (feed_types)
        is the feed-in; the ports carry no direction otherwise."""
        self.assertEqual(self.loaded.model["feeds"], ["SPL_1.in"])
        self.assertEqual(self.index.ports["S_1.in"]["flow"], "SOURCEANDSINK")
        self.assertEqual(self.index.ports["SPL_1.in"]["flow"], "SOURCE")

    def test_separator_without_knife_never_conducts(self) -> None:
        """Contract C: a section insulator is an IfcSwitchingDevice by
        catalogue; without a knife ("Trennmesser eingebaut" = FALSE) it is
        insulating, not switchable, and never conducts."""
        separator = self.index.by_name["ST_AB"]
        self.assertEqual((separator["class"], separator["predefined"]),
                         ("IfcSwitchingDevice", "SWITCHDISCONNECTOR"))
        self.assertTrue(separator["insulating"])
        self.assertFalse(separator["switchable"])
        self.assertEqual([e["name"] for e in self.index.switchable()], ["S_1"])
        sim = simulate(self.index, {})
        self.assertEqual(sim.element_state[self.index.by_name["FD_A"]["gid"]], LIVE)
        self.assertEqual(sim.element_state[self.index.by_name["FD_B"]["gid"]], DEAD)
        forced = simulate(self.index, {separator["gid"]: "closed"})
        self.assertEqual(forced.element_state[self.index.by_name["FD_B"]["gid"]], DEAD,
                         "no state makes it conduct")

    def test_sector_from_system_and_origin_port(self) -> None:
        self.assertEqual(len(self.index.sectors), 1)
        sector = self.index.sectors[0]
        self.assertEqual(sector["originPorts"], ["S_1.out"])
        self.assertEqual(sector["originPort"], "S_1.out")
        self.assertEqual(sector["members"], [self.index.by_name["FD_A"]["gid"]])
        self.assertEqual(sector["serves"], [self.index.by_name["FS_A"]["gid"]],
                         "IfcRelReferencedInSpatialStructure with the sector as related element")
        self.assertEqual(sector["colour"], "#ff0000")
        self.assertFalse(sector["busbar"])

    def test_perimeter_outside_the_catalogue(self) -> None:
        zone = self.index.by_name["FS_A"]
        self.assertEqual((zone["class"], zone["predefined"], zone["fdk"], zone["type"]),
                         ("IfcSpatialZone", "USERDEFINED", None, "Sektorperimeter"))

    def test_drive_and_network(self) -> None:
        """The drive system finds its switch through IfcRelFlowControlElements;
        the IfcDistributionSystem is the network over the sectors."""
        self.assertEqual(len(self.index.drives), 1)
        self.assertEqual(self.index.drives[0]["drives"], self.index.by_name["S_1"]["gid"])
        self.assertEqual(self.index.drives[0]["members"], [self.index.by_name["MA_1"]["gid"]])
        self.assertEqual(len(self.index.networks), 1)
        net = self.index.networks[0]
        self.assertEqual(net["name"], "Bahnstrom 15 kV 16,7 Hz")
        self.assertEqual(set(net["members"]), {self.index.by_name["SPL_1"]["gid"],
                                               self.index.by_name["S_1"]["gid"]})
        self.assertEqual(net["sectors"], [self.index.sectors[0]["gid"]])

    def test_simulation(self) -> None:
        sector = self.index.sectors[0]["gid"]
        self.assertEqual(simulate(self.index, {}).sector_state[sector], LIVE)
        opened = {self.index.by_name["S_1"]["gid"]: "open"}
        sim = simulate(self.index, opened)
        self.assertEqual(sim.sector_state[sector], DEAD)
        self.assertEqual(sim.element_state[self.index.by_name["FS_A"]["gid"]], DEAD)

    def test_structure_tree(self) -> None:
        chain = path_to(self.loaded.structure, self.index.by_name["S_1"]["gid"])
        self.assertEqual([n.label for n in chain], ["IfcProject", "IfcSite", "IfcSwitchingDevice"])
        self.assertEqual(len(self.index.sectors), 1)
        ports = [n for n in chain[-1].children if n.kind == "port"]
        self.assertEqual({n.name for n in ports}, {"S_1.in", "S_1.out"})
        systems = [r for r in self.loaded.structure if r.name == "Systeme"]
        self.assertEqual(len(systems), 1)

    def test_entities_for_the_check(self) -> None:
        by_name = {e["name"]: e for e in self.loaded.entities}
        self.assertEqual(by_name["S_1"]["psets"]["SBB-CFF-FFS"]["ObjectTypeID"], "OBJ_FS_158")
        self.assertEqual(by_name["S_1"]["predefined"], "SWITCHDISCONNECTOR")
        self.assertIn("S_1.out", by_name)
        v = variant()
        if v is None:
            self.skipTest("no schaltposten variant on disk")
        ids_path = v.file("simulation", "ids")
        ids = parse_ids(ids_path.read_text(encoding="utf-8"), ids_path.stem)
        result = run_ids(ids, self.loaded.entities)
        self.assertEqual(result.total, len(ids.specs))


# ── variant.yaml ─────────────────────────────────────────────────────────

class VariantContract(unittest.TestCase):

    def setUp(self) -> None:
        self.variant = variant()
        if self.variant is None:
            self.skipTest("no schaltposten variant on disk")

    def test_built_in_defaults_equal_the_variant(self) -> None:
        """The packages promise to behave like the schaltposten variant when
        they run without one.  A change in variant.yaml therefore belongs in
        the three conventions.py as well, or the other way round."""
        self.assertEqual(DrawingConventions.from_variant(self.variant), DrawingConventions())
        self.assertEqual(MappingConventions.from_variant(self.variant), MappingConventions())
        sim = SimConventions.from_variant(self.variant)
        self.assertEqual(sim, SimConventions(ids_path=sim.ids_path))

    def test_files_named_by_the_variant_exist(self) -> None:
        table = self.variant.file("mapping", "table")
        self.assertTrue(table and table.exists(), "mapping.csv")
        ids = self.variant.file("simulation", "ids")
        self.assertTrue(ids and ids.exists(), "IDS")
        rows = load_mapping(table)
        self.assertTrue(rows)
        for row in rows.values():
            self.assertEqual(set(row), set(MAPPING_COLUMNS))
        parsed = parse_ids(ids.read_text(encoding="utf-8"), ids.stem)
        self.assertGreater(len(parsed.specs), 0)

    def test_mapping_and_ids_agree_on_the_classes(self) -> None:
        """Every IDS rule that applies to one FDK object type and demands
        an IFC class must find that class in mapping.csv, PredefinedType
        included.  Otherwise step 2 writes what step 3 then rejects."""
        rows = load_mapping(self.variant.file("mapping", "table"))
        by_fdk = {row["fdk_id"]: row for row in rows.values()}
        ids = self.variant.file("simulation", "ids")
        parsed = parse_ids(ids.read_text(encoding="utf-8"), ids.stem)
        compared = 0
        for spec in parsed.specs:
            fdk = next((f.facet.value.values[0] for f in spec.applicability
                        if f.facet.kind == "property" and f.facet.base_name
                        and f.facet.base_name.values == ["ObjectTypeID"] and f.facet.value), None)
            entity = next((f.facet for f in spec.requirements if f.facet.kind == "entity"), None)
            row = by_fdk.get(fdk)
            if fdk is None or entity is None or row is None:
                continue
            compared += 1
            self.assertEqual(row["ifc_class"].upper(), entity.name.values[0], spec.name)
            if entity.predefined_type is not None:
                self.assertEqual(row["predefined_type"], entity.predefined_type.values[0], spec.name)
        self.assertGreater(compared, 5)

    def test_a_rule_per_object_type_names_its_entities(self) -> None:
        """A rule that applies to one FDK object type names in its
        applicability the entities it looks at, the one it demands among
        them and the proxy a missing mapping leaves behind.  Without the
        demanded one a correct part falls outside the rule; without the
        proxy an unmapped part passes unnoticed."""
        ids = self.variant.file("simulation", "ids")
        parsed = parse_ids(ids.read_text(encoding="utf-8"), ids.stem)
        checked = 0
        for spec in parsed.specs:
            by_type = any(f.facet.kind == "property" and f.facet.base_name
                          and f.facet.base_name.values == ["ObjectTypeID"] for f in spec.applicability)
            if not by_type:
                continue
            checked += 1
            looked_at = next((f.facet for f in spec.applicability if f.facet.kind == "entity"), None)
            self.assertIsNotNone(looked_at, spec.name)
            self.assertIn("IFCBUILDINGELEMENTPROXY", looked_at.name.values, spec.name)
            demanded = next((f.facet for f in spec.requirements if f.facet.kind == "entity"), None)
            if demanded is not None:
                self.assertIn(demanded.name.values[0], looked_at.name.values, spec.name)
        self.assertGreater(checked, 5)

    def test_a_copy_falls_back_to_its_default(self) -> None:
        """Contract D: a variant.yaml with based_on takes every key and
        file it does not carry from the default under variants/."""
        from common.variant import load_variant
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp) / "copy"
            folder.mkdir()
            (folder / "variant.yaml").write_text(
                "based_on: schaltposten\nname: Kopie\nnaming:\n  busbar: SS_9\n", encoding="utf-8")
            copy = load_variant(folder)
            self.assertEqual(copy.based_on, "schaltposten")
            self.assertEqual(copy.get("naming", "busbar"), "SS_9")
            self.assertEqual(copy.get("naming", "switch_prefix"), self.variant.get("naming", "switch_prefix"))
            self.assertEqual(copy.section("drawing"), self.variant.section("drawing"))
            self.assertEqual(copy.section("naming")["switchboard"], self.variant.get("naming", "switchboard"))
            self.assertEqual(copy.file("mapping", "table"), self.variant.file("mapping", "table"))
            (folder / "mapping.csv").write_text("revit_type;fdk_id\n", encoding="utf-8")
            self.assertEqual(copy.file("mapping", "table"), folder / "mapping.csv")
            drawing = DrawingConventions.from_variant(copy)
            self.assertEqual(drawing.busbar, "SS_9")
            self.assertEqual(drawing.layer_switch, DrawingConventions().layer_switch)


# ── the real chain, when the local example is there ──────────────────────

class EndToEnd(unittest.TestCase):
    """dxfSchema -> plant.yaml -> fdkMapping -> enriched IFC + model.json ->
    ifcSimulation, on the example project.  Skipped when the project data is not
    on this machine (it is not in the repository)."""

    def setUp(self) -> None:
        dxfs = sorted((EXAMPLE / "input").glob("*.dxf")) if EXAMPLE.exists() else []
        ifcs = [p for p in sorted((EXAMPLE / "input").glob("*.ifc"))] if EXAMPLE.exists() else []
        self.variant = variant()
        if not dxfs or not ifcs or self.variant is None:
            self.skipTest("example project not present")
        self.dxf, self.ifc = dxfs[0], ifcs[0]

    def test_chain(self) -> None:
        from dxfSchema.pipeline import load_schema
        from dxfSchema.export.plantyaml import plant_yaml, read_kept_sections
        from fdkMapping.pipeline import run_mapping

        report = Report(sink=silent_sink)
        drawing = DrawingConventions.from_variant(self.variant)
        schema = load_schema(self.dxf, EXAMPLE / "config" / "edits.json", report, None, drawing)
        kept, _ = read_kept_sections(EXAMPLE / "config" / "plant.yaml", drawing.kept_sections)
        text = plant_yaml(schema, kept, "plant.yaml", "edits.json")
        plant = yaml.safe_load(text)
        self.assertLessEqual(PLANT_REQUIRED, set(plant))
        self.assertLessEqual(set(plant), PLANT_SECTIONS)

        with tempfile.TemporaryDirectory() as tmp:
            plant_path = Path(tmp) / "plant.yaml"
            plant_path.write_text(text, encoding="utf-8")
            out = Path(tmp) / "out"
            result = run_mapping(self.ifc, self.variant.file("mapping", "table"), plant_path, out,
                                 dry_run=False, report=Report(sink=silent_sink),
                                 conv=MappingConventions.from_variant(self.variant))
            self.assertFalse(result.report.errors, result.report.errors)
            enriched = result.targets["ifc"]
            self.assertTrue(enriched.exists())
            data = json.loads(result.targets["json"].read_text(encoding="utf-8"))
            self.assertEqual(data["schema"], reader.SCHEMA)

            loaded = read_ifc(enriched, SimConventions.from_variant(self.variant), with_geometry=False)
            opened = reader.adopt_default_state(loaded, enriched)
            index = Index(loaded.model)
            self.assertEqual(len(index.sectors), len(plant["sectors"]))
            # only switching devices carry a position; a separator has none
            expected = {n for n in plant["default_states"] if index.by_name[n]["switchable"]}
            self.assertEqual(set(opened), expected)
            separators = 0
            for name, el in index.by_name.items():
                if el["fdk"] == "OBJ_FS_27":
                    separators += 1
                    self.assertEqual((el["class"], el["predefined"], el["switchable"], el["insulating"]),
                                     ("IfcSwitchingDevice", "SWITCHDISCONNECTOR", False, True), name)
            self.assertTrue(separators, "the example has a section insulator")
            busbar_sectors = [s for s in index.sectors if s.get("busbar")]
            self.assertTrue(busbar_sectors, "the busbar is a sector with Sammelschienenfunktion")
            self.assertEqual(len(index.networks), 1)
            sim = simulate(index, default_state(loaded.model))
            self.assertTrue(all(v == LIVE for v in sim.sector_state.values()))
            from_json = reader.load_model_json(result.targets["json"])
            self.assertEqual({e["gid"] for e in from_json.model["elements"]},
                             {e["gid"] for e in loaded.model["elements"]})


if __name__ == "__main__":
    unittest.main()
