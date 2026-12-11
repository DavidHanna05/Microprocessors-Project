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
    def test_configured_size_and_zeros_after_80(self):
        memory = make_memory(memory_size=128)  # A small 128-byte memory
        self.assertEqual(memory.size, 128)  # 128 boxes
        self.assertEqual(memory.read_bytes(80, 48), bytes(48))  # Everything after the 10 starting doubles is 0

    def test_initial_ten_doubles(self):  # TA clarification: addresses 0..79 hold these 10 doubles
        memory = make_memory()
        expected = [4.0, 2.0, 3.0, 6.0, 5.0, 10.0, 7.0, 8.0, 9.0, 9.0]
        values = [memory.read_value(8 * i, "L.D") for i in range(10)]  # Read 0-7, 8-15, ..., 72-79
        self.assertEqual(values, expected)
        self.assertEqual(memory.read_bytes(0, 8), bytes([0, 0, 0, 0, 0, 0, 0x10, 0x40]))  # 4.00 in IEEE 754, little-endian

    def test_changing_16_to_6_gives_right_bytes(self):  # TA example: 3.00 at 16-23 becomes 6.00
        memory = make_memory()
        memory.store_value(16, 6.0, "S.D")
        self.assertEqual(memory.read_bytes(16, 8), bytes([0, 0, 0, 0, 0, 0, 0x18, 0x40]))  # 6.00 in IEEE 754, little-endian
        self.assertEqual(memory.read_value(8, "L.D"), 2.0)  # Neighbours untouched
        self.assertEqual(memory.read_value(24, "L.D"), 6.0)

    def test_tiny_memory_keeps_only_what_fits(self):
        memory = make_memory(memory_size=16, block_size=16)  # Room for 2 doubles only
        self.assertEqual(memory.read_value(0, "L.D"), 4.0)
        self.assertEqual(memory.read_value(8, "L.D"), 2.0)

    def test_write_then_read_4_bytes(self):
        memory = make_memory()
        memory.write_bytes(100, bytes([0x00, 0x00, 0x27, 0x10]))  # 4 bytes at addresses 100..103 (past the starting doubles)
        self.assertEqual(memory.read_bytes(100, 4), bytes([0x00, 0x00, 0x27, 0x10]))  # Same bytes come back
        self.assertEqual(memory.read_bytes(99, 1), bytes([0]))  # The box before is untouched
        self.assertEqual(memory.read_bytes(104, 1), bytes([0]))  # The box after is untouched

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


class TestMemoryStep2(unittest.TestCase):  # Step 2: numbers <-> bytes (little-endian)
    def setUp(self):  # Runs before every test: a fresh memory
        self.memory = make_memory()

    def test_lw_10000(self):
        self.assertEqual(self.memory.value_to_bytes(10000, "SW"), bytes([0x10, 0x27, 0x00, 0x00]))  # 10000 = 0x2710, little end first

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
        self.assertEqual(data, bytes([7, 0, 0, 0]))  # Only the low 32 bits are stored

    def test_double_2_5(self):
        data = self.memory.value_to_bytes(2.5, "S.D")
        self.assertEqual(data, bytes([0, 0, 0, 0, 0, 0, 0x04, 0x40]))  # IEEE 754 double, least significant byte first
        self.assertEqual(self.memory.bytes_to_value(data, "L.D"), 2.5)  # Round trip

    def test_single_2_5_and_rounding(self):
        self.assertEqual(self.memory.value_to_bytes(2.5, "S.S"), bytes([0, 0, 0x20, 0x40]))  # IEEE 754 single
        back = self.memory.bytes_to_value(self.memory.value_to_bytes(0.1, "S.S"), "L.S")
        self.assertNotEqual(back, 0.1)  # 0.1 cannot be stored exactly in 4 bytes...
        self.assertAlmostEqual(back, 0.1, places=6)  # ...but it is very close

    def test_single_overflow_becomes_infinity(self):
        back = self.memory.bytes_to_value(self.memory.value_to_bytes(-1e300, "S.S"), "L.S")
        self.assertEqual(back, float("-inf"))  # Too big for a float: -inf, no crash

    def test_store_value_and_read_value(self):
        self.memory.store_value(16, 2.5, "S.D")  # What the memory window does
        self.assertEqual(self.memory.read_bytes(16, 8), bytes([0, 0, 0, 0, 0, 0, 0x04, 0x40]))  # Bytes at 16..23
        self.assertEqual(self.memory.read_value(16, "L.D"), 2.5)

    def test_bad_opcode_and_bad_length(self):
        with self.assertRaises(ValueError):
            self.memory.value_to_bytes(1, "ADD.D")  # Not a load/store
        with self.assertRaises(ValueError):
            self.memory.bytes_to_value(bytes(3), "LW")  # LW needs 4 bytes


if __name__ == "__main__":
    unittest.main()
