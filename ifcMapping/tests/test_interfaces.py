"""
Die Python-Schnittstellen, auf die sich die App verlässt, als Tests: die drei
Panels mit ihren Signalen und Methoden, die Konventionen jedes Pakets, die
gemeinsamen Module in common/.  ARCHITECTURE.md nennt dieselben Namen; ändert
sich einer, schlägt dieser Test fehl, bevor die App es tut.

Nichts hier erzeugt ein Widget, darum laufen die Tests ohne Bildschirm.
"""

from __future__ import annotations

import inspect
import unittest

from PySide6 import QtCore

from common.variant import Variant


def names_of(signature: inspect.Signature) -> list[str]:
    """Die Parameternamen einer Signatur ohne self."""
    return [p for p in signature.parameters if p != "self"]


class PanelInterfaces(unittest.TestCase):

    def check(self, cls, signals: dict[str, int], methods: dict[str, list[str]]) -> None:
        """Prüft, dass cls diese Signale hat und die Methoden mit diesen ersten Parametern."""
        for name, arity in signals.items():
            signal = getattr(cls, name, None)
            self.assertIsInstance(signal, QtCore.Signal, f"{cls.__name__}.{name} is not a Signal")
        for name, params in methods.items():
            method = getattr(cls, name, None)
            self.assertTrue(callable(method), f"{cls.__name__}.{name} missing")
            got = names_of(inspect.signature(method))
            self.assertEqual(got[:len(params)], params, f"{cls.__name__}.{name}{got}")

    def test_schema_panel(self) -> None:
        from dxfSchema.gui.panel import SchemaPanel
        self.check(SchemaPanel,
                   {"changed": 0, "loaded": 1, "status": 2},
                   {"load": ["dxf_path", "edits_path", "model_path", "conv"],
                    "set_model": ["model_path"], "clear": [], "refresh": [],
                    "save_edits": [], "confirm_discard": [], "open_items": [],
                    "report": [], "append": ["level", "text"], "undo": [], "redo": []})

    def test_mapping_panel(self) -> None:
        from fdkMapping.gui.panel import MappingPanel
        self.check(MappingPanel,
                   {"finished": 1, "failed": 1, "status": 2, "busy_changed": 1},
                   {"configure": ["input_path", "mapping_path", "plant_path", "out_dir", "conv"],
                    "missing": [], "start": ["dry_run"], "set_dry_run": ["on"], "shutdown": []})
        self.assertIsInstance(MappingPanel.dry_run, property)

    def test_simulation_panel(self) -> None:
        from ifcSimulation.gui.panel import SimulationPanel
        self.check(SimulationPanel,
                   {"status": 2, "model_loaded": 1, "checked": 1,
                    "scenario_changed": 0, "selection_changed": 1, "ids_requested": 0},
                   {"load_ifc": ["path"], "load_json": ["path"], "clear": [],
                    "set_ids": ["path"], "set_conventions": ["conv"],
                    "scenario": [], "apply_scenario": ["data"], "apply_state": ["state"],
                    "run_check": [], "set_result": ["result"],
                    "select": ["gid"], "toggle": ["gid", "closed"], "reset_state": [],
                    "set_lens": ["lens_id"], "set_focus_type": ["key"],
                    "show_logic_table": [], "dock_logic_table": ["docked"], "hide_logic_table": [],
                    "show_rules": [], "show_report": [],
                    "summary": [], "check_summary": [], "snapshot": [],
                    "preview": ["width", "height"]})


class ConventionInterfaces(unittest.TestCase):

    def test_every_package_builds_conventions_from_a_variant(self) -> None:
        from dxfSchema.conventions import Conventions as Drawing
        from fdkMapping.conventions import Conventions as Mapping
        from ifcSimulation.conventions import Conventions as Sim
        empty = Variant("nowhere", {})
        for cls in (Drawing, Mapping, Sim):
            self.assertEqual(cls.from_variant(None), cls())
            self.assertEqual(cls.from_variant(empty), cls(), f"{cls.__module__}: an empty "
                             f"variant must give the defaults")

    def test_variant_accessors(self) -> None:
        v = Variant("x", {"a": {"b": 1}, "mapping": {"table": "m.csv"}})
        self.assertEqual(v.get("a", "b"), 1)
        self.assertIsNone(v.get("a", "c"))
        self.assertEqual(v.section("mapping"), {"table": "m.csv"})
        self.assertEqual(v.file("mapping", "table").name, "m.csv")
        self.assertEqual(v.id, "x")
        self.assertIsNone(v.based_on)
        self.assertEqual(set(v.files()), {"variant", "table"})
        copy = Variant("y", {"based_on": "x", "a": {"c": 2}}, base=v)
        self.assertEqual(copy.based_on, "x")
        self.assertEqual(copy.get("a", "b"), 1)
        self.assertEqual(copy.section("a"), {"b": 1, "c": 2})
        self.assertEqual(copy.file("mapping", "table").name, "m.csv")
        self.assertEqual(copy.effective(), {"a": {"b": 1, "c": 2}, "mapping": {"table": "m.csv"}})


