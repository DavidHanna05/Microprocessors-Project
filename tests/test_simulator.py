# Integration test (Member 1, step 6): every program in tests/programs runs end to end with ALL the real
# components put together by core/simulator.py. Run: python -m unittest discover -s tests -t .

import glob  # Lists the test programs
import os
import struct  # Decodes the doubles stored in memory
import unittest

from core.config import Config
from core.simulator import COMPONENTS, make_engine  # Under test

PROGRAMS = os.path.join(os.path.dirname(__file__), "programs")


def run(name, **config):  # Runs a test program to the end and returns the engine
    with open(os.path.join(PROGRAMS, name)) as f:
        engine = make_engine(Config(**config), f.read())
    engine.run()
    return engine


class TestSimulator(unittest.TestCase):
    def test_build_registers_every_component_in_order(self):
        engine = run("example_loop.txt")
        self.assertEqual(list(engine.components), [name for name, _ in COMPONENTS])  # CLAUDE.md run order
        self.assertEqual(list(engine.components)[-1], "issue")  # Issue runs last in each phase

    def test_every_program_finishes(self):
        for path in sorted(glob.glob(os.path.join(PROGRAMS, "*.txt"))):
            with self.subTest(program=os.path.basename(path)):
                engine = run(os.path.basename(path))
                self.assertTrue(engine.finished)
                done = [r for r in engine.issued if not r.flushed]  # Every kept instruction wrote its result
                self.assertTrue(all(r.finished for r in done))

    def test_brief_example_loop_results(self):  # F4 = 2, F6 = 1: each element becomes x*2 + 1
        engine = run("example_loop.txt", fp_registers={"F4": 2.0, "F6": 1.0})
        memory = engine.get("memory")
        values = [struct.unpack(">d", memory.read_bytes(a, 8))[0] for a in range(0, 40, 8)]
        self.assertEqual(values, [9.0, 5.0, 7.0, 13.0, 5.0])  # 4 iterations changed 0-31; 32-39 untouched
        self.assertEqual(engine.get("registers").read("R1"), (32, None))
        self.assertEqual(sum(r.iteration == 4 and r.instruction.opcode == "BNE" for r in engine.issued), 1)
        flushed = [r.instruction.raw for r in engine.issued if r.flushed]
        self.assertEqual(flushed, ["L.D F0, 0(R1)"])  # Only the load issued after the exit misprediction
        self.assertEqual(engine.get("branch").predictor.bits(), "10")  # 11 -> T,T,T keep 11 -> N gives 10

    def test_bad_program_raises_parser_error(self):  # The GUI shows this message in a pop-up
        with self.assertRaises(ValueError):
            make_engine(Config(), "FOO R1, R2")

    def test_reset_rebuilds_a_fresh_run(self):
        engine = run("example_loop.txt")
        engine.reset()  # Calls build() again
        self.assertEqual((engine.cycle, engine.issued), (0, []))
        self.assertEqual(engine.get("issue").pc, 0)


if __name__ == "__main__":
    unittest.main()
