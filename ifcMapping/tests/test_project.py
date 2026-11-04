"""
Der Schrittstatus eines Projekts: erledigt, veraltet, offen, und wie eine
Änderung weiter oben die Schritte darunter erreicht.  Dazu die Konfiguration,
mit der ein Projekt läuft: die Vorgabe unter variants/ oder die eigene Kopie
unter config/variant/.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app.config import projectids, variants
from app.history import (cleanup_candidates, delete_snapshot, delete_snapshots, list_snapshots,
                         restore_snapshot, take_snapshot)
from app.project import PREVIEW_FILE, Project
from ifcSimulation.ids import new_ids_text, parse_ids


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
        """Schliesst alle drei Schritte mit kleinen Platzhalterdateien ab."""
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
        """Der Status aller Schritte als dict."""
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
        """Schritt 1 und 2 lesen variant.yaml, Schritt 2 mapping.csv, Schritt 3 die
        IDS: Eine Änderung dort ist eine Änderung weiter oben."""
        self.complete_all()
        for step, keys in (("schema", {"variant"}), ("mapping", {"variant", "table"}),
                           ("simulation", {"variant", "ids"})):
            self.assertTrue(keys <= set(self.project.steps[step].fingerprint), step)
        variants.adopt(self.project)                 # eine Kopie mit gleichem Inhalt
        self.project.refresh_status()
        self.assertEqual(set(self.states().values()), {"done"}, "the copy changes nothing yet")
        table = self.project.load_variant().file("mapping", "table")
        table.write_text(table.read_text(encoding="utf-8") + "X;OBJ_X;X;IfcColumn;;;;no;\n",
                         encoding="utf-8")
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "done", "mapping": "stale", "simulation": "stale"})

    def test_an_own_ids_counts_for_step_three_only(self) -> None:
        self.complete_all()
        outside = Path(self.tmp.name) / "regeln.ids"
        outside.write_text(new_ids_text("Regeln", "P", "K"), encoding="utf-8")
        projectids.use(self.project, outside)
        self.project.refresh_status()
        self.assertEqual(self.states(), {"schema": "done", "mapping": "done", "simulation": "stale"})
        projectids.use(self.project, None)
        self.project.refresh_status()
        self.assertEqual(set(self.states().values()), {"done"}, "back to the IDS it was checked against")


class ProjectIds(unittest.TestCase):
    """Die IDS von Schritt 3: die der Konfiguration, bis das Projekt eine eigene
    nimmt, die unter config/ids/ liegt und in project.json genannt ist."""

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_choose_create_and_go_back(self) -> None:
        p = self.project
        default = p.ids_in_force()
        self.assertEqual(default, p.load_variant().file("simulation", "ids"))
        outside = Path(self.tmp.name) / "regeln.ids"
        outside.write_text(new_ids_text("Regeln", "P", "K"), encoding="utf-8")
        chosen = projectids.use(p, outside)
        self.assertEqual(chosen.parent, p.ids_dir)
        self.assertEqual(p.ids, "config/ids/regeln.ids")
        self.assertEqual(p.ids_in_force(), chosen)
        self.assertEqual(projectids.use(p, outside), chosen, "the same file is not copied twice")
        p.save()
        self.assertEqual(Project.load(p.folder).ids_in_force(), chosen)
        created = projectids.create(p, "Meine Regeln", new_ids_text("Meine Regeln", "P", "K"))
        self.assertEqual(created.name, "Meine-Regeln.ids")
        self.assertEqual(p.ids_in_force(), created)
        ids = parse_ids(created.read_text(encoding="utf-8"), "x")
        self.assertEqual(ids.title, "Meine Regeln")
        self.assertEqual(len(ids.specs), 1)
        projectids.use(p, None)
        self.assertIsNone(p.ids)
        self.assertEqual(p.ids_in_force(), default)
        self.assertTrue(created.exists(), "going back keeps the file")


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


class Snapshots(unittest.TestCase):

    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.project = Project.create(Path(self.tmp.name) / "p", "Test", "schaltposten")

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_cleanup_keeps_named_and_newest_automatic_snapshots(self) -> None:
        for i in range(5):
            take_snapshot(self.project, f"auto {i}", automatic=True)
        named = take_snapshot(self.project, "von Hand")
        snapshots = list_snapshots(self.project)
        suggested = cleanup_candidates(snapshots, keep=3)
        self.assertEqual(len(suggested), 2)
        self.assertNotIn(named.folder, [s.folder for s in suggested])
        newest = sorted((s for s in snapshots if s.automatic), key=lambda s: (s.at, s.folder.name))[-3:]
        self.assertFalse({s.folder for s in newest} & {s.folder for s in suggested})
        self.assertGreater(delete_snapshots(suggested), 0)
        self.assertEqual(len(list_snapshots(self.project)), 4)

    def test_the_preview_goes_along(self) -> None:
        """Das Vorschaubild liegt unter out/: Ein Stand nimmt es mit, Wiederherstellen
        bringt seines zurück (das bisherige steckt im Sicherheitsstand), Löschen nimmt
        nur den Stand weg."""
        p = self.project
        p.preview_path.parent.mkdir(parents=True, exist_ok=True)
        p.preview_path.write_bytes(b"erstes Bild")
        snapshot = take_snapshot(p, "mit Bild")
        self.assertEqual((snapshot.folder / PREVIEW_FILE).read_bytes(), b"erstes Bild")
        p.preview_path.write_bytes(b"zweites Bild")
        restored = restore_snapshot(p, snapshot)
        self.assertEqual(restored.preview_path.read_bytes(), b"erstes Bild")
        safety = next(s for s in list_snapshots(restored) if s.label == "vor Wiederherstellung")
        self.assertEqual((safety.folder / PREVIEW_FILE).read_bytes(), b"zweites Bild")
        delete_snapshot(snapshot)
        self.assertFalse(snapshot.folder.exists())
        self.assertEqual(restored.preview_path.read_bytes(), b"erstes Bild")


if __name__ == "__main__":
    unittest.main()
