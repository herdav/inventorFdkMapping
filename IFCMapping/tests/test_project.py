"""
The step status of a project: done, stale, open, and how a change upstream
reaches the steps below.  And the configuration a project runs on: the
default under variants/, or its own copy under config/variant/.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.config import variants
from app.project import Project


class StepStatus(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        root = Path(self.tmp.name)
        dxf = root / "plan.dxf"
        dxf.write_text("dxf", encoding="utf-8")
        ifc = root / "model.ifc"
        ifc.write_text("ifc", encoding="utf-8")
        self.project = Project.create(root / "p", "Test", "schaltposten", dxf, ifc)
        self.project.edits_path.write_text("{}", encoding="utf-8")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def complete_all(self) -> None:
        p = self.project
        p.plant_path.write_text("plant: {name: x}\n", encoding="utf-8")
        p.complete_step("schema", "s")
        p.enriched_ifc.parent.mkdir(parents=True, exist_ok=True)
        p.enriched_ifc.write_text("enriched", encoding="utf-8")
        p.complete_step("mapping", "m")
        p.check_report_path.parent.mkdir(parents=True, exist_ok=True)
        p.check_report_path.write_text("# ok", encoding="utf-8")
        p.complete_step("simulation", "c")
        p.refresh_status()

    def states(self) -> dict:
        return {s: self.project.status_of(s) for s in self.project.steps}

    def test_fresh_project_is_open(self) -> None:
        self.assertEqual(set(self.states().values()), {"open"})

    def test_completed_steps_are_done(self) -> None:
        self.complete_all()
        self.assertEqual(set(self.states().values()), {"done"})

    def test_change_upstream_reaches_every_step_below(self) -> None:
        self.complete_all()
        self.project.edits_path.write_text('{"x": 1}', encoding="utf-8")
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "stale", "mapping": "stale", "simulation": "stale"})
        self.project.edits_path.write_text("{}", encoding="utf-8")
        self.project.refresh_status()
        self.assertEqual(set(self.states().values()), {"done"})

    def test_plant_yaml_edit_leaves_step_one_alone(self) -> None:
        self.complete_all()
        self.project.plant_path.write_text("plant: {name: y}\n", encoding="utf-8")
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "done", "mapping": "stale", "simulation": "stale"})

    def test_invalidation_by_the_page(self) -> None:
        self.complete_all()
        self.project.invalidate_step("simulation", "reloaded")
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "done", "mapping": "done", "simulation": "stale"})
        self.assertEqual(self.project.steps["simulation"].summary, "reloaded")
        self.project.complete_step("simulation", "checked again")
        self.project.refresh_status()
        self.assertEqual(self.states()["simulation"], "done")

    def test_missing_output_means_open(self) -> None:
        self.complete_all()
        self.project.check_report_path.unlink()
        self.project.refresh_status()
        self.assertEqual(self.states()["simulation"], "open")

    def test_status_survives_save_and_load(self) -> None:
        self.complete_all()
        self.project.invalidate_step("simulation")
        self.project.save()
        again = Project.load(self.project.folder)
        self.assertEqual(again.status_of("simulation"), "stale")
        self.assertEqual(again.status_of("mapping"), "done")

    def test_the_configuration_counts_for_every_step(self) -> None:
        """Steps 1 and 2 read variant.yaml, step 2 mapping.csv, step 3 the
        IDS: a change there is a change upstream."""
        self.complete_all()
        for step, keys in (("schema", {"variant"}), ("mapping", {"variant", "table"}),
                           ("simulation", {"variant", "ids"})):
            self.assertTrue(keys <= set(self.project.steps[step].fingerprint), step)
        variants.adopt(self.project)                 # a copy with the same content
        self.project.refresh_status()
        self.assertEqual(set(self.states().values()), {"done"}, "the copy changes nothing yet")
        table = self.project.load_variant().file("mapping", "table")
        table.write_text(table.read_text(encoding="utf-8") + "X;OBJ_X;X;IfcColumn;;;;no;\n",
                         encoding="utf-8")
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "done", "mapping": "stale", "simulation": "stale"})


class Configuration(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_default_is_in_force_until_adopted(self) -> None:
        p = self.project
        self.assertFalse(p.has_own_variant)
        self.assertEqual(p.variant_folder(), p.default_variant_dir)
        self.assertEqual(variants.describe(p, p.load_variant()), "Vorgabe Schaltposten")
        default_yaml = (p.default_variant_dir / "variant.yaml").read_bytes()
        copy = variants.adopt(p)
        self.assertTrue(p.has_own_variant)
        self.assertEqual(copy.folder, p.own_variant_dir)
        self.assertEqual(copy.based_on, "schaltposten")
        self.assertIsNotNone(copy.base)
        for key in ("variant", "table", "ids"):
            self.assertTrue(copy.files()[key].is_relative_to(p.own_variant_dir), key)
        self.assertEqual(copy.get("naming", "busbar"), copy.base.get("naming", "busbar"))
        self.assertEqual(variants.describe(p, copy), "eigene, aus Schaltposten")
        self.assertEqual((p.default_variant_dir / "variant.yaml").read_bytes(), default_yaml,
                         "the default is never written")
        variants.drop(p)
        self.assertFalse(p.has_own_variant)
        self.assertEqual(p.variant_folder(), p.default_variant_dir)

    def test_publish_makes_a_new_default(self) -> None:
        p = self.project
        variants.adopt(p)
        (p.own_variant_dir / "variant.yaml").write_text(
            (p.own_variant_dir / "variant.yaml").read_text(encoding="utf-8")
            + "\nnaming:\n  busbar: SS_9\n", encoding="utf-8")
        store = Path(self.tmp.name) / "variants"
        store.mkdir()
        with mock.patch.object(variants, "VARIANTS_DIR", store), \
                mock.patch("app.project.VARIANTS_DIR", store):
            self.assertIsNotNone(variants.check_new_id("Bad Name"))
            with self.assertRaises(ValueError):
                variants.publish(p, "bad name", "x")
            new = variants.publish(p, "posten-2", "Posten 2")
            self.assertEqual(new.folder, store / "posten-2")
            self.assertEqual(new.name, "Posten 2")
            self.assertEqual(new.get("naming", "busbar"), "SS_9")
            self.assertEqual(new.get("naming", "switch_prefix"), "S_", "falls back to schaltposten")
            self.assertFalse(p.has_own_variant, "the copy moved to variants/")
            self.assertEqual(p.variant, "posten-2")
            self.assertEqual(p.variant_folder(), store / "posten-2")
            self.assertIsNotNone(variants.check_new_id("posten-2"), "taken now")


if __name__ == "__main__":
    unittest.main()
