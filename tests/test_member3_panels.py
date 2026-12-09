# Tests for Member 3's panels (step 6) and the demo run. Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Needed to create the widgets
import unittest  # Python's built-in test framework

from gui.panels.buffers_panel import BuffersPanel, cell_text  # Panel and its cell formatting
from gui.panels.memory_window import MemoryWindow  # Memory window
from demo_p3 import make_engine  # Real engine, memory, buffers, stations, CDB + simple stand-ins


class TestDemoRun(unittest.TestCase):  # The demo program, end to end, without a window
    def test_timings_and_values(self):
        engine = make_engine()
        engine.run()
        rows = [(r.issue_cycle, r.exec_start, r.exec_end, r.write_cycle) for r in engine.issued]
        self.assertEqual(rows, [
            (1, 2, 12, 13),  # L.D F0, 0: miss (1 + 10 cycles), CDB in 13
            (2, 3, 3, 4),  # L.D F2, 8: hit (block 0 already loaded by the first access)
            (3, 4, 14, 15),  # S.D 16: block 1 miss, executes 4..14, writes memory in 15
            (15, 16, 16, 17),  # L.D F6, 16: address clash, issued only after the store left its buffer
            (16, 17, 27, 28),  # L.D F8, 40: block 2 miss
        ])
        memory = engine.get("memory")
        self.assertEqual(memory.read_value(16, "L.D"), 6.0)  # Store changed 16-23 from 3.0 to 6.0
        self.assertEqual(engine.history[14]["components"]["memory"]["doubles"][2], 3.0)  # Old value before the write
        self.assertEqual(engine.history[15]["components"]["memory"]["doubles"][2], 6.0)  # New value in the write cycle


class TestPanels(unittest.TestCase):  # Draw real snapshots into the widgets
    def setUp(self):
        try:
            self.root = tk.Tk()  # Needs a screen; skip on machines without one
        except tk.TclError:
            self.skipTest("No display available for Tkinter")
        self.root.withdraw()  # Do not actually show the window during tests
        self.engine = make_engine()

    def tearDown(self):
        self.root.destroy()

    def test_cell_text(self):
        self.assertEqual([cell_text(None), cell_text(True), cell_text(4.0), cell_text(7)], ["", "Yes", "4.00", "7"])
        self.assertEqual(cell_text([(0, "miss"), (1, "hit")]), "block 0 miss, block 1 hit")

    def test_buffers_panel_shows_rows(self):
        panel = BuffersPanel(self.root)
        for _ in range(3):  # Cycle 3: both loads in L1/L2, the store in S1
            self.engine.next()
        panel.render(self.engine.current())
        loads = [panel.load_table.item(i, "values") for i in panel.load_table.get_children()]
        self.assertEqual(len(loads), 3)  # One table row per load buffer
        self.assertEqual(loads[0][:4], ("L1", "Yes", "L.D", "0"))  # Tag, busy, op, address
        self.assertEqual(loads[1][5], "block 0 hit")  # L.D F2 hit block 0
        stores = [panel.store_table.item(i, "values") for i in panel.store_table.get_children()]
        self.assertEqual(stores[0][:5], ("S1", "Yes", "S.D", "16", "6.00"))  # Store row with its value

    def group(self, window, start):  # (binary of the 8 bytes from start, value shown for the group)
        rows = [[str(v) for v in window.table.item(str(a), "values")] for a in range(start, start + 8)]  # One row per byte
        self.assertEqual([r[0] for r in rows], [str(a) for a in range(start, start + 8)])  # One address per row
        values = [r[2] for r in rows if r[2] != ""]  # Only one row of the group shows the value
        self.assertEqual(len(values), 1)
        return [r[1] for r in rows], values[0]

    def test_memory_window_rows_and_preload(self):
        window = MemoryWindow(self.root, self.engine, lambda: None)
        window.render(self.engine.current())
        self.assertEqual(self.group(window, 0), (["0100 0000", "0001 0000"] + ["0000 0000"] * 6, "4.00"))  # 4.0 = 40 10 00 ...
        window.address_entry.insert(0, "80")  # Preload 2.5 as a double at 80
        window.value_entry.insert(0, "2.5")
        window._preload()
        window.render(self.engine.current())
        self.assertEqual(self.group(window, 80), (["0100 0000", "0000 0100"] + ["0000 0000"] * 6, "2.50"))  # 40 04 00 ...
        self.assertEqual(self.engine.config.memory_preload[80], 0x40)  # Kept in the config, so Reset keeps it

    def test_main_window_shows_our_panel_and_memory(self):  # Slot (1, 0) and the Memory button
        from gui.main_window import MainWindow
        window = MainWindow()
        window.withdraw()
        try:
            window.set_engine(self.engine)
            self.assertIsInstance(window.panels[2], BuffersPanel)  # Third slot = "Load / store buffers"
            window.open_memory()  # The Memory button
            self.assertIsInstance(window.memory_window, MemoryWindow)
            window.run_to_end()
            self.assertEqual(window.cycle_label.cget("text"), "Cycle 28  (finished)")
            self.assertEqual(self.group(window.memory_window, 16),
                             (["0100 0000", "0001 1000"] + ["0000 0000"] * 6, "6.00"))  # Window followed the run
        finally:
            window.destroy()

    def test_preload_refused_during_run(self):
        window = MemoryWindow(self.root, self.engine, lambda: None)
        self.engine.next()  # Cycle 1: the run has started
        window.address_entry.insert(0, "80")
        window.value_entry.insert(0, "1")
        window._preload()
        self.assertIn("only allowed before the run", window.message.cget("text"))
        self.assertEqual(self.engine.config.memory_preload, {})  # Nothing changed


if __name__ == "__main__":
    unittest.main()
