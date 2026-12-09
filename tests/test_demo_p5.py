# Tests for demo_p5.py (Member 5's demo) and starting the window in regular mode.
# Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework
from unittest import mock  # Replaces pop-ups in the window test

from core.config import Config  # Default settings
from core.engine import Engine  # Real cycle loop
from core.pipeline import build_pipeline  # Real regular pipeline
from demo_p5 import DEFAULT_PROGRAM, read_program  # The demo's program reader (Member 1's parser)


class TestReadProgram(unittest.TestCase):
    def test_reads_every_kind_of_line(self):
        program = read_program("LOOP: l.d f0, 8(r1) ; comment\n\n// only a comment\nMUL.D F2,F0,F4\nS.D F2, -8(R1)")
        load, mul, store = program
        self.assertEqual((load.index, load.opcode, load.dest, load.src1, load.immediate), (0, "L.D", "F0", "R1", 8))
        self.assertEqual((mul.dest, mul.src1, mul.src2), ("F2", "F0", "F4"))
        self.assertEqual((store.src1, store.src2, store.immediate, store.dest), ("R1", "F2", -8, None))

    def test_errors(self):
        for text, message in [("FOO F1", "Line 1: unknown opcode FOO"),  # Member 1's parser messages
                              ("ADD.D F2, F40, F4", "Line 1: bad register 'F40'"),
                              ("\nL.D F2, R1", "Line 2: bad memory operand 'R1'")]:
            with self.subTest(text=text):
                with self.assertRaises(ValueError) as error:
                    read_program(text)
                self.assertIn(message, str(error.exception))

    def test_default_program_runs(self):
        with open(DEFAULT_PROGRAM, encoding="utf-8") as file:
            engine = Engine(Config(), read_program(file.read()), build_pipeline)
        engine.run()
        self.assertEqual(engine.get("memory").read_value(16, "L.D"), 12.0)  # S.D F6 with F6 = 8 + 4


class TestWindowInRegularMode(unittest.TestCase):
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

    def test_switch_to_tomasulo_without_a_tomasulo_run(self):  # Started in regular mode, like the demo
        self.window.mode.set("pipeline")
        self.window.set_engine(Engine(self.window.settings, read_program("ADD.D F2, F0, F4"), build_pipeline))
        engine = self.window.engine
        self.window.mode.set("tomasulo")
        with mock.patch("gui.main_window.messagebox.showinfo") as info:
            self.window.change_mode()  # Used to crash: no Tomasulo build known
        info.assert_called_once()
        self.assertEqual(self.window.mode.get(), "pipeline")  # Stays in regular mode
        self.assertIs(self.window.engine, engine)  # Same run


if __name__ == "__main__":
    unittest.main()
