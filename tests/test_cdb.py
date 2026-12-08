# Tests for core/cdb.py and the CDB side of core/stations.py (Member 2, step 4).
# Run: python -m unittest discover -s tests -t .
# Uses the REAL Engine, stations and CDB; only loads, branches and the issue unit are fakes.

import unittest  # Python's built-in test framework

from core.cdb import CDB  # The class under test
from core.config import Config  # Real config: default latencies ADD 2, MUL 10, DIV 40, integer 1
from core.engine import Component, Engine  # Real cycle loop
from core.instruction import Instruction, StationKind  # To build test instructions
from core.stations import ReservationStations  # Real stations


class FakeLoadStore(Component):  # Stands in for Member 3's buffers: loads finish at a cycle the test chooses
    def __init__(self, engine):
        super().__init__(engine)
        self.loads = []  # [record, tag, value, released]

    def accept(self, record, value, exec_end):  # Test-only signature: the load "ends" in exec_end
        tag = "L" + str(len(self.loads) + 1)  # L1, L2, ...
        record.exec_end = exec_end
        self.loads.append([record, tag, value, False])
        return tag

    def ready_results(self, cycle):  # Same rule as the stations: ended in an earlier cycle, not written yet
        ready = []
        for record, tag, value, released in self.loads:
            if not released and record.exec_end < cycle:
                ready.append((record, tag, value))
        return ready

    def release(self, tag, cycle):  # The CDB wrote this load's value
        for load in self.loads:
            if load[1] == tag:
                load[3] = True

    def is_idle(self):
        for load in self.loads:
            if not load[3]:
                return False
        return True


class FakeBranch(Component):  # Stands in for Member 5: allowed = False pretends an older branch is unresolved
    allowed = True  # Default: no branch, everything may write

    def can_execute(self, record):
        return self.allowed


class FakeIssue(Component):  # Issues a fixed plan: {cycle: ("rs", instruction, vj, vk, qj, qk)}
    def __init__(self, engine):                                   # or {cycle: ("load", instruction, value, exec_end)}
        super().__init__(engine)
        self.plan = {}  # Filled by the test after the engine is built
        self.records = []  # Every record issued, in order, so the test can check its cycles

    def issue(self, cycle):  # Phase 3: runs after write result and execute, like the real issue unit
        if cycle not in self.plan:
            return
        entry = self.plan.pop(cycle)
        record = self.engine.new_issue(entry[1])  # Real record with the next issue_no
        if entry[0] == "load":
            record.tag = self.engine.get("load_store").accept(record, entry[2], entry[3])
        else:
            record.tag = self.engine.get("stations").accept(record, entry[2], entry[3], entry[4], entry[5], cycle)
        self.records.append(record)

    def is_idle(self):
        return len(self.plan) == 0  # Done once every planned instruction is issued


def build(engine):  # Registers the components in the order of CLAUDE.md (missing parts left out)
    engine.add_component("stations", ReservationStations(engine))
    engine.add_component("load_store", FakeLoadStore(engine))
    engine.add_component("branch", FakeBranch(engine))
    engine.add_component("cdb", CDB(engine))
    engine.add_component("issue", FakeIssue(engine))


def make_engine(plan, config=None):  # Engine with a planned instruction sequence
    engine = Engine(config or Config(), [], build)
    engine.get("issue").plan = plan
    return engine


def ins(opcode, dest=None, src1=None, src2=None, immediate=None, index=0, raw=None):  # A program line
    if raw is None:  # Tests do not care about the text; the demo passes the real line
        raw = opcode + " " + str(dest)
    return Instruction(index=index, opcode=opcode, dest=dest, src1=src1, src2=src2, immediate=immediate,
                       raw=raw)  # index = line number: the engine counts iterations per line


