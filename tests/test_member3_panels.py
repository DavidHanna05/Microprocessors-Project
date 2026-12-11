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
            (2, 3, 13, 14),  # L.D F2, 8: also a miss: block 0 is still on its way (arrives after the first miss)
            (3, 4, 14, 15),  # S.D 16: block 1 miss, executes 4..14, writes memory in 15
            (16, 17, 17, 18),  # L.D F6, 16: address clash, issued the cycle AFTER the store writes (quiz 3 rule)
            (17, 18, 28, 29),  # L.D F8, 40: block 2 miss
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
        self.assertEqual(loads[1][5], "block 0 miss")  # L.D F2: block 0 booked by L1 but not arrived yet
        stores = [panel.store_table.item(i, "values") for i in panel.store_table.get_children()]
        self.assertEqual(stores[0][:5], ("S1", "Yes", "S.D", "16", "6.00"))  # Store row with its value

    def test_memory_window_rows_and_preload(self):
        window = MemoryWindow(self.root, self.engine, lambda: None)
        window.render(self.engine.current())
        first = window.table.item(window.table.get_children()[0], "values")
        self.assertEqual(first, ("0-7", "00000000 00000000 00000000 00000000 00000000 00000000 00010000 01000000",
                                 "4.00"))  # 4.00 in IEEE 754, little-endian: binary, then decimal
        window.address_entry.insert(0, "80")  # Preload 2.5 as a double at 80
        window.value_entry.insert(0, "2.5")
        window._preload()
        window.render(self.engine.current())
        row = window.table.item(window.table.get_children()[10], "values")  # Row 10 = addresses 80-87
        self.assertEqual(row, ("80-87", "00000000 00000000 00000000 00000000 00000000 00000000 00000100 01000000",
                               "2.50"))
        self.assertEqual(self.engine.config.memory_preload[87], 0x40)  # Kept in the config, so Reset keeps it (top byte last)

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
            self.assertEqual(window.cycle_label.cget("text"), "Cycle 29  (finished)")
            row = window.memory_window.table.item(window.memory_window.table.get_children()[2], "values")
            self.assertEqual(row, ("16-23", "00000000 00000000 00000000 00000000 00000000 00000000 00011000 01000000",
                                   "6.00"))  # Window followed the run
        finally:
            window.destroy()

    def test_word_view_and_word_preload(self):  # Drop-down on "Word (4 bytes)": 4-byte rows shown as integers
        window = MemoryWindow(self.root, self.engine, lambda: None)
        window.render(self.engine.current())
        window.type_box.set("Word (4 bytes)")  # What picking it in the drop-down does
        window._on_type_change()
        rows = [window.table.item(i, "values") for i in window.table.get_children()]
        self.assertEqual(len(rows), 1024 // 4)  # One row per 4 bytes
        self.assertEqual(rows[0], ("0-3", "00000000 00000000 00000000 00000000", "0"))  # Low half of 4.00 (little-endian)
        self.assertEqual(window.table.heading("value", "text"), "As word")
        window.address_entry.insert(0, "80")  # Preload the word 5 at 80
        window.value_entry.insert(0, "5")
        window._preload()
        window.render(self.engine.current())
        row = window.table.item(window.table.get_children()[20], "values")  # Row 20 = addresses 80-83
        self.assertEqual(row, ("80-83", "00000101 00000000 00000000 00000000", "5"))  # Little-endian: low byte first
        window.type_box.set("Double (8 bytes)")  # Back to doubles: 8-byte rows again
        window._on_type_change()
        self.assertEqual(len(window.table.get_children()), 1024 // 8)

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
