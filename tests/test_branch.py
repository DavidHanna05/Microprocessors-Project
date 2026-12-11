# Tests for core/branch.py (Member 4). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.branch import BranchUnit, TwoBitPredictor  # The classes under test
from core.config import Config  # Real config: latencies and station sizes
from core.instruction import Instruction, IssuedInstruction  # Real records


class FakeRegisters:  # Records the checkpoint calls the branch unit makes
    def __init__(self):
        self.dropped = []  # drop_checkpoint ids
        self.restored = []  # restore ids

    def drop_checkpoint(self, cid):
        self.dropped.append(cid)

    def restore(self, cid):
        self.restored.append(cid)


class FakeIssue:  # Records redirect calls
    def __init__(self):
        self.redirects = []

    def redirect(self, index):
        self.redirects.append(index)


class FakeEngine:  # Only what the branch unit needs: config, cycle, get() and flush()
    def __init__(self, config):
        self.config = config
        self.cycle = 0  # Set by each test, like Engine.step would
        self.flushes = []  # Arguments of every flush call
        self.components = {"registers": FakeRegisters(), "issue": FakeIssue()}  # BranchUnit added by make_unit

    def get(self, name):
        return self.components[name]

    def flush(self, after_issue_no):  # Like Engine.flush: every component drops younger work
        self.flushes.append(after_issue_no)
        self.components["branch"].flush(after_issue_no)


def make_unit(branches=2):  # A BranchUnit with `branches` B stations
    engine = FakeEngine(Config(station_sizes={**Config().station_sizes, "B": branches}))
    unit = BranchUnit(engine)
    engine.components["branch"] = unit  # So the fake flush reaches it
    return unit, engine


def step(unit, engine, cycle):  # One cycle: write result, then execute (branches resolve at the end of execute)
    engine.cycle = cycle
    unit.write_result(cycle)
    unit.execute(cycle)


def record(issue_no, opcode="BNE", issue_cycle=1, src2="R2"):  # An issued branch (or other) instruction
    instr = Instruction(index=issue_no, opcode=opcode, src1="R1", src2=src2, target_index=0,
                        raw=f"{opcode} R1, {src2}, LOOP" if src2 else f"{opcode} R1, LOOP")
    return IssuedInstruction(issue_no=issue_no, instruction=instr, iteration=1, issue_cycle=issue_cycle)


def run_to_end(unit, engine, start, stop):  # Runs execute for cycles start..stop
    for cycle in range(start, stop + 1):
        engine.cycle = cycle
        unit.execute(cycle)


class TestPredictor(unittest.TestCase):
    def test_1_two_misses_to_flip(self):
        p = TwoBitPredictor()
        self.assertEqual(p.bits(), "11")  # Starts strongly taken
        predictions = []
        for taken in (True, True, False, False):  # T, T, N, N
            predictions.append(p.predict())  # Prediction before the outcome
            p.update(taken)
        self.assertEqual(predictions, [True, True, True, True])
        self.assertEqual(p.bits(), "00")  # 11 -> 11 -> 11 -> 10 -> 00 (slide 78: 10 goes straight to 00)
        self.assertEqual(p.name(), "strongly not taken")
        p.update(True)  # One taken outcome
        self.assertEqual(p.bits(), "01")  # 00 -> 01
        self.assertFalse(p.predict())  # Still predicts not taken: it must miss twice
        p.update(True)  # A second taken outcome
        self.assertEqual(p.bits(), "11")  # 01 -> 11 (slide 78)
        self.assertTrue(p.predict())  # Predicts taken again

    def test_2_brief_loop(self):
        p = TwoBitPredictor()
        misses = []
        for taken in (True, True, True, False):  # 4 iterations: taken 3 times, then exit
            misses.append(p.predict() != taken)
            p.update(taken)
        self.assertEqual(misses, [False, False, False, True])  # Only the exit mispredicts


