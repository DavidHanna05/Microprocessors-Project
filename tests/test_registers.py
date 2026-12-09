# Tests for core/registers.py (Member 4). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Real config, so preload fields match the program
from core.registers import RegisterFiles  # The class under test


class FakeEngine:  # RegisterFiles only needs engine.config
    def __init__(self, config):
        self.config = config


def make_regs(**config_values):  # Builds a RegisterFiles from a Config with some values changed
    return RegisterFiles(FakeEngine(Config(**config_values)))


class TestRegisterFiles(unittest.TestCase):
    def test_1_all_registers_start_at_zero(self):
        regs = make_regs()
        for i in range(32):  # Every register of both files
            self.assertEqual(regs.read(f"R{i}"), (0, None))
            value, qi = regs.read(f"F{i}")
            self.assertEqual((value, qi), (0.0, None))
            self.assertIsInstance(value, float)  # FP registers hold floats

    def test_2_preload(self):
        regs = make_regs(int_registers={"R2": 32}, fp_registers={"F4": 2.5})
        self.assertEqual(regs.read("R2"), (32, None))
        self.assertEqual(regs.read("F4"), (2.5, None))

    def test_3_r0_is_always_zero(self):
        regs = make_regs()
        regs.write("R0", 5)  # Ignored
        regs.set_qi("R0", "I1")  # Ignored
        self.assertEqual(regs.read("R0"), (0, None))

    def test_4_wait_then_cdb(self):
        regs = make_regs()
        regs.set_qi("F0", "L1")  # L.D F0 issued to L1
        self.assertEqual(regs.read("F0"), (0.0, "L1"))  # Not ready yet
        regs.on_cdb("L1", 4.0)  # L1 writes its result
        self.assertEqual(regs.read("F0"), (4.0, None))

    def test_5_unrelated_tag_changes_nothing(self):
        regs = make_regs(fp_registers={"F2": 1.5})
        regs.set_qi("F0", "L1")
        before = regs.snapshot()  # State before the broadcast
        regs.on_cdb("M2", 9.0)  # Nobody waits for M2
        self.assertEqual(regs.snapshot(), before)

    def test_6_waw(self):
        regs = make_regs(fp_registers={"F6": 0.5})
        regs.set_qi("F6", "A1")  # First writer
        regs.set_qi("F6", "A2")  # Second writer renames F6
        regs.on_cdb("A1", 1.0)  # Older result must not overwrite F6
        self.assertEqual(regs.read("F6"), (0.5, "A2"))
        regs.on_cdb("A2", 2.0)  # The newest writer finishes
        self.assertEqual(regs.read("F6"), (2.0, None))

    def test_7_two_registers_same_tag(self):
        regs = make_regs()
        regs.set_qi("F2", "M1")
        regs.set_qi("F8", "M1")
        regs.on_cdb("M1", 3.0)
        self.assertEqual(regs.read("F2"), (3.0, None))
        self.assertEqual(regs.read("F8"), (3.0, None))

    def test_8_cdb_value_types(self):
        regs = make_regs()
        regs.set_qi("R1", "I1")
        regs.set_qi("F1", "A1")
        regs.on_cdb("I1", 7.0)  # An int register gets an int
        regs.on_cdb("A1", 7)  # An FP register gets a float
        self.assertIs(type(regs.read("R1")[0]), int)
        self.assertIs(type(regs.read("F1")[0]), float)
        self.assertEqual(regs.read("R1"), (7, None))

    def test_9_names(self):
        regs = make_regs()
        regs.write("f2", 1.25)  # Lowercase works
        self.assertEqual(regs.read("F2"), (1.25, None))
        self.assertEqual(regs.read("r0"), (0, None))
        for bad in ("F32", "X1", "R32", ""):  # Unknown names
            with self.assertRaises(ValueError):
                regs.read(bad)

    def test_10_snapshot(self):
        regs = make_regs(int_registers={"R3": -4}, fp_registers={"F31": 1.5})
        regs.set_qi("F0", "L1")
        snap = regs.snapshot()
        self.assertEqual([r["name"] for r in snap["int"]], [f"R{i}" for i in range(32)])  # In order
        self.assertEqual([r["name"] for r in snap["fp"]], [f"F{i}" for i in range(32)])
        self.assertEqual(snap["int"][3], {"name": "R3", "value": -4, "qi": None})
        self.assertEqual(snap["fp"][31]["value"], 1.5)
        self.assertEqual(snap["fp"][0]["qi"], "L1")
        for row in snap["int"] + snap["fp"]:  # Plain types only
            self.assertIsInstance(row, dict)
            self.assertIsInstance(row["name"], str)
            self.assertIsInstance(row["value"], (int, float))
            self.assertIsInstance(row["qi"], (str, type(None)))


class TestCheckpoints(unittest.TestCase):  # Step 3: saving and restoring the Qi table for branches
    def test_1_restore_qi(self):
        regs = make_regs()
        cid = regs.checkpoint()  # Branch issues
        regs.set_qi("F0", "L2")  # Wrong-path load renames F0
        regs.restore(cid)  # Misprediction
        self.assertEqual(regs.read("F0"), (0.0, None))

    def test_2_values_not_restored(self):
        regs = make_regs()
        regs.set_qi("F4", "M1")  # Right-path MUL before the branch
        cid = regs.checkpoint()
        regs.on_cdb("M1", 5.0)  # Real result arrives while the branch is unresolved
        regs.restore(cid)
        self.assertEqual(regs.read("F4"), (5.0, None))  # The new value stays

    def test_3_finished_tag_does_not_come_back(self):
        regs = make_regs()
        regs.set_qi("F2", "A1")  # Right path: A1 will write F2
        cid = regs.checkpoint()  # Branch issues (saves F2 -> A1)
        regs.set_qi("F2", "M2")  # Wrong path renames F2
        regs.on_cdb("A1", 9.0)  # A1 finishes; live F2 ignores it (waits for M2)
        regs.restore(cid)
        self.assertEqual(regs.read("F2"), (9.0, None))  # A1 does not come back, and its result is kept

    def test_4_drop_and_unknown(self):
        regs = make_regs()
        cid = regs.checkpoint()
        regs.drop_checkpoint(cid)  # Branch predicted correctly
        self.assertEqual(regs.snapshot()["checkpoints"], 0)
        regs.set_qi("F0", "L1")
        regs.restore(cid)  # Dropped id: nothing happens
        regs.restore(999)  # Unknown id: nothing happens
        regs.drop_checkpoint(999)
        self.assertEqual(regs.read("F0"), (0.0, "L1"))

    def test_5_restore_removes_newer(self):
        regs = make_regs()
        first = regs.checkpoint()  # Branch 1
        regs.checkpoint()  # Branch 2, on branch 1's wrong path
        self.assertEqual(regs.snapshot()["checkpoints"], 2)
        regs.restore(first)
        self.assertEqual(regs.snapshot()["checkpoints"], 0)  # Both gone

    def test_6_ids_unique_increasing(self):
        regs = make_regs()
        ids = [regs.checkpoint() for _ in range(3)]
        regs.drop_checkpoint(ids[2])
        ids.append(regs.checkpoint())  # A dropped id is never reused
        self.assertEqual(ids, sorted(set(ids)))


if __name__ == "__main__":
    unittest.main()