class TestCDBStep4(unittest.TestCase):
    def test_result_held_while_branch_unresolved(self):
        # TA's rule: ADD.D behind an unresolved branch executes (2-3) but may not write until it resolves.
        engine = make_engine({1: ("rs", ins("ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None)})
        engine.get("branch").allowed = False  # An older branch is still unresolved
        for _ in range(5):  # Cycles 1 to 5
            engine.step()
        add = engine.get("issue").records[0]
        self.assertEqual((add.exec_start, add.exec_end), (2, 3))  # It executed anyway
        self.assertIsNone(add.write_cycle)  # But nothing was written
        self.assertEqual(engine.history[5]["cdb"], [])  # The bus stayed idle
        self.assertEqual(engine.history[5]["components"]["cdb"]["held"], ["A1"])  # Shown as held
        engine.get("branch").allowed = True  # The branch resolved (correct prediction)
        engine.step()  # Cycle 6
        self.assertEqual(add.write_cycle, 6)  # Writes in the first cycle it is allowed to

    def test_same_cycle_conflict_older_wins(self):
        # ADDI issued in 1 (issue_no 1, latency 3): executes 2-4, ready in 5.
        # ADD.D issued in 2 (issue_no 2, latency 2): executes 3-4, ready in 5 too.
        # A stations are scanned before I stations, so the younger ADD.D is found first:
        # the CDB must still pick the older ADDI.
        latencies = dict(Config().latencies)
        latencies["ADDI"] = 3
        engine = make_engine({1: ("rs", ins("ADDI", "R1", "R1", immediate=8), 16, None, None, None),
                              2: ("rs", ins("ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None)},
                             Config(latencies=latencies))
        engine.run()
        addi, add = engine.get("issue").records
        self.assertEqual((addi.exec_end, add.exec_end), (4, 4))  # Both finish in the same cycle
        self.assertEqual(addi.write_cycle, 5)  # Older wins the bus in 5
        self.assertEqual(add.write_cycle, 6)  # Younger waits one cycle and writes in 6
        self.assertEqual(engine.history[5]["cdb"], [("I1", 24)])  # Only ONE broadcast in cycle 5
        self.assertEqual(engine.history[5]["components"]["cdb"]["waiting"], ["A1"])  # A1 shown as waiting
        self.assertEqual(engine.history[6]["cdb"], [("A1", 3.0)])  # A1 kept its result and writes next

    def test_loser_stays_busy_with_its_result(self):
        latencies = dict(Config().latencies)
        latencies["ADDI"] = 3
        engine = make_engine({1: ("rs", ins("ADDI", "R1", "R1", immediate=8), 16, None, None, None),
                              2: ("rs", ins("ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None)},
                             Config(latencies=latencies))
        for _ in range(5):  # Run to the end of cycle 5 (the conflict cycle)
            engine.step()
        rows = engine.history[5]["components"]["stations"]
        self.assertFalse(rows["I"][0]["busy"])  # Winner I1 released
        self.assertTrue(rows["A"][0]["busy"])  # Loser A1 still busy
        self.assertEqual(rows["A"][0]["remaining"], 0)  # Finished, waiting for the bus

    def test_load_older_than_station_wins(self):
        # A load (issue_no 1) and an ADDI (issue_no 2) are ready in the same cycle: the load is older.
        engine = make_engine({1: ("load", ins("L.D", "F0", "R1", immediate=0), 4.0, 2),
                              2: ("rs", ins("ADDI", "R1", "R1", immediate=8), 0, None, None, None)})
        engine.run()
        load, addi = engine.get("issue").records
        self.assertEqual(addi.exec_end, 3)  # ADDI executes in 3, so it is ready in 4 at the earliest
        self.assertEqual(load.write_cycle, 3)  # Load ended in 2, nobody else ready in 3: writes in 3
        self.assertEqual(addi.write_cycle, 4)

    def test_no_broadcast_when_nothing_is_ready(self):
        engine = make_engine({1: ("rs", ins("MUL.D", "F0", "F2", "F4"), 1.0, 2.0, None, None)})
        engine.step()  # Cycle 1: issued
        engine.step()  # Cycle 2: executing, nothing finished
        self.assertEqual(engine.history[2]["cdb"], [])  # Bus idle: broadcast was never called
        self.assertIsNone(engine.history[2]["components"]["cdb"]["sent"])

    def test_station_free_only_from_next_cycle(self):
        engine = make_engine({1: ("rs", ins("ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None)},
                             Config(station_sizes={"A": 1, "M": 1, "I": 1, "L": 1, "S": 1, "B": 1}))
        engine.run()  # ADD.D: issue 1, execute 2-3, write 4
        stations = engine.get("stations")
        self.assertEqual(engine.get("issue").records[0].write_cycle, 4)
        self.assertFalse(stations.has_free(StationKind.FP_ADD, 4))  # Same cycle as the write: not yet
        self.assertTrue(stations.has_free(StationKind.FP_ADD, 5))  # Next cycle: free

    def test_engine_flush_reaches_stations(self):
        # issue_no 1 ADD.D, 2 stands for the branch (any instruction will do here), 3 MUL.D waiting for A1
        engine = make_engine({1: ("rs", ins("ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None),
                              2: ("rs", ins("ADDI", "R1", "R1", immediate=8), 0, None, None, None),
                              3: ("rs", ins("MUL.D", "F0", "F2", "F4"), None, 2.0, "A1", None)})
        for _ in range(3):  # End of cycle 3: everything issued
            engine.step()
        engine.flush(2)  # What Member 5 does on a misprediction of issue_no 2
        engine.run()
        add, branch, mul = engine.get("issue").records
        self.assertTrue(mul.flushed)  # Engine marks it in the status table
        self.assertIsNone(mul.exec_start)  # Never executed
        self.assertIsNone(mul.write_cycle)  # Never on the CDB
        self.assertEqual(add.write_cycle, 4)  # Older instructions finish normally
        self.assertTrue(engine.get("stations").is_idle())  # Run ended with every station empty

    def test_lecture_11_12_example_1_full(self):
        # L.D F6,34(R2) / L.D F2,45(R3) / MUL.D F0,F2,F4 / SUB.D F8,F6,F2 / DIV.D F10,F0,F6 / ADD.D F6,F8,F2
        # Loads are fake (L1 ends in 3, L2 in 4); register values are given by hand as the issue unit would.
        engine = make_engine({
            1: ("load", ins("L.D", "F6", "R2", immediate=34), 8.0, 3),
            2: ("load", ins("L.D", "F2", "R3", immediate=45), 2.0, 4),
            3: ("rs", ins("MUL.D", "F0", "F2", "F4"), None, 3.0, "L2", None),  # F2 from L2, F4 = 3.0
            4: ("rs", ins("SUB.D", "F8", "F6", "F2"), 8.0, None, None, "L2"),  # F6: L1 wrote in 4 (before issue)
            5: ("rs", ins("DIV.D", "F10", "F0", "F6"), None, 8.0, "M1", None),  # F0 from M1
            6: ("rs", ins("ADD.D", "F6", "F8", "F2"), None, 2.0, "A1", None),  # F8 from A1, F2 written in 5
        })
        engine.run()
        writes = []
        for record in engine.get("issue").records:
            writes.append((record.tag, record.write_cycle))
        self.assertEqual(writes, [("L1", 4), ("L2", 5), ("M1", 16), ("A1", 8), ("M2", 57), ("A2", 11)])
        self.assertEqual(engine.history[16]["cdb"], [("M1", 6.0)])  # F0 = 2.0 * 3.0
        self.assertEqual(engine.history[57]["cdb"], [("M2", 0.75)])  # F10 = 6.0 / 8.0
        self.assertEqual(engine.cycle, 57)  # Run ends when every station is empty


if __name__ == "__main__":
    unittest.main()
