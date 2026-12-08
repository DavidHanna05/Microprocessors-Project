# Tests for gui/panels/registers_panel.py (Member 4). Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Only GUI tests import Tkinter; core/ never does
import unittest  # Python's built-in test framework

from gui.panels.registers_panel import RegistersPanel, preview_snapshot  # The panel and a fake snapshot


class TestRegistersPanel(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()  # Needs a display
        except tk.TclError:  # No screen: skip instead of failing
            raise unittest.SkipTest("no display available")
        self.root.withdraw()  # Do not show the window during tests
        self.panel = RegistersPanel(self.root)
        self.errors = []  # Error messages instead of pop-ups
        self.panel.show_error = self.errors.append
        self.edits = []  # (name, text) handed to the main window
        self.panel.on_edit = lambda name, text: self.edits.append((name, text))

    def tearDown(self):
        self.root.destroy()

    def row(self, table, name):  # Cell texts of one register's row
        return tuple(str(v) for v in table.item(name, "values"))

    def test_1_render_values_and_qi(self):
        self.panel.render(preview_snapshot())
        self.assertEqual(self.row(self.panel.fp_table, "F4"), ("F4", "4.00", "L1"))  # Decimal, waiting on L1
        self.assertEqual(self.row(self.panel.fp_table, "F6"), ("F6", "2.50", ""))  # Ready: empty Qi
        self.assertEqual(self.row(self.panel.int_table, "R2"), ("R2", "32", ""))  # Plain int
        self.assertIn("busy", self.panel.fp_table.item("F4", "tags"))  # Waiting row highlighted
        self.assertEqual(len(self.panel.int_table.get_children()), 32)
        self.assertEqual(len(self.panel.fp_table.get_children()), 32)

    def test_2_missing_registers_key(self):
        self.panel.render(preview_snapshot())  # Fill first
        self.panel.render({"cycle": 3, "components": {}})  # No "registers": must not crash
        self.assertEqual(len(self.panel.int_table.get_children()), 0)  # Tables cleared
        self.assertEqual(len(self.panel.fp_table.get_children()), 0)

    def test_3_edit_only_at_cycle_0(self):
        snapshot = preview_snapshot()  # Cycle 0
        self.panel.render(snapshot)
        self.panel.apply_edit("F4", "2.5")
        self.assertEqual(self.edits, [("F4", "2.5")])  # Handed to the main window
        snapshot["cycle"] = 1  # The run has started
        self.panel.render(snapshot)
        self.panel.apply_edit("F4", "7")
        self.assertEqual(self.edits, [("F4", "2.5")])  # Not called again

    def test_bad_input_shows_error(self):
        self.panel.render(preview_snapshot())
        self.panel.apply_edit("R0", "5")  # R0 cannot change
        self.panel.apply_edit("F2", "abc")  # Not a number
        self.panel.apply_edit("R3", "2.5")  # Integer register needs an int
        self.assertEqual(self.edits, [])  # Nothing handed on
        self.assertEqual(len(self.errors), 3)  # One message each


if __name__ == "__main__":
    unittest.main()
