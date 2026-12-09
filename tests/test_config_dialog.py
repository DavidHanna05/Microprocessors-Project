# Tests for gui/config_dialog.py and the total cycles comparison (Member 5).
# Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework
from unittest import mock  # Replaces the dialog with a fixed answer in the main window tests

from core.config import Config  # Real config
from core.engine import Engine  # Real cycle loop
from core.pipeline import build_pipeline  # Real regular pipeline engine parts
from gui.config_dialog import LATENCY_GROUPS, make_config  # No Tk needed for the form logic
from tests.test_pipeline import ins  # Instruction builder

PROGRAM = [ins(0, "L.D", "F0", "R1", immediate=0, raw="L.D F0,0(R1)"),
           ins(1, "ADD.D", "F2", "F0", "F4", raw="ADD.D F2,F0,F4")]


def form(config):  # The texts the form shows for a config (what the user sees before typing)
    latencies = {op: str(config.latencies[op]) for _, ops in LATENCY_GROUPS for op in ops}
    stations = {letter: str(size) for letter, size in config.station_sizes.items()}
    cache = {name: str(getattr(config, name))
             for name in ("cache_size", "block_size", "cache_hit_latency", "cache_miss_penalty")}
    return latencies, stations, cache


class TestMakeConfig(unittest.TestCase):  # The logic behind the OK button
    def test_valid_changes(self):
        base = Config(fp_registers={"F4": 2.5}, memory_preload={80: 1})
        latencies, stations, cache = form(base)
        latencies["MUL.D"] = "7"
        stations["A"] = " 5 "  # Spaces are allowed
        cache["cache_miss_penalty"] = "20"
        config, errors = make_config(base, latencies, stations, cache)
        self.assertEqual(errors, [])
        self.assertEqual(config.latencies["MUL.D"], 7)
        self.assertEqual(config.station_sizes["A"], 5)
        self.assertEqual(config.cache_miss_penalty, 20)
        self.assertEqual(config.fp_registers, {"F4": 2.5})  # Preloads kept
        self.assertEqual(config.memory_preload, {80: 1})
        self.assertEqual(config.latencies["MUL.S"], base.latencies["MUL.S"])  # Hidden .S latencies kept
        self.assertEqual(base.latencies["MUL.D"], 10)  # The old config is not changed
        config.fp_registers["F6"] = 1.0
        self.assertNotIn("F6", base.fp_registers)  # And shares nothing with it

    def test_not_a_number(self):
        latencies, stations, cache = form(Config())
        latencies["ADD.D"] = "two"
        stations["L"] = "1.5"
        _, errors = make_config(Config(), latencies, stations, cache)
        self.assertEqual(errors, ["Latency of ADD.D must be a whole number, not 'two'",
                                  "Size of L stations must be a whole number, not '1.5'"])

    def test_invalid_cache_size_uses_validate(self):  # Numbers that make no sense: Config.validate() says why
        latencies, stations, cache = form(Config())
        cache["cache_size"] = "100"  # Not a multiple of the 16-byte block
        latencies["DIV.D"] = "0"
        _, errors = make_config(Config(), latencies, stations, cache)
        self.assertIn("Cache size must be a whole number of blocks", errors)
        self.assertIn("Latency of DIV.D must be at least 1", errors)