class SharedModules(unittest.TestCase):

    def test_report(self) -> None:
        from common.report import Report, silent_sink
        r = Report(sink=silent_sink)
        r.step("a")
        r.note("b")
        r.warn("c")
        self.assertTrue(r.ok)
        self.assertEqual(r.summary(), "1 Warnung, keine Fehler")
        r.warn("c2")
        self.assertEqual(r.summary(), "2 Warnungen, keine Fehler")
        r.error("d")
        self.assertFalse(r.ok)
        self.assertEqual(r.summary(), "1 Fehler, 2 Warnungen")
        text = r.as_markdown("T", "src")
        for heading in ("Durchgeführt", "Hinweise", "Warnungen", "Fehler"):
            self.assertIn(heading, text)

    def test_the_wheel_guard(self) -> None:
        from PySide6 import QtWidgets
        from common import wheel
        self.assertEqual(names_of(inspect.signature(wheel.app_style)), [])
        self.assertTrue(issubclass(wheel.WheelStyle, QtWidgets.QProxyStyle))
        self.assertTrue(issubclass(wheel.PassWheel, QtCore.QObject))
        self.assertEqual(wheel.GUARDED, (QtWidgets.QComboBox, QtWidgets.QTabBar))

    def test_theme_and_widgets_exist(self) -> None:
        from common import editor, names, theme, variant, widgets
        for name in ("COLOURS", "STATUS_COLOURS", "STATUS_WORDS", "SOURCE_WORDS", "OPEN_LEVELS", "THEMES",
                     "PALETTES", "current_theme", "apply_theme", "set_theme", "notifier", "set_tone",
                     "tone_colour", "tint", "append_log", "make_log_pane"):
            self.assertTrue(hasattr(theme, name), name)
        self.assertEqual(names_of(inspect.signature(theme.tone_colour)), ["tone"])
        self.assertEqual(names_of(inspect.signature(names.known_as)), ["name", "candidates"])
        for name in ("load_variant", "find_variants", "default_variant", "ROOT", "VARIANTS_DIR", "VARIANT_FILE",
                     "BASED_ON"):
            self.assertTrue(hasattr(variant, name), name)
        self.assertIsInstance(theme.ThemeNotifier.changed, QtCore.Signal)
        self.assertEqual(names_of(inspect.signature(theme.apply_theme)), ["app", "name"])
        self.assertEqual(names_of(inspect.signature(theme.set_theme)), ["name"])
        self.assertFalse(hasattr(theme, "apply_dark_theme"), "replaced by apply_theme")
        from common import winframe
        for name in ("window_attributes", "follow", "style_window", "supported"):
            self.assertTrue(callable(getattr(winframe, name, None)), name)
        for name in ("DWMWA_USE_IMMERSIVE_DARK_MODE", "DWMWA_WINDOW_CORNER_PREFERENCE", "DWMWCP_DONOTROUND"):
            self.assertIsInstance(getattr(winframe, name, None), int, name)
        from common import translation
        self.assertEqual(names_of(inspect.signature(translation.install_translations)), ["app"])
        self.assertTrue(issubclass(translation.SwissTranslator, QtCore.QTranslator))
        self.assertEqual(translation.CATALOGUES, ("qtbase_de", "qtwebengine_de"))
        self.assertTrue(callable(translation.translations_folder))
        for name in ("heading", "muted", "open_path", "blend", "ToggleSwitch", "SegmentedSwitch", "FlowLayout",
                     "chip", "chips_row", "ScrollDialog", "clear_layout"):
            self.assertTrue(hasattr(widgets, name), name)
        self.assertEqual(names_of(inspect.signature(widgets.blend)), ["a", "b", "t"])
        self.assertIsInstance(widgets.SegmentedSwitch.chosen, QtCore.Signal)
        for name, params in (("set_options", ["options", "current"]), ("set_current", ["key"]),
                             ("current", [])):
            self.assertEqual(names_of(inspect.signature(getattr(widgets.SegmentedSwitch, name))), params, name)
        for name in ("TextFileEditor", "yaml_validator", "json_validator"):
            self.assertTrue(hasattr(editor, name), name)
        from common import graph, graphview
        for name in ("Adjacency", "Edge", "adjacency_of", "networks_of", "natural", "LEVELS"):
            self.assertTrue(hasattr(graph, name), name)
        self.assertTrue(callable(getattr(graphview.GraphView, "set_edges", None)))
        for name in ("load", "reload", "save", "set_read_only", "text"):
            self.assertTrue(callable(getattr(editor.TextFileEditor, name)), name)

    def test_ifc_simulation_public_names(self) -> None:
        import ifcSimulation
        for name in ifcSimulation.__all__:
            self.assertTrue(hasattr(ifcSimulation, name), name)
        from ifcSimulation import ids, ifc, modeljson
        for module, names in ((ids, ("parse_ids", "run_ids", "result_markdown", "result_to_json",
                                     "result_from_json", "describe_facet", "ifc_spelling")),
                              (modeljson, ("load_model_json", "adopt_default_state", "SCHEMA", "REQUIRED")),
                              (ifc, ("read_ifc",))):
            for name in names:
                self.assertTrue(hasattr(module, name), f"{module.__name__}.{name}")
        self.assertEqual(names_of(inspect.signature(ids.ifc_spelling)), ["text", "schema"])
        self.assertIsInstance(ids.Ids.schema, property)
        from ifcSimulation.gui.dialogs import IdsReportDialog
        self.assertEqual(names_of(inspect.signature(IdsReportDialog.__init__)),
                         ["parent", "result", "model_name", "on_select", "schema", "report_file",
                          "on_rule"])
        import dataclasses
        from common.widgets import SegmentedSwitch
        from ifcSimulation.gui.controls import LensBar
        from ifcSimulation.lenses import Lens
        self.assertEqual([f.name for f in dataclasses.fields(Lens)], ["id", "label", "paint", "hint"])
        self.assertTrue(issubclass(LensBar, SegmentedSwitch), "one switch for step 2 and step 3")


if __name__ == "__main__":
    unittest.main()