class TestBranchUnit(unittest.TestCase):
    def test_3_has_free_and_tags(self):
        unit, _ = make_unit(branches=2)
        self.assertTrue(unit.has_free(1))
        tags = [unit.accept(record(n), 1, 2, None, None, True, n, 1) for n in (1, 2)]
        self.assertEqual(tags, ["B1", "B2"])
        self.assertFalse(unit.has_free(1))  # All B stations busy

    def test_4_operand_from_cdb_starts_next_cycle(self):
        unit, engine = make_unit()
        r = record(1, issue_cycle=1)
        unit.accept(r, None, 5, "I1", None, True, 1, 1)  # Waits for I1
        run_to_end(unit, engine, 2, 3)  # Nothing to do yet
        self.assertIsNone(r.exec_start)
        engine.cycle = 4
        unit.on_cdb("I1", 3)  # I1 writes in cycle 4
        unit.execute(4)  # Same cycle: too early
        self.assertIsNone(r.exec_start)
        run_to_end(unit, engine, 5, 5)
        self.assertEqual((r.exec_start, r.exec_end), (5, 5))  # BNE latency 1
        self.assertEqual(unit.log[0]["cycle"], 5)  # Resolved at the end of its execute cycle
        self.assertEqual(unit.log[0]["actual"], "taken")  # 3 != 5

    def test_5_outcomes(self):
        cases = [("BNE", 1, 2, "R2", True), ("BNE", 2, 2, "R2", False),
                 ("BEQ", 2, 2, "R2", True), ("BEQ", 1, 2, "R2", False),
                 ("BEQZ", 0, None, None, True), ("BEQZ", 4, None, None, False),
                 ("BNEZ", 4, None, None, True), ("BNEZ", 0, None, None, False)]
        for op, vj, vk, src2, expected in cases:
            with self.subTest(op=op, vj=vj, vk=vk):
                unit, engine = make_unit()
                unit.accept(record(1, op, src2=src2), vj, vk, None, None, True, 1, 1)
                run_to_end(unit, engine, 2, 2)  # Executes and resolves in 2
                self.assertEqual(unit.log[0]["actual"], "taken" if expected else "not taken")

    def test_6_can_execute(self):
        unit, engine = make_unit()
        older = record(1, "ADD.D")  # Issued before the branch
        unit.accept(record(2), 1, 2, None, None, True, 1, 1)  # Branch #2 in B1
        younger = record(3, "ADD.D")  # Issued after the branch
        self.assertFalse(unit.can_execute(younger))  # Branch not executed yet: the younger one must wait
        self.assertTrue(unit.can_execute(older))  # Older than the branch: may write
        run_to_end(unit, engine, 2, 2)  # The branch executes and resolves in 2
        self.assertTrue(unit.can_execute(younger))

    def test_7_flush_younger_only(self):
        unit, engine = make_unit(branches=3)
        for n in (2, 5, 7):  # Branches #2, #5, #7
            unit.accept(record(n), 1, 2, None, None, True, n, 1)
        engine.cycle = 4
        unit.flush(5)  # Branch #5 mispredicted
        busy = [s.record.issue_no for s in unit.stations if s.busy]
        self.assertEqual(busy, [2, 5])  # #7 removed
        self.assertFalse(unit.has_free(4))  # Freed in 4, usable from 5
        self.assertTrue(unit.has_free(5))

    def test_8_snapshot_plain(self):
        unit, engine = make_unit()
        unit.accept(record(1, "BNEZ", src2=None), None, None, "I2", None, True, 1, 1)
        snap = unit.snapshot()

        def check(value):  # Recursively checks for plain types only
            if isinstance(value, dict):
                for k, v in value.items():
                    self.assertIsInstance(k, str)
                    check(v)
            elif isinstance(value, list):
                for v in value:
                    check(v)
            else:
                self.assertIsInstance(value, (int, float, str, bool, type(None)))

        check(snap)
        self.assertEqual((snap["bits"], snap["state_name"], snap["next_prediction"]),
                         ("11", "strongly taken", "taken"))
        b1 = snap["stations"][0]
        self.assertEqual((b1["tag"], b1["busy"], b1["qj"], b1["vk"], b1["predicted"], b1["outcome"]),
                         ("B1", True, "I2", 0, "taken", None))  # BNEZ compares with 0


