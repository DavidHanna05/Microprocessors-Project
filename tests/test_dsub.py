# Tests for DSUB (DSUB Rd, Rs, Rt) in Tomasulo mode: parser + issue + integer stations end to end.
# Added with DSUB (Tutorial 2, Exercise 1). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Default settings
from core.parser import parse_program  # Member 1: text -> Instructions
from core.simulator import make_engine  # Member 1: the full Tomasulo engine

EXERCISE_1 = ("LOOP: LD R1, 0(R2)\nDADDI R1, R1, #1\nSD R1, 0(R2)\nDADDI R2, R2, #4\nDSUB R4, R3, R2\n"
              "BNEZ R4, LOOP\nDADDI R5, R5, #1")  # Tutorial 2 Exercise 1, one instruction after the loop


def run(text, **config_values):  # Runs a program in Tomasulo mode to the end; returns the engine
    engine = make_engine(Config(**config_values), text)
    engine.run()
    return engine


def reg(engine, name):  # Value of a register at the end of the run
    return engine.get("registers").read(name)[0]


class TestDsub(unittest.TestCase):
    def test_parsed_with_two_source_registers(self):
        dsub = parse_program("DSUB R4, R3, R2")[0]
        self.assertEqual((dsub.dest, dsub.src1, dsub.src2, dsub.immediate), ("R4", "R3", "R2", None))

    def test_tomasulo_subtracts_the_second_register(self):  # I station uses Vk, not the immediate
        engine = run("ADDI R1, R0, #10\nADDI R2, R0, #3\nDSUB R3, R2, R1")
        self.assertEqual(reg(engine, "R3"), -7)  # 3 - 10

    def test_tomasulo_runs_exercise_1_loop(self):  # Two iterations, then the loop exits
        engine = run(EXERCISE_1, int_registers={"R2": 0, "R3": 8})
        self.assertTrue(engine.finished)
        self.assertEqual((reg(engine, "R2"), reg(engine, "R4"), reg(engine, "R5")), (8, 0, 1))


if __name__ == "__main__":
    unittest.main()
