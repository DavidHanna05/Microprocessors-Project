# Tests for core/stations.py (Member 2). Run: python -m unittest discover -s tests -t .

import math  # math.inf / math.isnan for the divide-by-zero test
import unittest  # Python's built-in test framework

from core.config import Config  # Real config, so default sizes match the program
from core.instruction import Instruction, IssuedInstruction, StationKind  # To build test instructions
from core.stations import ReservationStations  # The class under test


class FakeBranch:  # Stands in for Member 5's BranchUnit: only can_execute is needed
    def __init__(self):
        self.allowed = True  # Tests set False to pretend an older branch is unresolved

    def can_execute(self, record):
        return self.allowed


class FakeEngine:  # The stations only need config, cycle and get("branch"), so the real Engine is not needed
    def __init__(self, config):
        self.config = config
        self.cycle = 0  # Tests set this to the cycle they want, like the real engine's clock
        self.branch = FakeBranch()

    def get(self, name):  # Like Engine.get: the stations only ever ask for "branch"
        if name == "branch":
            return self.branch
        raise KeyError(name)


def make_stations(**config_values):  # ReservationStations built from a Config with some values changed
    return ReservationStations(FakeEngine(Config(**config_values)))


def make_record(issue_no, opcode, dest=None, src1=None, src2=None, immediate=None, cycle=1):
    instruction = Instruction(index=issue_no - 1, opcode=opcode, dest=dest, src1=src1,
                              src2=src2, immediate=immediate, raw=opcode)  # One fake program line
    return IssuedInstruction(issue_no=issue_no, instruction=instruction, iteration=1,
                             issue_cycle=cycle)  # What engine.new_issue would return