class TestResolve(unittest.TestCase):  # End of execute: resolve, update the counter, flush on a miss
    def branch(self, unit, issue_no, vj, predicted, checkpoint, cycle=1, index=7, target=2):  # Issues a BNEZ
        instr = Instruction(index=index, opcode="BNEZ", src1="R1", target_index=target, raw="BNEZ R1, LOOP")
        r = IssuedInstruction(issue_no=issue_no, instruction=instr, iteration=1, issue_cycle=cycle)
        unit.accept(r, vj, None, None, None, predicted, checkpoint, cycle)
        return r

    def test_1_correct_prediction(self):
        unit, engine = make_unit()
        r = self.branch(unit, 3, vj=8, predicted=True, checkpoint=5)  # R1 = 8: taken, predicted taken
        unit.predictor.counter = 2  # Weakly taken, so the update is visible
        step(unit, engine, 2)  # Executes in 2 and resolves at the end of 2
        self.assertEqual(unit.log[0]["cycle"], 2)
        self.assertEqual(engine.get("registers").dropped, [5])
        self.assertEqual(engine.flushes, [])
        self.assertEqual(engine.get("issue").redirects, [])
        self.assertEqual(unit.predictor.bits(), "11")  # 10 -> 11
        self.assertTrue(unit.log[0]["correct"])
        self.assertFalse(unit.log[0]["flushed"])

    def test_2_loop_exit_mispredicts(self):
        unit, engine = make_unit()
        r = self.branch(unit, 9, vj=0, predicted=True, checkpoint=4, index=7)  # R1 = 0: not taken
        younger = self.branch(unit, 10, vj=8, predicted=True, checkpoint=6, cycle=2)  # Wrong-path branch
        step(unit, engine, 2)  # Executes and resolves in 2 (flush and redirect happen now)
        self.assertEqual(engine.flushes, [9])  # Everything after issue 9 is dropped
        self.assertEqual(engine.get("registers").restored, [4])
        self.assertEqual(engine.get("issue").redirects, [8])  # index + 1
        self.assertEqual(unit.predictor.bits(), "10")  # 11 -> 10
        self.assertEqual(unit.log[-1], {"cycle": 2, "issue_no": 9, "instruction": "BNEZ R1, LOOP",
                                        "predicted": "taken", "actual": "not taken",
                                        "correct": False, "flushed": True})
        self.assertIsNone(younger.write_cycle)  # Flushed, never resolved
        step(unit, engine, 3)  # The resolved branch leaves its station in its write cycle
        self.assertEqual(r.write_cycle, 3)
        self.assertTrue(unit.is_idle())  # Both stations empty (the younger one was flushed)

    def test_3_mispredicted_not_taken(self):
        unit, engine = make_unit()
        unit.predictor.counter = 1  # Weakly not taken
        self.branch(unit, 1, vj=8, predicted=False, checkpoint=1, target=2)  # Actually taken
        for cycle in (2, 3):
            step(unit, engine, cycle)
        self.assertEqual(engine.get("issue").redirects, [2])  # target_index
        self.assertEqual(unit.predictor.bits(), "11")  # 01 -> 11 (slide 78)

    def test_4_resolve_timing_and_reuse(self):
        unit, engine = make_unit(branches=1)
        r = self.branch(unit, 1, vj=8, predicted=True, checkpoint=1)  # Issued in 1
        step(unit, engine, 2)  # Executes in 2 (latency 1)
        self.assertEqual(r.exec_end, 2)
        self.assertEqual(unit.log[0]["cycle"], 2)  # Resolved at the end of its (last) execute cycle
        self.assertTrue(unit.can_execute(record(2, "ADD.D")))  # Younger results may write from now on
        self.assertIsNone(r.write_cycle)
        step(unit, engine, 3)  # Write-result cycle: the station is freed, like any other station
        self.assertEqual(r.write_cycle, 3)
        self.assertFalse(unit.has_free(3))  # Freed in 3...
        self.assertTrue(unit.has_free(4))  # ...usable from 4

    def test_5_older_resolves_first(self):
        unit, engine = make_unit()
        young = self.branch(unit, 6, vj=8, predicted=True, checkpoint=2, cycle=2)  # B1 holds the YOUNGER one
        old = self.branch(unit, 4, vj=8, predicted=True, checkpoint=1, cycle=1)  # B2 holds the older one
        step(unit, engine, 3)  # Both execute and resolve in 3
        self.assertEqual([e["issue_no"] for e in unit.log], [4, 6])  # Older first
        self.assertEqual(engine.get("registers").dropped, [1, 2])
        step(unit, engine, 4)  # Both stations freed in 4
        self.assertEqual((old.write_cycle, young.write_cycle), (4, 4))

    def test_5b_younger_waits_for_older(self):
        unit, engine = make_unit()
        old = self.branch(unit, 4, vj=None, predicted=True, checkpoint=1)  # Waits for I1
        unit.stations[0].qj = "I1"
        young = self.branch(unit, 6, vj=8, predicted=True, checkpoint=2, cycle=2)
        for cycle in (3, 4, 5):
            step(unit, engine, cycle)  # Younger executes in 3 but the older is unresolved
        self.assertIsNone(young.write_cycle)
        engine.cycle = 5
        unit.on_cdb("I1", 8)  # Older gets its operand in 5
        step(unit, engine, 6)  # Older executes in 6: both resolve at the end of 6
        self.assertEqual([e["cycle"] for e in unit.log], [6, 6])
        step(unit, engine, 7)  # Both stations freed in 7
        self.assertEqual((old.write_cycle, young.write_cycle), (7, 7))
        self.assertEqual([e["issue_no"] for e in unit.log], [4, 6])


if __name__ == "__main__":
    unittest.main()
