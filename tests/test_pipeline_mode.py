# Tests for switching between Tomasulo and regular pipeline mode (Member 5, clarification 6).
# Run: python -m unittest discover -s tests -t .

import tkinter as tk  # Only GUI tests import Tkinter; core/ never does
import unittest  # Python's built-in test framework
from unittest import mock  # Replaces a function or pop-up for one test

from core.config import Config  # Real config
from core.engine import Component, Engine  # Real cycle loop
from gui.main_window import MainWindow  # The window whose change_mode is tested
from tests.test_pipeline import FakeCache, FakeRegisters, build_with_fakes, ins  # Fakes for Member 4's parts
from core.memory import Memory  # Member 3's real memory


class Scribbler(Component):  # Stand-in for Tomasulo: changes registers, memory and cache for 3 cycles
    def __init__(self, engine):
        super().__init__(engine)
        self.left = 3  # Cycles of work

    def execute(self, cycle):
        if self.left > 0:
            self.engine.get("registers").write("F2", 99.0)  # Dirty a register
            self.engine.get("memory").write_bytes(16, bytes([0xFF] * 8))  # Dirty memory
            self.engine.get("cache").access(0, 8, False)  # Fill a cache block
            self.left -= 1

    def is_idle(self):
        return self.left == 0


def fake_tomasulo_build(engine):  # Same shared parts as the real Tomasulo build, plus the scribbler
    engine.add_component("registers", FakeRegisters(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", FakeCache(engine))
    engine.add_component("tomasulo", Scribbler(engine))


def fake_pipeline_engine(config, program):  # make_pipeline_engine with fakes instead of Member 4's stubs
    return Engine(config, program, build_with_fakes)  # TODO(Member 4): drop once registers/cache exist


class TestModeSwitch(unittest.TestCase):
    PROGRAM = [ins(0, "L.D", "F2", "R1", immediate=0), ins(1, "S.D", None, "R1", "F2", 16)]

    def setUp(self):
        try:
            self.window = MainWindow()
        except tk.TclError:  # No display (e.g. a server): GUI tests cannot run
            self.skipTest("no display")
        self.window.withdraw()  # Do not show the window
        self.window.refresh = lambda: None  # TODO(Member 2): stations panel needs .get("stations") to draw pipeline snapshots
        patcher = mock.patch("gui.main_window.make_pipeline_engine", fake_pipeline_engine)
        patcher.start()
        self.addCleanup(patcher.stop)
        config = Config(fp_registers={"F2": 1.5}, cache_miss_penalty=0)  # Preloaded F2 = 1.5
        self.window.set_engine(Engine(config, self.PROGRAM, fake_tomasulo_build))
        self.window.engine.run()  # Tomasulo stand-in leaves dirty state behind
        self.start_memory = Engine(config, self.PROGRAM, fake_tomasulo_build).get("memory").read_bytes(0, 80)

    def tearDown(self):
        self.window.destroy()

    def switch(self, mode):  # What clicking a mode radio button does
        self.window.mode.set(mode)
        self.window.change_mode()
        return self.window.engine

    def assert_fresh(self, engine):  # Cycle 0 and every part back to its starting state
        snapshot = engine.current()
        self.assertEqual(engine.cycle, 0)
        self.assertEqual(snapshot["cycle"], 0)
        self.assertEqual(len(engine.history), 1)  # No old cycles for Previous
        self.assertEqual(snapshot["components"]["registers"]["F2"], 1.5)  # Back to the preload, not 99.0
        self.assertEqual(engine.get("memory").read_bytes(0, 80), self.start_memory)  # Default memory
        self.assertEqual(engine.get("cache").blocks, set())  # Cache empty (clarification 5)
        self.assertEqual(snapshot["components"]["cache"], {"blocks": []})

    def test_tomasulo_to_pipeline_resets_everything(self):
        engine = self.switch("pipeline")
        self.assertIn("pipeline", engine.components)  # Really the pipeline now
        self.assertNotIn("tomasulo", engine.components)  # Only one simulator at a time
        self.assert_fresh(engine)
        self.assertEqual(engine.current()["components"]["pipeline"]["rows"], [])  # Empty timing table

    def test_pipeline_to_tomasulo_resets_everything(self):
        self.switch("pipeline").run()  # Pipeline run changes F2, memory and the cache
        engine = self.switch("tomasulo")
        self.assertIn("tomasulo", engine.components)
        self.assertNotIn("pipeline", engine.components)
        self.assert_fresh(engine)

    def test_switching_back_and_forth_gives_identical_pipeline_runs(self):
        first = self.switch("pipeline")
        first.run()
        self.switch("tomasulo").run()
        second = self.switch("pipeline")
        self.assert_fresh(second)
        second.run()
        self.assertEqual(second.current()["components"]["pipeline"], first.current()["components"]["pipeline"])

    def test_unsupported_program_stays_in_tomasulo(self):
        old = Engine(Config(), [ins(0, "ADD.S", "F1", "F2", "F3")], fake_tomasulo_build)  # .S: not in regular mode
        self.window.set_engine(old)
        with mock.patch("gui.main_window.messagebox.showerror") as error:
            engine = self.switch("pipeline")
        self.assertIs(engine, old)  # The run was kept
        self.assertEqual(self.window.mode.get(), "tomasulo")
        self.assertIn("ADD.S", error.call_args[0][1])  # The message names the refused opcode

    def load(self, text):  # What the Load program button does, with the file picker replaced
        self.window.on_load = lambda program_text: Engine(Config(), self.PROGRAM, fake_tomasulo_build)
        with mock.patch("gui.main_window.filedialog.askopenfilename", return_value="prog.txt"), \
                mock.patch("builtins.open", mock.mock_open(read_data=text)):
            self.window.load_program()
        return self.window.engine

    def test_load_in_regular_mode_stays_in_regular_mode(self):
        self.switch("pipeline")
        engine = self.load("L.D F2, 0(R1)")
        self.assertIn("pipeline", engine.current()["components"])  # A regular pipeline run, not Tomasulo
        self.assertEqual(self.window.mode.get(), "pipeline")
        self.assertEqual(engine.cycle, 0)

    def test_load_in_tomasulo_mode_stays_in_tomasulo(self):
        engine = self.load("L.D F2, 0(R1)")
        self.assertNotIn("pipeline", engine.current()["components"])
        self.assertEqual(self.window.mode.get(), "tomasulo")

    def test_load_unsupported_program_in_regular_mode_falls_back(self):
        self.switch("pipeline")
        with mock.patch("gui.main_window.make_pipeline_engine", side_effect=ValueError("Line 1: ADDI is not supported")), \
                mock.patch("gui.main_window.messagebox.showerror") as error:
            engine = self.load("ADDI R1, R0, #8")
        self.assertNotIn("pipeline", engine.current()["components"])  # Shown in Tomasulo instead
        self.assertEqual(self.window.mode.get(), "tomasulo")
        self.assertIn("ADDI", error.call_args[0][1])  # The user is told why

    def test_no_program_loaded(self):  # The mode can be picked first; the next Load program uses it
        self.window.engine = None
        self.switch("pipeline")
        self.assertIsNone(self.window.engine)  # Nothing to run yet
        self.assertEqual(self.window.mode.get(), "pipeline")  # The choice is kept
        engine = self.load("L.D F2, 0(R1)")
        self.assertIn("pipeline", engine.current()["components"])  # Loaded straight into regular mode


if __name__ == "__main__":
    unittest.main()
