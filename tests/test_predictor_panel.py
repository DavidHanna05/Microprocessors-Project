# Tests for gui/panels/predictor_panel.py (Member 4). Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Only GUI tests import Tkinter; core/ never does
import unittest  # Python's built-in test framework

from gui.panels.predictor_panel import PredictorPanel, preview_snapshot  # The panel and a fake snapshot


class TestPredictorPanel(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()  # Needs a display
        except tk.TclError:  # No screen: skip instead of failing
            raise unittest.SkipTest("no display available")
        self.root.withdraw()  # Do not show the window during tests
        self.panel = PredictorPanel(self.root)

    def tearDown(self):
        self.root.destroy()

    def rows(self, table):  # Cell texts of every row
        return [tuple(str(v) for v in table.item(i, "values")) for i in table.get_children()]

    def test_render_counter_stations_and_log(self):
        snapshot = preview_snapshot()
        branch = snapshot["components"]["branch"]
        branch["bits"], branch["state_name"] = "11", "strongly taken"  # Start state
        branch["log"] = branch["log"][1:]  # Only the mispredicted entry
        self.panel.render(snapshot)
        self.assertEqual(self.panel.state_label.cget("text"),
                         "2-bit counter: 11 (strongly taken)   Next prediction: taken")
        self.assertEqual(len(self.rows(self.panel.station_table)), 1)  # B1
        log = self.rows(self.panel.log_table)
        self.assertEqual(len(log), 1)
        self.assertEqual(log[0], ("29", "BNE R1, R2, LOOP", "taken", "not taken", "MISPREDICTED - flushed"))
        item = self.panel.log_table.get_children()[0]
        self.assertIn("miss", self.panel.log_table.item(item, "tags"))  # Highlighted

    def test_missing_branch_key(self):
        self.panel.render(preview_snapshot())  # Fill first
        self.panel.render({"cycle": 0, "components": {}})  # No "branch": must not crash
        self.assertEqual(self.panel.state_label.cget("text"), "No branch unit")
        self.assertEqual(self.rows(self.panel.log_table), [])  # Tables cleared
        self.assertEqual(self.rows(self.panel.station_table), [])


if __name__ == "__main__":
    unittest.main()
