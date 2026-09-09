"""
The contracts between the three packages, as tests.  ARCHITECTURE.md names
them; this file makes sure nobody breaks one without noticing.

    plant.yaml    written by dxfSchema, read by fdkMapping
    model.json    written by fdkMapping, read by railbim (railbim-model/1)
    enriched IFC  written by fdkMapping, read by railbim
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
from fdkMapping.config import MAPPING_COLUMNS, load_mapping, load_plant
from fdkMapping.conventions import Conventions as MappingConventions
from fdkMapping import modeljson as writer
from railbim import modeljson as reader
from railbim.conventions import Conventions as SimConventions
from railbim.graph import default_state
from railbim.gui.inspector import path_to
from railbim.ids import parse_ids, run_ids
from railbim.ifc import read_ifc
from railbim.model import Index
from railbim.simulate import DEAD, LIVE, simulate

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
FIXTURES = HERE / "fixtures"
EXAMPLE = ROOT / "projects" / "Testanlage-1"

# The top-level sections of plant.yaml.  dxfSchema writes the first five
# from the drawing and carries the last three over (or derives them);
# fdkMapping reads what it needs from them and nothing else.
PLANT_SECTIONS = {"plant", "feeds", "connections", "default_states", "sectors",
                  "control", "drives", "assembly"}
PORT_ID = re.compile(r"^[A-Za-z0-9_]+\.[A-Za-z0-9_]+$")


def variant():
    found = [v for v in find_variants() if v.id == "schaltposten"]
    return found[0] if found else None


# ── plant.yaml ───────────────────────────────────────────────────────────

class PlantYamlContract(unittest.TestCase):

    def setUp(self) -> None:
        self.plant = load_plant(FIXTURES / "plant.yaml")

    def test_sections_are_the_agreed_ones(self) -> None:
        self.assertEqual(set(self.plant), PLANT_SECTIONS)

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
        for key, sector in self.plant["sectors"].items():
            self.assertEqual(sector["long_name"], DrawingConventions().long_name(key))
            self.assertRegex(sector["colour"], r"^#[0-9a-fA-F]{6}$")
            self.assertRegex(sector["source"], PORT_ID)

    def test_default_states_name_open_devices(self) -> None:
        for name, state in self.plant["default_states"].items():
            self.assertEqual(str(state).lower(), "open", name)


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
        self.assertLessEqual(kinds, {"sector", "drive"})
        for g in data["groups"]:
            if g["kind"] == "sector":
                self.assertIn(g["originPort"], port_ids)
            else:
                self.assertIn(g["drives"], gids)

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


# ── the enriched IFC ─────────────────────────────────────────────────────

def build_ifc(path: Path) -> None:
    """The smallest IFC that carries the plant logic the way fdkMapping
    writes it: one switch feeding one contact wire, one sector system whose
    originPort is the switch outlet, one zone the sector serves, and a
    section insulator (IfcDiscreteAccessory / INSULATOR) between that wire
    and a second one that nothing else feeds."""
    import ifcopenshell
    import ifcopenshell.guid

    f = ifcopenshell.file(schema="IFC4X3")

    def entity(cls, **kw):
        return f.create_entity(cls, GlobalId=ifcopenshell.guid.new(), **kw)

    def pset(owner, name, props):
        values = [f.create_entity("IfcPropertySingleValue", Name=k,
                                  NominalValue=f.create_entity("IfcLabel", v))
                  for k, v in props.items()]
        entity("IfcRelDefinesByProperties", RelatedObjects=[owner],
               RelatingPropertyDefinition=entity("IfcPropertySet", Name=name, HasProperties=values))

    def catalogued(cls, name, fdk, type_name, **kw):
        e = entity(cls, Name=name, **kw)
        pset(e, "SBB-CFF-FFS", {"ObjectTypeID": fdk, "ObjectTypeName": type_name})
        pset(e, "SBB-CFF-FFS_LO", {"Bezeichnung": name})
        return e

    def ports(owner, *specs):
        made = [entity("IfcDistributionPort", Name=n, FlowDirection=flow, SystemType="ELECTRICAL")
                for n, flow in specs]
        entity("IfcRelNests", RelatingObject=owner, RelatedObjects=made)
        return made

    project = entity("IfcProject", Name="Test")
    site = entity("IfcSite", Name="Gelaende")
    entity("IfcRelAggregates", RelatingObject=project, RelatedObjects=[site])
    switch = catalogued("IfcSwitchingDevice", "S_1", "OBJ_FS_158", "Leistungsschalter (FS)",
                        PredefinedType="SWITCHDISCONNECTOR")
    wire = catalogued("IfcCableSegment", "FD_A", "OBJ_FS_23", "Fahrdraht",
                      PredefinedType="CONTACTWIRESEGMENT")
    zone = catalogued("IfcSpatialZone", "FS_A", "OBJ_FS_116", "Fahrleitungszone")
    insulator = catalogued("IfcDiscreteAccessory", "ST_AB", "OBJ_FS_27", "Streckentrenner",
                           PredefinedType="INSULATOR")
    wire_b = catalogued("IfcCableSegment", "FD_B", "OBJ_FS_23", "Fahrdraht",
                        PredefinedType="CONTACTWIRESEGMENT")
    entity("IfcRelContainedInSpatialStructure", RelatingStructure=site,
           RelatedElements=[switch, wire, insulator, wire_b])
    _, out = ports(switch, ("in", "SINK"), ("out", "SOURCE"))
    feed, end = ports(wire, ("feed", "SINK"), ("end", "SOURCE"))
    p1, p2 = ports(insulator, ("p1", "SINK"), ("p2", "SOURCE"))
    (end_b,) = ports(wire_b, ("end", "SINK"))
    entity("IfcRelConnectsPorts", RelatingPort=out, RelatedPort=feed)
    entity("IfcRelConnectsPorts", RelatingPort=end, RelatedPort=p1)
    entity("IfcRelConnectsPorts", RelatingPort=p2, RelatedPort=end_b)
    sector = catalogued("IfcSystem", "Sektor A", "OBJ_FS_86", "Sektor")
    pset(sector, "OBJ_FS_86_SPEZ", {"Darstellungsfarbe Sektor": "#ff0000"})
    entity("IfcRelAssignsToGroup", RelatingGroup=sector, RelatedObjects=[wire])
    entity("IfcRelAssignsToProduct", RelatingProduct=out, RelatedObjects=[sector])
    entity("IfcRelServicesBuildings", RelatingSystem=sector, RelatedBuildings=[zone])
    f.write(str(path))


class EnrichedIfcContract(unittest.TestCase):
    """What railbim expects to find in the IFC fdkMapping writes."""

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
        self.assertEqual(set(self.index.by_name), {"S_1", "FD_A", "FS_A", "ST_AB", "FD_B"})
        self.assertEqual(set(self.index.ports), {"S_1.in", "S_1.out", "FD_A.feed", "FD_A.end",
                                                 "ST_AB.p1", "ST_AB.p2", "FD_B.end"})
        self.assertEqual(self.loaded.model["connections"],
                         [{"a": "S_1.out", "b": "FD_A.feed", "systemType": "ELECTRICAL"},
                          {"a": "FD_A.end", "b": "ST_AB.p1", "systemType": "ELECTRICAL"},
                          {"a": "ST_AB.p2", "b": "FD_B.end", "systemType": "ELECTRICAL"}])
        self.assertEqual(self.loaded.model["feeds"], ["S_1.in"])
        self.assertTrue(self.index.by_name["S_1"]["switchable"])
        self.assertEqual(self.index.by_name["S_1"]["fdk"], "OBJ_FS_158")

    def test_insulator_is_no_switching_device(self) -> None:
        """Contract C: switchable comes from the class IfcSwitchingDevice,
        and a PredefinedType INSULATOR never conducts."""
        insulator = self.index.by_name["ST_AB"]
        self.assertEqual((insulator["class"], insulator["predefined"]),
                         ("IfcDiscreteAccessory", "INSULATOR"))
        self.assertFalse(insulator["switchable"])
        self.assertEqual([e["name"] for e in self.index.switchable()], ["S_1"])
        sim = simulate(self.index, {})
        self.assertEqual(sim.element_state[self.index.by_name["FD_A"]["gid"]], LIVE)
        self.assertEqual(sim.element_state[self.index.by_name["FD_B"]["gid"]], DEAD)

    def test_sector_from_system_and_origin_port(self) -> None:
        self.assertEqual(len(self.index.sectors), 1)
        sector = self.index.sectors[0]
        self.assertEqual(sector["originPort"], "S_1.out")
        self.assertEqual(sector["members"], [self.index.by_name["FD_A"]["gid"]])
        self.assertEqual(sector["serves"], [self.index.by_name["FS_A"]["gid"]])
        self.assertEqual(sector["colour"], "#ff0000")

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
    railbim, on the example project.  Skipped when the project data is not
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
        self.assertEqual(set(plant), PLANT_SECTIONS)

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
            # only switching devices carry a position; an insulator named in
            # default_states (the drawing tool allows it) is left out
            expected = {n for n in plant["default_states"] if index.by_name[n]["switchable"]}
            self.assertEqual(set(opened), expected)
            for name, el in index.by_name.items():
                if el["fdk"] == "OBJ_FS_27":
                    self.assertEqual((el["class"], el["predefined"], el["switchable"]),
                                     ("IfcDiscreteAccessory", "INSULATOR", False), name)
            sim = simulate(index, default_state(loaded.model))
            self.assertTrue(all(v == LIVE for v in sim.sector_state.values()))
            from_json = reader.load_model_json(result.targets["json"])
            self.assertEqual({e["gid"] for e in from_json.model["elements"]},
                             {e["gid"] for e in loaded.model["elements"]})


if __name__ == "__main__":
    unittest.main()