class TestStationsStep1(unittest.TestCase):  # Step 1: station table, has_free, accept, snapshot
    def test_default_tags(self):
        rs = make_stations()  # Defaults: 3 A, 2 M, 3 I
        snap = rs.snapshot()
        self.assertEqual([row["tag"] for row in snap["A"]], ["A1", "A2", "A3"])
        self.assertEqual([row["tag"] for row in snap["M"]], ["M1", "M2"])
        self.assertEqual([row["tag"] for row in snap["I"]], ["I1", "I2", "I3"])

    def test_sizes_come_from_config(self):
        rs = make_stations(station_sizes={"A": 1, "M": 4, "I": 2, "L": 1, "S": 1, "B": 1})
        snap = rs.snapshot()
        self.assertEqual(len(snap["A"]), 1)  # User asked for 1 adder
        self.assertEqual(len(snap["M"]), 4)  # and 4 multipliers
        self.assertEqual(len(snap["I"]), 2)

    def test_fill_all_add_stations(self):
        rs = make_stations()
        tags = []
        for n in range(1, 4):  # Three ADD.D fill A1..A3
            self.assertTrue(rs.has_free(StationKind.FP_ADD, 1))  # Still room before each one
            tags.append(rs.accept(make_record(n, "ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None, 1))
        self.assertEqual(tags, ["A1", "A2", "A3"])  # Lowest free station first
        self.assertFalse(rs.has_free(StationKind.FP_ADD, 1))  # Full: structural hazard
        self.assertTrue(rs.has_free(StationKind.FP_MUL, 1))  # Other kinds are not affected
        self.assertTrue(rs.has_free(StationKind.INT, 1))

    def test_accept_when_full_raises(self):
        rs = make_stations(station_sizes={"A": 1, "M": 1, "I": 1, "L": 1, "S": 1, "B": 1})
        rs.accept(make_record(1, "ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None, 1)
        with self.assertRaises(ValueError):  # Issue unit forgot has_free: a clear error, not silent overwrite
            rs.accept(make_record(2, "SUB.D", "F8", "F4", "F6"), 1.0, 2.0, None, None, 1)

    def test_accept_fills_fields(self):
        rs = make_stations()
        record = make_record(3, "MUL.D", "F0", "F2", "F4", cycle=3)
        tag = rs.accept(record, None, 2.5, "L2", None, 3)  # F2 still waiting for load L2
        self.assertEqual(tag, "M1")
        row = rs.snapshot()["M"][0]
        self.assertTrue(row["busy"])
        self.assertEqual(row["op"], "MUL.D")
        self.assertEqual((row["vj"], row["vk"]), (None, 2.5))
        self.assertEqual((row["qj"], row["qk"]), ("L2", None))
        self.assertIsNone(row["remaining"])  # Not started yet
        self.assertIn("MUL.D", row["instruction"])
        self.assertIs(rs.stations[StationKind.FP_MUL][0].record, record)  # Station keeps the record

    def test_arrival_set_only_for_known_operands(self):
        rs = make_stations()
        rs.accept(make_record(3, "MUL.D", "F0", "F2", "F4", cycle=3), None, 2.5, "L2", None, 3)
        station = rs.stations[StationKind.FP_MUL][0]
        self.assertIsNone(station.vj_arrival)  # vj waits for L2: not arrived yet
        self.assertEqual(station.vk_arrival, 3)  # vk read from the register file at issue (cycle 3)

    def test_div_shares_mul_stations(self):
        rs = make_stations()
        tag = rs.accept(make_record(1, "DIV.D", "F0", "F2", "F4"), 1.0, 2.0, None, None, 1)
        self.assertEqual(tag, "M1")  # DIV.D goes to the M stations (lectures)

    def test_addi_uses_int_station_and_immediate(self):
        rs = make_stations()
        tag = rs.accept(make_record(1, "ADDI", "R1", "R0", immediate=8), 0, None, None, None, 1)
        self.assertEqual(tag, "I1")
        row = rs.snapshot()["I"][0]
        self.assertEqual(row["a"], 8)  # Immediate kept in the A field
        self.assertEqual(row["vj"], 0)  # R0 value

    def test_station_not_free_before_free_from(self):
        rs = make_stations(station_sizes={"A": 1, "M": 1, "I": 1, "L": 1, "S": 1, "B": 1})
        rs.stations[StationKind.FP_ADD][0].free_from = 5  # As if it wrote its result in cycle 4
        self.assertFalse(rs.has_free(StationKind.FP_ADD, 4))  # Same cycle as the write: not yet
        self.assertTrue(rs.has_free(StationKind.FP_ADD, 5))  # Next cycle: free

    def test_snapshot_has_only_plain_values(self):
        rs = make_stations()
        rs.accept(make_record(1, "ADD.D", "F2", "F4", "F6"), 1.0, 2.0, None, None, 1)
        for row in rs.snapshot()["A"]:
            for value in row.values():  # The GUI must never receive simulator objects
                self.assertIsInstance(value, (str, int, float, bool, type(None)))


class TestStationsStep2(unittest.TestCase):  # Step 2: operands arrive from the CDB
    def setUp(self):  # Runs before each test: a fresh set of stations at cycle 3
        self.rs = make_stations()
        self.rs.engine.cycle = 3

    def station(self, kind, number):  # Shortcut: station A1 is station(FP_ADD, 0)
        return self.rs.stations[kind][number]

    def test_waiting_station_gets_value(self):
        self.rs.accept(make_record(1, "MUL.D", "F0", "F2", "F4", cycle=3), None, 2.5, "L1", None, 3)
        self.rs.engine.cycle = 5  # L1 broadcasts in cycle 5
        self.rs.on_cdb("L1", 4.0)
        m1 = self.station(StationKind.FP_MUL, 0)
        self.assertEqual(m1.vj, 4.0)  # Value taken from the CDB
        self.assertIsNone(m1.qj)  # No longer waiting
        self.assertEqual(m1.vj_arrival, 5)  # Arrived in cycle 5: may execute from cycle 6
        self.assertEqual(m1.vk, 2.5)  # The other operand is untouched
        self.assertEqual(m1.vk_arrival, 3)

    def test_other_tags_are_ignored(self):
        self.rs.accept(make_record(1, "ADD.D", "F0", "F2", "F4"), None, None, "L1", "L2", 3)
        self.rs.on_cdb("M1", 9.0)  # Nobody waits for M1
        a1 = self.station(StationKind.FP_ADD, 0)
        self.assertEqual((a1.qj, a1.qk), ("L1", "L2"))  # Still waiting for both
        self.assertEqual((a1.vj, a1.vk), (None, None))  # No value taken
        self.rs.on_cdb("L2", 7.0)  # Now only the second operand arrives
        self.assertEqual((a1.qj, a1.vk, a1.qk), ("L1", 7.0, None))

    def test_both_operands_wait_for_same_tag(self):
        self.rs.accept(make_record(1, "MUL.D", "F0", "F2", "F2"), None, None, "L1", "L1", 3)  # F2 * F2
        self.rs.on_cdb("L1", 3.0)
        m1 = self.station(StationKind.FP_MUL, 0)
        self.assertEqual((m1.vj, m1.vk, m1.qj, m1.qk), (3.0, 3.0, None, None))  # Both filled at once

    def test_many_stations_get_the_same_broadcast(self):
        self.rs.accept(make_record(1, "ADD.D", "F6", "F2", "F8"), None, 1.0, "L1", None, 3)
        self.rs.accept(make_record(2, "SUB.D", "F8", "F4", "F2"), 5.0, None, None, "L1", 3)
        self.rs.on_cdb("L1", 2.0)  # One broadcast reaches every waiting station
        self.assertEqual(self.station(StationKind.FP_ADD, 0).vj, 2.0)  # A1 took it as vj
        self.assertEqual(self.station(StationKind.FP_ADD, 1).vk, 2.0)  # A2 took it as vk

    def test_ready_operand_is_not_overwritten(self):
        self.rs.accept(make_record(1, "ADD.D", "F6", "F2", "F8"), 1.0, None, None, "M1", 3)
        self.rs.on_cdb("M2", 99.0)  # Some other result
        a1 = self.station(StationKind.FP_ADD, 0)
        self.assertEqual(a1.vj, 1.0)  # vj was already known and must not change
        self.assertEqual(a1.vj_arrival, 3)


class TestStationsStep3(unittest.TestCase):  # Step 3: execution timing and results
    def setUp(self):
        self.rs = make_stations()

    def run_cycle(self, cycle):  # Only the execute phase: nothing else runs in these small tests
        self.rs.engine.cycle = cycle
        self.rs.execute(cycle)

    def test_lecture_11_12_example_1(self):
        # L.D F6,34(R2) / L.D F2,45(R3) / MUL.D F0,F2,F4 / SUB.D F8,F6,F2 / DIV.D F10,F0,F6 / ADD.D F6,F8,F2
        # Latencies: ADD/SUB 2, MUL 10, DIV 40. The two loads are fake: L1 writes in 4, L2 in 5.
        # The station results (A1 in 8, M1 in 16) are broadcast by hand here; the real CDB is step 4.
        mul = make_record(3, "MUL.D", "F0", "F2", "F4", cycle=3)
        sub = make_record(4, "SUB.D", "F8", "F6", "F2", cycle=4)
        div = make_record(5, "DIV.D", "F10", "F0", "F6", cycle=5)
        add = make_record(6, "ADD.D", "F6", "F8", "F2", cycle=6)
        for cycle in range(1, 58):
            self.rs.engine.cycle = cycle
            # Phase 1: write result (fake broadcasts at the cycles the lecture shows)
            if cycle == 4:
                self.rs.on_cdb("L1", 8.0)  # F6 = 8.0
            if cycle == 5:
                self.rs.on_cdb("L2", 2.0)  # F2 = 2.0
            if cycle == 8:
                self.rs.on_cdb("A1", self.rs.stations[StationKind.FP_ADD][0].result)  # SUB.D result
            if cycle == 16:
                self.rs.on_cdb("M1", self.rs.stations[StationKind.FP_MUL][0].result)  # MUL.D result
            # Phase 2: execute
            self.rs.execute(cycle)
            # Phase 3: issue (operand values as the register file would give them)
            if cycle == 3:
                self.assertEqual(self.rs.accept(mul, None, 3.0, "L2", None, 3), "M1")  # F2 from L2, F4 = 3.0
            if cycle == 4:
                self.assertEqual(self.rs.accept(sub, 8.0, None, None, "L2", 4), "A1")  # F6 got L1's value this cycle
            if cycle == 5:
                self.assertEqual(self.rs.accept(div, None, 8.0, "M1", None, 5), "M2")  # F0 from M1, F6 = 8.0
            if cycle == 6:
                self.assertEqual(self.rs.accept(add, None, 2.0, "A1", None, 6), "A2")  # F8 from A1, F2 = 2.0
        self.assertEqual((mul.exec_start, mul.exec_end), (6, 15))  # Lecture: MUL.D 6..15, writes 16
        self.assertEqual((sub.exec_start, sub.exec_end), (6, 7))  # SUB.D 6..7, writes 8
        self.assertEqual((div.exec_start, div.exec_end), (17, 56))  # DIV.D 17..56, writes 57
        self.assertEqual((add.exec_start, add.exec_end), (9, 10))  # ADD.D 9..10, writes 11
        self.assertEqual(self.rs.stations[StationKind.FP_MUL][0].result, 6.0)  # F0 = 2.0 * 3.0
        self.assertEqual(self.rs.stations[StationKind.FP_ADD][0].result, 6.0)  # F8 = 8.0 - 2.0
        self.assertEqual(self.rs.stations[StationKind.FP_MUL][1].result, 0.75)  # F10 = 6.0 / 8.0
        self.assertEqual(self.rs.stations[StationKind.FP_ADD][1].result, 8.0)  # F6 = 6.0 + 2.0

    def test_not_in_issue_cycle(self):
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        self.rs.accept(record, 1.0, 2.0, None, None, 1)  # Both values ready at issue
        self.run_cycle(1)  # (In the engine, execute runs before issue; here we check the rule itself)
        self.assertIsNone(record.exec_start)  # Issued in 1: cannot start in 1
        self.run_cycle(2)
        self.assertEqual(record.exec_start, 2)  # Starts in 2

    def test_not_in_arrival_cycle(self):
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        self.rs.accept(record, None, 2.0, "L1", None, 1)
        self.rs.engine.cycle = 4
        self.rs.on_cdb("L1", 1.0)  # Arrives in cycle 4
        self.run_cycle(4)
        self.assertIsNone(record.exec_start)  # Same cycle as the broadcast: too early
        self.run_cycle(5)
        self.assertEqual(record.exec_start, 5)  # Next cycle: starts

    def test_waits_for_missing_operand(self):
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        self.rs.accept(record, None, 2.0, "L1", None, 1)
        for cycle in range(2, 10):
            self.run_cycle(cycle)
        self.assertIsNone(record.exec_start)  # L1 never broadcast: never starts

    def test_executes_behind_unresolved_branch(self):
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        self.rs.accept(record, 1.0, 2.0, None, None, 1)
        self.rs.engine.branch.allowed = False  # An older branch is not resolved yet
        self.run_cycle(2)
        self.run_cycle(3)
        self.assertEqual((record.exec_start, record.exec_end), (2, 3))  # TA: it executes anyway
        self.assertEqual(len(self.rs.ready_results(4)), 1)  # Result kept; the CDB decides when it may write

    def test_latency_one_starts_and_ends_same_cycle(self):
        record = make_record(1, "ADDI", "R1", "R1", immediate=8, cycle=1)
        self.rs.accept(record, 16, None, None, None, 1)
        self.run_cycle(2)
        self.assertEqual((record.exec_start, record.exec_end), (2, 2))  # Latency 1: S+1-1 = S
        self.assertEqual(self.rs.stations[StationKind.INT][0].result, 24)  # 16 + 8

    def test_latency_comes_from_config(self):
        latencies = dict(Config().latencies)
        latencies["ADD.D"] = 5
        rs = make_stations(latencies=latencies)
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        rs.accept(record, 1.0, 2.0, None, None, 1)
        for cycle in range(2, 10):
            rs.engine.cycle = cycle
            rs.execute(cycle)
        self.assertEqual((record.exec_start, record.exec_end), (2, 6))  # 2 + 5 - 1 = 6

    def test_finished_station_stays_busy_and_stops(self):
        record = make_record(1, "ADD.D", "F2", "F4", "F6", cycle=1)
        self.rs.accept(record, 1.0, 2.0, None, None, 1)
        for cycle in range(2, 8):  # Ends in 3; nobody broadcasts it in this test
            self.run_cycle(cycle)
        a1 = self.rs.stations[StationKind.FP_ADD][0]
        self.assertTrue(a1.busy)  # Waiting for the CDB: result must not be lost
        self.assertEqual(a1.remaining, 0)
        self.assertEqual(record.exec_end, 3)  # Not changed by the later cycles
        self.assertEqual(a1.result, 3.0)

    def test_integer_results_wrap(self):
        self.assertEqual(self.rs._compute_int("ADDI", 2**31 - 1, 1), -2**31)  # 32-bit overflow wraps
        self.assertEqual(self.rs._compute_int("DADDI", 2**31 - 1, 1), 2**31)  # 64-bit: no wrap here
        self.assertEqual(self.rs._compute_int("SUBI", 8, 8), 0)
        self.assertEqual(self.rs._compute_int("DSUBI", 0, 1), -1)

    def test_fp_results(self):
        self.assertEqual(self.rs._compute_fp("ADD.D", 1.5, 2.0), 3.5)
        self.assertEqual(self.rs._compute_fp("SUB.D", 1.5, 2.0), -0.5)
        self.assertEqual(self.rs._compute_fp("MUL.D", 1.5, 2.0), 3.0)
        self.assertEqual(self.rs._compute_fp("DIV.D", 3.0, 2.0), 1.5)

    def test_divide_by_zero_never_crashes(self):
        self.assertEqual(self.rs._compute_fp("DIV.D", 1.0, 0.0), math.inf)
        self.assertEqual(self.rs._compute_fp("DIV.D", -1.0, 0.0), -math.inf)
        self.assertTrue(math.isnan(self.rs._compute_fp("DIV.D", 0.0, 0.0)))  # NaN is never == NaN


class TestStationsStep5(unittest.TestCase):  # Step 5: flush after a mispredicted branch
    def setUp(self):
        # issue_no 1 ADD.D (A1), 2 the branch (not in my stations), 3 MUL.D (M1), 4 SUB.D (A2), 5 ADDI (I1)
        self.rs = make_stations(station_sizes={"A": 2, "M": 1, "I": 1, "L": 1, "S": 1, "B": 1})  # Exactly enough
        self.rs.engine.cycle = 6
        self.add = make_record(1, "ADD.D", "F2", "F4", "F6")
        self.mul = make_record(3, "MUL.D", "F0", "F2", "F4")
        self.sub = make_record(4, "SUB.D", "F8", "F6", "F2")
        self.addi = make_record(5, "ADDI", "R1", "R1", immediate=8)
        self.rs.accept(self.add, 1.0, 2.0, None, None, 1)
        self.rs.accept(self.mul, None, 2.0, "A1", None, 3)
        self.rs.accept(self.sub, 1.0, None, None, "A1", 4)
        self.rs.accept(self.addi, 0, None, None, None, 5)

    def busy_tags(self):  # Tags of all busy stations, e.g. ["A1", "M1"]
        tags = []
        for kind in [StationKind.FP_ADD, StationKind.FP_MUL, StationKind.INT]:
            for station in self.rs.stations[kind]:
                if station.busy:
                    tags.append(station.tag)
        return tags

    def test_younger_than_branch_disappear(self):
        self.rs.flush(2)  # The branch was issue_no 2
        self.assertEqual(self.busy_tags(), ["A1"])  # Only ADD.D (issue_no 1, older) stays

    def test_older_entries_untouched(self):
        self.rs.flush(2)
        a1 = self.rs.stations[StationKind.FP_ADD][0]
        self.assertIs(a1.record, self.add)  # Same instruction, same values
        self.assertEqual((a1.vj, a1.vk), (1.0, 2.0))

    def test_flush_boundary(self):
        self.rs.flush(4)  # Branch at 4: issue_no 4 itself is NOT younger, only 5 goes
        self.assertEqual(self.busy_tags(), ["A1", "A2", "M1"])

    def test_flushed_station_free_next_cycle(self):
        self.rs.flush(2)  # In cycle 6
        self.assertFalse(self.rs.has_free(StationKind.FP_MUL, 6))  # M1 emptied, but not in the same cycle
        self.assertTrue(self.rs.has_free(StationKind.FP_MUL, 7))

    def test_flushed_entries_are_not_ready_or_running(self):
        self.rs.flush(2)
        self.rs.engine.cycle = 7
        self.rs.on_cdb("A1", 3.0)  # The broadcast the flushed MUL.D and SUB.D were waiting for
        self.rs.execute(8)
        self.assertIsNone(self.mul.exec_start)  # Flushed instructions never start
        self.assertIsNone(self.sub.exec_start)
        self.assertEqual(self.rs.ready_results(20), [])  # Nothing from them reaches the CDB

    def test_flush_everything_makes_idle(self):
        self.rs.flush(0)  # Every issue_no is > 0
        self.assertTrue(self.rs.is_idle())


class TestStationsPanel(unittest.TestCase):  # Step 6: the panel only copies the snapshot into tables
    def setUp(self):
        import tkinter as tk  # Imported here: core/ must never import Tkinter, only this GUI test does
        from gui.panels.stations_panel import StationsPanel, preview_snapshot
        try:
            self.root = tk.Tk()
        except tk.TclError:  # No screen (e.g. a server): skip instead of failing
            self.skipTest("no display available")
        self.root.withdraw()  # Do not show a window during the tests
        self.panel = StationsPanel(self.root)
        self.snapshot = preview_snapshot()

    def tearDown(self):
        self.root.destroy()

    def lines(self, letter):  # The rows of one table, each as {column key: cell text}
        table = self.panel.tables[letter]
        rows = []
        for item in table.get_children():
            rows.append({"tag": table.set(item, "tag"), "busy": table.set(item, "busy"),
                         "qj": table.set(item, "qj"), "vk": table.set(item, "vk")})
        return rows

    def test_one_line_per_station(self):
        self.panel.render(self.snapshot)
        self.assertEqual(len(self.lines("A")), 3)
        self.assertEqual(len(self.lines("M")), 2)
        self.assertEqual(len(self.lines("I")), 3)

    def test_cells_copied_from_snapshot(self):
        self.panel.render(self.snapshot)
        m2 = self.lines("M")[1]
        self.assertEqual(m2, {"tag": "M2", "busy": "Yes", "qj": "M1", "vk": "8.00"})
        a2 = self.lines("A")[1]
        self.assertEqual((a2["busy"], a2["qj"]), ("No", ""))  # Free station: None shown as empty

    def test_render_again_replaces_rows(self):
        self.panel.render(self.snapshot)
        self.panel.render(self.snapshot)  # Next cycle: rows must not pile up
        self.assertEqual(len(self.lines("A")), 3)

    def test_table_titles(self):
        titles = []
        for letter in ["A", "M", "I"]:
            titles.append(self.root.nametowidget(self.panel.tables[letter].winfo_parent()).cget("text"))
        self.assertEqual(titles, ["FP Add/Sub (A)", "FP Mul/Div (M)", "Integer (I)"])

    def test_cdb_line(self):
        self.panel.render(self.snapshot)
        self.assertEqual(self.panel.cdb_label.cget("text"),
                         "CDB: L2 = 2.00   (#2 L.D F2, 45(R3) (iteration 1))   waiting: I1")
        self.snapshot["components"]["cdb"] = {"sent": None, "waiting": []}
        self.panel.render(self.snapshot)
        self.assertEqual(self.panel.cdb_label.cget("text"), "CDB: idle")


if __name__ == "__main__":
    unittest.main()