class TestDialog(unittest.TestCase):
    def setUp(self):
        import tkinter as tk  # GUI tests import Tk here, so the tests above run without a display
        from gui.config_dialog import ConfigDialog
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display")
        self.root.withdraw()
        self.dialog = ConfigDialog(self.root, Config(latencies=dict(Config().latencies, **{"MUL.D": 7})))

    def tearDown(self):
        self.root.destroy()

    def set_text(self, entry, text):
        entry.delete(0, "end")
        entry.insert(0, text)

    def test_filled_with_current_values(self):
        self.assertEqual(self.dialog.latency_entries["MUL.D"].get(), "7")
        self.assertEqual(self.dialog.station_entries["B"].get(), "1")
        self.assertEqual(self.dialog.cache_entries["block_size"].get(), "16")
        self.assertNotIn("MUL.S", self.dialog.latency_entries)  # .S not shown (clarification 9)

    def test_invalid_input_shows_errors_and_stays_open(self):
        self.set_text(self.dialog.cache_entries["cache_size"], "100")
        self.dialog.ok()
        self.assertIn("Cache size must be a whole number of blocks", self.dialog.errors.cget("text"))
        self.assertTrue(self.dialog.winfo_exists())  # Still open
        self.assertIsNone(self.dialog.result)

    def test_valid_input_returns_config_and_closes(self):
        self.set_text(self.dialog.latency_entries["ADD.D"], "4")
        self.set_text(self.dialog.cache_entries["cache_hit_latency"], "2")
        dialog = self.dialog
        dialog.ok()
        self.assertEqual(dialog.result.latencies["ADD.D"], 4)
        self.assertEqual(dialog.result.cache_hit_latency, 2)
        self.assertFalse(dialog.winfo_exists())  # Closed

    def test_defaults_button(self):
        self.dialog.fill_defaults()
        self.assertEqual(self.dialog.latency_entries["MUL.D"].get(), "10")  # Back to the default latency


class TestMainWindow(unittest.TestCase):  # Config button and total cycles, Tomasulo vs pipeline
    def setUp(self):
        import tkinter as tk
        from gui.main_window import MainWindow
        try:
            self.window = MainWindow()
        except tk.TclError:
            self.skipTest("no display")
        self.window.withdraw()

    def tearDown(self):
        self.window.destroy()

    def pipeline_engine(self, config=None):
        return Engine(config or Config(cache_miss_penalty=0), PROGRAM, build_pipeline)

    def test_config_restarts_the_loaded_program(self):
        self.window.set_engine(self.pipeline_engine())
        self.window.engine.run()  # 8 cycles with a 1-cycle cache
        new = Config(cache_miss_penalty=10)
        with mock.patch("gui.main_window.ask_config", return_value=new):
            self.window.open_config()
        engine = self.window.engine
        self.assertIs(engine.config, new)
        self.assertEqual(engine.cycle, 0)  # Fresh run
        engine.run()
        self.assertEqual(engine.cycle, 8 + 10)  # The load miss now pays the penalty

    def test_config_before_any_program_is_kept(self):
        new = Config(block_size=8)
        with mock.patch("gui.main_window.ask_config", return_value=new):
            self.window.open_config()
        self.assertIs(self.window.settings, new)  # Ready for the next program

    def test_cancel_changes_nothing(self):
        self.window.set_engine(self.pipeline_engine())
        engine = self.window.engine
        with mock.patch("gui.main_window.ask_config", return_value=None):
            self.window.open_config()
        self.assertIs(self.window.engine, engine)

    def test_total_cycles_of_both_modes(self):
        from tests.test_main_window import FakeEngine  # Tomasulo-style snapshots; finishes in cycle 3
        self.window.set_engine(FakeEngine())
        self.window.run_to_end()
        self.window.set_engine(self.pipeline_engine())  # As after switching mode
        text = self.window.pipeline_panel.totals.cget("text")
        self.assertIn("Tomasulo: 3 cycles", text)
        self.assertIn("Regular pipeline: not run yet", text)  # Not finished yet
        self.window.run_to_end()
        self.assertIn("Regular pipeline: 8 cycles", self.window.pipeline_panel.totals.cget("text"))

    def test_new_settings_clear_the_totals(self):
        self.window.set_engine(self.pipeline_engine())
        self.window.run_to_end()
        with mock.patch("gui.main_window.ask_config", return_value=Config()):
            self.window.open_config()
        self.assertEqual(self.window.totals, {"tomasulo": None, "pipeline": None})


if __name__ == "__main__":
    unittest.main()
