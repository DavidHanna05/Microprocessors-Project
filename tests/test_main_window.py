# Tests for gui/main_window.py and gui/panel.py (Member 4 step 1, written by Member 2).
# Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Only GUI tests import Tkinter; core/ never does
import unittest  # Python's built-in test framework

from gui.panels.stations_panel import preview_snapshot  # A valid snapshot for the stations panel


class FakeEngine:  # Just enough of Engine for the window: a counter and saved snapshots
    def __init__(self):
        self.cycle = 0  # Newest simulated cycle
        self.view = 0  # Cycle shown
        self.resets = 0

    def current(self):
        snapshot = preview_snapshot()  # Stations and CDB parts the panels need
        snapshot["cycle"] = self.view
        snapshot["finished"] = self.view == 3  # Pretend the program ends in cycle 3
        return snapshot

    def next(self):
        if self.view < self.cycle:
            self.view += 1
        elif self.cycle < 3:
            self.cycle += 1
            self.view = self.cycle

    def previous(self):
        if self.view > 0:
            self.view -= 1

    def run(self):
        self.cycle = 3
        self.view = 3

    def reset(self):
        self.cycle = 0
        self.view = 0
        self.resets += 1


class TestMainWindow(unittest.TestCase):
    def setUp(self):
        from gui.main_window import MainWindow
        try:
            self.window = MainWindow()
        except tk.TclError:  # No screen: skip instead of failing
            self.skipTest("no display available")
        self.window.withdraw()  # Do not show the window during tests
        self.engine = FakeEngine()
        self.window.set_engine(self.engine)

    def tearDown(self):
        self.window.destroy()

    def counter(self):
        return self.window.cycle_label.cget("text")

    def test_opens_at_cycle_0(self):
        self.assertEqual(self.counter(), "Cycle 0")

    def test_next_and_previous_change_counter(self):
        self.window.next()
        self.window.next()
        self.assertEqual(self.counter(), "Cycle 2")
        self.window.previous()
        self.assertEqual(self.counter(), "Cycle 1")

    def test_run_to_end_and_reset(self):
        self.window.run_to_end()
        self.assertEqual(self.counter(), "Cycle 3  (finished)")
        self.window.reset()
        self.assertEqual(self.counter(), "Cycle 0")

    def test_all_six_slots_exist(self):
        self.assertEqual(len(self.window.panels), 6)

    def test_stations_panel_is_drawn(self):
        from gui.panels.stations_panel import StationsPanel
        stations = self.window.panels[1]  # Slot (0, 1): Member 2
        self.assertIsInstance(stations, StationsPanel)
        self.assertEqual(len(stations.tables["A"].get_children()), 3)  # Rows came from the snapshot

    def test_real_demo_engine(self):  # The real stations + CDB on Lecture 11-12 Example 1
        from demo_p2 import demo_build
        from core.config import Config
        from core.engine import Engine
        self.window.set_engine(Engine(Config(), [], demo_build))
        self.window.run_to_end()
        self.assertEqual(self.counter(), "Cycle 57  (finished)")  # DIV.D writes in 57
        self.window.reset()
        self.assertEqual(self.counter(), "Cycle 0")
        self.window.run_to_end()  # Reset rebuilt the plan: same run again
        self.assertEqual(self.counter(), "Cycle 57  (finished)")


if __name__ == "__main__":
    unittest.main()
