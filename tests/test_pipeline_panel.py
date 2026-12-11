# Tests for gui/panels/pipeline_window.py and its place in the main window (Member 5).
# Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Real config
from core.engine import Engine  # Real cycle loop, so the panel draws real snapshots
from core.pipeline import build_pipeline  # Real registers, memory and cache (Member 4's are merged now)
from tests.test_pipeline import ins  # Instruction builder

# L.D F0,0(R1) then ADD.D F2,F0,F4: one load-use stall (see tests/test_pipeline.py, test 2)
PROGRAM = [ins(0, "L.D", "F0", "R1", immediate=0, raw="L.D F0,0(R1)"),
           ins(1, "ADD.D", "F2", "F0", "F4", raw="ADD.D F2,F0,F4")]


def make_engine():  # Regular mode engine with a 1-cycle cache, so the table is short
    return Engine(Config(cache_miss_penalty=0), PROGRAM, build_pipeline)


class TestPipelinePanel(unittest.TestCase):
    def setUp(self):
        import tkinter as tk  # Imported here, like the other GUI tests, so core tests never need Tk
        from gui.panel import apply_theme
        from gui.panels.pipeline_window import PipelineWindow
        try:
            self.root = tk.Tk()
        except tk.TclError:  # No display: GUI tests cannot run
            self.skipTest("no display")
        self.root.withdraw()  # Do not show the window
        apply_theme(self.root)
        self.panel = PipelineWindow(self.root)
        self.engine = make_engine()

    def tearDown(self):
        self.root.destroy()

    def table_rows(self, table):  # Every row of a Treeview as a list of cell texts
        return [list(table.item(item, "values")) for item in table.get_children()]

    def test_stage_table_after_run(self):
        self.engine.run()  # 8 cycles: ADD.D writes back in cycle 8
        self.panel.render(self.engine.current())
        table = self.panel.stage_table
        self.assertEqual(list(table["columns"]), ["instruction", "cache"] + [str(c) for c in range(1, 9)])
        rows = self.table_rows(table)
        self.assertEqual(rows[0], ["L.D F0,0(R1)", "block 0 miss", "IF", "ID", "EX", "MEM", "WB", "", "", ""])
        self.assertEqual(rows[1], ["ADD.D F2,F0,F4", "", "", "IF", "ID", "s", "A1", "A2", "MEM", "WB"])
        self.assertIn("Stalls so far: 1", self.panel.title.cget("text"))
        self.assertIn("(finished)", self.panel.title.cget("text"))

    def test_previous_shows_fewer_columns(self):  # The table follows the shown cycle, not the newest one
        self.engine.run()
        self.engine.previous()
        self.engine.previous()
        self.engine.previous()  # Cycle 5
        self.panel.render(self.engine.current())
        self.assertEqual(len(self.panel.stage_table["columns"]), 2 + 5)
        self.assertEqual(self.table_rows(self.panel.stage_table)[1][2:], ["", "IF", "ID", "s", "A1"])

    def test_registers_cache_and_memory(self):
        self.engine.run()
        self.panel.render(self.engine.current())
        fp = self.panel.registers.fp_table  # Member 4's registers panel inside ours
        self.assertEqual(list(fp.item("F0", "values")), ["F0", "4.00", ""])  # Loaded from address 0, decimal
        self.assertIn("Hits: 0   Misses: 1", self.panel.cache.summary.cget("text"))  # Member 4's cache panel
        memory = self.table_rows(self.panel.memory_table)
        self.assertEqual(memory[0], ["0-7", "00000000 00000000 00000000 00000000 00000000 00000000 00010000 01000000",
                                     "4.00"])  # Bytes in binary and the double
        self.panel.memory_view.set("Word (4 bytes)")  # "Show as" drop-down: 4-byte rows as integers
        self.panel._fill_memory(self.panel.last_memory)
        memory = self.table_rows(self.panel.memory_table)
        self.assertEqual(memory[0], ["0-3", "00000000 00000000 00000000 00000000", "0"])  # Low half of 4.00 (little-endian)

    def test_cycle_0_lists_the_program_with_no_stages(self):  # After loading, the instructions show at once
        self.panel.render(self.engine.current())
        self.assertEqual(self.table_rows(self.panel.stage_table), [["L.D F0,0(R1)", ""], ["ADD.D F2,F0,F4", ""]])
        self.assertIn("Cycle 0", self.panel.title.cget("text"))


class TestMainWindowShowsPipeline(unittest.TestCase):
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

    def test_regular_mode_shows_pipeline_panel_instead_of_grid(self):
        self.window.set_engine(make_engine())  # A pipeline engine: no stations in its snapshot
        self.window.engine.run()
        self.window.refresh()  # Must not ask the stations panel to draw (it would crash)
        self.assertTrue(self.window.pipeline_panel.winfo_manager())  # Packed = shown
        self.assertFalse(self.window.grid_frame.winfo_manager())  # Grid hidden
        self.assertEqual(len(self.window.pipeline_panel.stage_table.get_children()), 2)

    def test_register_preload_in_regular_mode(self):  # Clarification 11 in the pipeline view
        self.window.set_engine(make_engine())  # Cycle 0 of a pipeline run
        registers = self.window.pipeline_panel.registers  # Member 4's panel inside the pipeline view
        self.assertTrue(registers.apply_edit("F4", "1.5"))  # Same as double-clicking F4 and typing 1.5
        self.assertEqual(self.window.engine.config.fp_registers["F4"], 1.5)  # Stored in the config
        self.assertEqual(list(registers.fp_table.item("F4", "values")), ["F4", "1.50", ""])  # Shown at once
        self.window.engine.run()  # ADD.D F2 = F0 (4.0 from memory) + F4
        fp = {r["name"]: r["value"] for r in self.window.engine.current()["components"]["registers"]["fp"]}
        self.assertEqual(fp["F2"], 5.5)  # The run used the preloaded value

    def test_register_preload_refused_after_start(self):
        self.window.set_engine(make_engine())
        self.window.engine.next()  # Cycle 1: the run has started
        self.window.refresh()
        self.assertFalse(self.window.pipeline_panel.registers.apply_edit("F4", "1.5"))
        self.assertNotIn("F4", self.window.engine.config.fp_registers)

    def test_tomasulo_snapshot_shows_grid(self):
        from tests.test_main_window import FakeEngine  # Tomasulo-style snapshots with stations
        self.window.set_engine(FakeEngine())
        self.assertTrue(self.window.grid_frame.winfo_manager())
        self.assertFalse(self.window.pipeline_panel.winfo_manager())


if __name__ == "__main__":
    unittest.main()
