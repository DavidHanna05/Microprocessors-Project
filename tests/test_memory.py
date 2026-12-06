# Tests for core/memory.py (Member 3). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Real config, so defaults match the program
from core.memory import Memory  # The class under test


class FakeEngine:  # Memory only needs engine.config, so the real Engine is not needed
    def __init__(self, config):
        self.config = config


def make_memory(**config_values):  # Builds a Memory from a Config with some values changed
    return Memory(FakeEngine(Config(**config_values)))


class TestMemoryStep1(unittest.TestCase):  # Step 1: storing and reading raw bytes
    def test_starts_empty_with_configured_size(self):
        memory = make_memory(memory_size=64)  # A small 64-byte memory
        self.assertEqual(memory.size, 64)  # 64 boxes
        self.assertEqual(memory.read_bytes(0, 64), bytes(64))  # All of them 0

    def test_write_then_read_4_bytes(self):
        memory = make_memory()
        memory.write_bytes(8, bytes([0x00, 0x00, 0x27, 0x10]))  # 4 bytes at addresses 8..11
        self.assertEqual(memory.read_bytes(8, 4), bytes([0x00, 0x00, 0x27, 0x10]))  # Same bytes come back
        self.assertEqual(memory.read_bytes(7, 1), bytes([0]))  # The box before is untouched
        self.assertEqual(memory.read_bytes(12, 1), bytes([0]))  # The box after is untouched

    def test_preload_from_config(self):
        memory = make_memory(memory_preload={3: 7, "5": 200})  # Address may be a number or text
        self.assertEqual(memory.read_bytes(3, 1), bytes([7]))  # Preloaded byte is there
        self.assertEqual(memory.read_bytes(5, 1), bytes([200]))

    def test_last_bytes_are_reachable(self):
        memory = make_memory(memory_size=1024)
        memory.write_bytes(1020, bytes([1, 2, 3, 4]))  # Exactly the last 4 boxes (1020..1023)
        self.assertEqual(memory.read_bytes(1020, 4), bytes([1, 2, 3, 4]))

    def test_out_of_range_raises_value_error(self):
        memory = make_memory(memory_size=1024)
        with self.assertRaises(ValueError):
            memory.read_bytes(1022, 4)  # Would need boxes 1022..1025
        with self.assertRaises(ValueError):
            memory.write_bytes(-1, bytes([1]))  # Negative address
        with self.assertRaises(ValueError):
            memory.read_bytes(1024, 1)  # One past the end

    def test_snapshot_lists_every_byte(self):
        memory = make_memory(memory_size=16, memory_preload={0: 9})
        snap = memory.snapshot()
        self.assertEqual(snap["size"], 16)
        self.assertEqual(snap["bytes"][0], 9)  # Preloaded byte shows in the snapshot
        self.assertEqual(len(snap["bytes"]), 16)


class TestMemoryStep2(unittest.TestCase):  # Step 2: numbers <-> bytes (big-endian)
    def setUp(self):  # Runs before every test: a fresh memory
        self.memory = make_memory()

    def test_lw_10000(self):
        self.assertEqual(self.memory.value_to_bytes(10000, "SW"), bytes([0x00, 0x00, 0x27, 0x10]))  # 10000 = 0x2710, big end first

    def test_lw_minus_one_round_trip(self):
        data = self.memory.value_to_bytes(-1, "SW")
        self.assertEqual(data, bytes([0xFF, 0xFF, 0xFF, 0xFF]))  # Two's complement
        self.assertEqual(self.memory.bytes_to_value(data, "LW"), -1)  # Read back signed: stays -1

    def test_ld_64_bit(self):
        big = 2**40 + 5  # Needs more than 32 bits
        data = self.memory.value_to_bytes(big, "SD")
        self.assertEqual(len(data), 8)  # LD/SD use 8 bytes
        self.assertEqual(self.memory.bytes_to_value(data, "LD"), big)

    def test_sw_keeps_low_32_bits(self):
        data = self.memory.value_to_bytes(2**32 + 7, "SW")  # Too big for a word
        self.assertEqual(data, bytes([0, 0, 0, 7]))  # Only the low 32 bits are stored

    def test_double_2_5(self):
        data = self.memory.value_to_bytes(2.5, "S.D")
        self.assertEqual(data, bytes([0x40, 0x04, 0, 0, 0, 0, 0, 0]))  # IEEE 754 double
        self.assertEqual(self.memory.bytes_to_value(data, "L.D"), 2.5)  # Round trip

    def test_single_2_5_and_rounding(self):
        self.assertEqual(self.memory.value_to_bytes(2.5, "S.S"), bytes([0x40, 0x20, 0, 0]))  # IEEE 754 single
        back = self.memory.bytes_to_value(self.memory.value_to_bytes(0.1, "S.S"), "L.S")
        self.assertNotEqual(back, 0.1)  # 0.1 cannot be stored exactly in 4 bytes...
        self.assertAlmostEqual(back, 0.1, places=6)  # ...but it is very close

    def test_single_overflow_becomes_infinity(self):
        back = self.memory.bytes_to_value(self.memory.value_to_bytes(-1e300, "S.S"), "L.S")
        self.assertEqual(back, float("-inf"))  # Too big for a float: -inf, no crash

    def test_store_value_and_read_value(self):
        self.memory.store_value(16, 2.5, "S.D")  # What the memory window does
        self.assertEqual(self.memory.read_bytes(16, 8), bytes([0x40, 0x04, 0, 0, 0, 0, 0, 0]))  # Bytes at 16..23
        self.assertEqual(self.memory.read_value(16, "L.D"), 2.5)

    def test_bad_opcode_and_bad_length(self):
        with self.assertRaises(ValueError):
            self.memory.value_to_bytes(1, "ADD.D")  # Not a load/store
        with self.assertRaises(ValueError):
            self.memory.bytes_to_value(bytes(3), "LW")  # LW needs 4 bytes


if __name__ == "__main__":
    unittest.main()
