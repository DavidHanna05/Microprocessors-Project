# Tests for gui/panels/cache_panel.py (Member 4). Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Only GUI tests import Tkinter; core/ never does
import unittest  # Python's built-in test framework

from gui.panels.cache_panel import CachePanel, preview_snapshot  # The panel and a fake snapshot


class TestCachePanel(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()  # Needs a display
        except tk.TclError:  # No screen: skip instead of failing
            raise unittest.SkipTest("no display available")
        self.root.withdraw()  # Do not show the window during tests
        self.panel = CachePanel(self.root)

    def tearDown(self):
        self.root.destroy()

    def rows(self):  # Cell texts of every row
        return [tuple(str(v) for v in self.panel.table.item(i, "values")) for i in self.panel.table.get_children()]

    def test_render_slots_and_counters(self):
        self.panel.render(preview_snapshot())  # One valid slot (block 0), one invalid
        rows = self.rows()
        self.assertEqual(len(rows), 3)  # Valid 16-byte block: two rows of 8 bytes; empty slot: one row
        first, second, empty = rows
        self.assertEqual(first[:4], ("0", "Yes", "0", "0-7"))
        self.assertEqual(first[4], "00000000 " * 6 + "00010000 01000000")  # 4.0 in binary, little-endian
        self.assertEqual(second[:4], ("", "", "", "8-15"))  # Same block, next 8 bytes
        self.assertTrue(second[4].endswith("00000000 01000000"))  # 2.0 = ... 00 40
        self.assertEqual(empty[1:5], ("No", "-", "-", "-"))
        self.assertIn("Hits: 1", self.panel.summary.cget("text"))
        self.assertIn("Misses: 1", self.panel.summary.cget("text"))
        self.assertEqual(self.panel.last_access.cget("text"), "Last access: block 0 hit")

    def test_filling_slot(self):
        snapshot = preview_snapshot()
        slot = snapshot["components"]["cache"]["slots"][1]  # Second slot: a miss in progress
        slot.update({"valid": True, "filling": True, "block": 1, "start": 16, "end": 31})
        self.panel.render(snapshot)
        self.assertEqual(self.rows()[2][1:5], ("Filling", "1", "16-31", "waiting for memory (miss)"))  # No data yet

    def test_missing_cache_key(self):
        self.panel.render(preview_snapshot())  # Fill first
        self.panel.render({"cycle": 0, "components": {}})  # No "cache": must not crash
        self.assertEqual(self.rows(), [])  # Table cleared
        self.assertEqual(self.panel.summary.cget("text"), "No cache")


if __name__ == "__main__":
    unittest.main()
