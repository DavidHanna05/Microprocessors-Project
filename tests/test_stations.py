# Tests for core/stations.py (Member 2). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Real config, so default sizes match the program
from core.instruction import Instruction, IssuedInstruction, StationKind  # To build test instructions
from core.stations import ReservationStations  # The class under test


class FakeEngine:  # The stations only need engine.config and engine.cycle, so the real Engine is not needed
    def __init__(self, config):
        self.config = config
        self.cycle = 0  # Tests set this to the cycle they want, like the real engine's clock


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


if __name__ == "__main__":
    unittest.main()
