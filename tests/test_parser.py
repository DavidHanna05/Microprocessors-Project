# Tests for the parser (Member 1, steps 1-2). Run: python -m unittest discover -s tests -t .

import os  # Builds the path to the example program
import unittest

from core.parser import parse_program  # Function under test

PROGRAMS = os.path.join(os.path.dirname(__file__), "programs")  # tests/programs/


def load(name):  # Reads a test program as text
    with open(os.path.join(PROGRAMS, name)) as f:
        return f.read()


class TestParserBasics(unittest.TestCase):  # Step 1
    def setUp(self):
        self.program = parse_program(load("example_loop.txt"))  # The brief's example loop

    def test_count_and_indexes(self):
        self.assertEqual(len(self.program), 8)  # "LOOP:" is not an instruction
        self.assertEqual([i.index for i in self.program], list(range(8)))  # index = position

    def test_load_fields(self):
        load_d = self.program[2]  # L.D F0, 0(R1)
        self.assertEqual(load_d.opcode, "L.D")
        self.assertEqual(load_d.dest, "F0")
        self.assertEqual(load_d.src1, "R1")  # Base register
        self.assertEqual(load_d.immediate, 0)  # Offset
        self.assertEqual(load_d.label, "LOOP")  # Label on its own line attaches to the next instruction

    def test_alu_addi_store_fields(self):
        mul = self.program[3]  # MUL.D F2, F0, F4
        self.assertEqual((mul.dest, mul.src1, mul.src2), ("F2", "F0", "F4"))
        addi = self.program[6]  # ADDI R1, R1, #8
        self.assertEqual((addi.dest, addi.src1, addi.src2, addi.immediate), ("R1", "R1", None, 8))
        store = self.program[5]  # S.D F2, 0(R1)
        self.assertEqual((store.dest, store.src1, store.src2, store.immediate), (None, "R1", "F2", 0))

    def test_raw_text_kept(self):
        self.assertEqual(self.program[0].raw, "ADDI R1, R0, #0")  # Shown in the GUI


class TestLabelsAndErrors(unittest.TestCase):  # Step 2
    def test_branch_target_resolved(self):
        program = parse_program(load("example_loop.txt"))
        bne = program[7]  # BNE R1, R2, LOOP
        self.assertEqual((bne.src1, bne.src2, bne.target_label, bne.target_index), ("R1", "R2", "LOOP", 2))

    def test_forward_label_same_line_and_bnez(self):
        program = parse_program("BNEZ r1, end\nadd.d f0,f2,f4\nEND: sub.d F6, F0, F2\n")  # Lowercase, label after branch
        self.assertEqual(program[0].target_index, 2)  # Forward label resolved in pass 2
        self.assertIsNone(program[0].src2)  # BNEZ compares with 0
        self.assertEqual(program[2].label, "END")
        self.assertEqual(program[2].opcode, "SUB.D")

    def test_comments_blank_lines_and_optional_hash(self):
        text = "; header comment\n\nADDI R1, R0, 8 // no hash\n  L.D F0, -8(R1) ; negative offset\nS.D F0,(R1)\n"
        program = parse_program(text)
        self.assertEqual(len(program), 3)
        self.assertEqual(program[0].immediate, 8)
        self.assertEqual(program[1].immediate, -8)
        self.assertEqual(program[2].immediate, 0)  # "(R1)" = offset 0

    def test_label_at_end_points_past_last_instruction(self):
        program = parse_program("BEQZ R1, DONE\nADDI R1, R1, #1\nDONE:\n")
        self.assertEqual(program[0].target_index, 2)  # Branching there ends the program

    def assertError(self, text, message):  # The parser must raise ValueError with this exact message
        with self.assertRaises(ValueError) as ctx:
            parse_program(text)
        self.assertEqual(str(ctx.exception), message)

    def test_error_messages(self):
        self.assertError("ADD.D F0, F2, F4\nFOO R1, R2\n", "Line 2: unknown opcode FOO")
        self.assertError("ADD.D F0, F2", "Line 1: ADD.D needs 3 operands (Fd, Fs, Ft), got 2")
        self.assertError("ADD.D F0, F2, F40", "Line 1: bad register 'F40' (use R0-R31 or F0-F31)")
        self.assertError("ADD.D F0, R2, F4", "Line 1: 'R2' must be a floating-point (F) register")
        self.assertError("ADDI F1, R0, #4", "Line 1: 'F1' must be an integer (R) register")
        self.assertError("ADDI R1, R0, #abc", "Line 1: bad number '#abc'")
        self.assertError("L.D F0, 0[R1]", "Line 1: bad memory operand '0[R1]' (use offset(Rbase), e.g. 0(R1))")
        self.assertError("\nBNE R1, R2, NOWHERE", "Line 2: undefined label NOWHERE")
        self.assertError("A: ADDI R1, R0, #1\nA: ADDI R1, R0, #1", "Line 2: label A is defined twice")
        self.assertError("; only a comment\n", "The program has no instructions")

    def test_ld_accepts_both_register_files(self):  # Lecture 13 writes "LD F0, 10(R1)"; MIPS also has LD R1
        program = parse_program("LD F0, 10(R1)\nLD R2, 0(R3)\nSD F1, 12(R2)")
        self.assertEqual([p.dest or p.src2 for p in program], ["F0", "R2", "F1"])


if __name__ == "__main__":
    unittest.main()
