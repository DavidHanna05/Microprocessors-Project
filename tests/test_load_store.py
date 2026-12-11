# Tests for core/load_store.py (Member 3). Run: python -m unittest discover -s tests -t .

import unittest  # Python's built-in test framework

from core.config import Config  # Real config, so defaults match the program
from core.instruction import Instruction, IssuedInstruction  # To build fake issued loads/stores
from core.load_store import LoadStoreBuffers  # The class under test
from core.memory import Memory  # Our real memory (already tested), used by the fake cache


class FakeEngine:  # Only what the buffers use: config, cycle, get()
    def __init__(self, config):
        self.config = config  # Station sizes and latencies come from here
        self.cycle = 1  # Current cycle, read by on_cdb and flush
        self.components = {}  # name -> component, like the real engine

    def get(self, name):
        return self.components[name]


class FakeBranch:  # Stands in for Member 5's branch unit
    def __init__(self):
        self.allowed = True  # Set to False to pretend an older branch is unresolved

    def can_execute(self, record):
        return self.allowed


class FakeCache:  # Stands in for Member 4's cache (same two calls): always hit or always miss
    def __init__(self, memory, config, hit=True):
        self.memory, self.config, self.hit = memory, config, hit
        self.calls = []  # Every call, so tests can check what was asked

    def begin_access(self, addr, size, owner=None):  # Counted, timed start of a load/store (no data yet)
        self.calls.append(("begin_access", addr, size))
        cycles = self.config.cache_hit_latency + (0 if self.hit else self.config.cache_miss_penalty)
        results = [(addr // self.config.block_size, "hit" if self.hit else "miss")]
        return cycles, results

    def finish_access(self, addr, size):  # Last cache cycle: the bytes arrive
        self.calls.append(("finish_access", addr, size))
        return self.memory.read_bytes(addr, size)

    def write(self, addr, data):  # Store's actual write in its write cycle: not counted, write-through
        self.calls.append(("write", addr, bytes(data)))
        self.memory.write_bytes(addr, data)


def make_buffers(hit=True, **config_values):  # Builds LoadStoreBuffers with fake neighbours
    engine = FakeEngine(Config(**config_values))
    engine.components["memory"] = Memory(engine)  # Starts with 4.0, 2.0, 3.0, ... at 0, 8, 16, ...
    engine.components["cache"] = FakeCache(engine.components["memory"], engine.config, hit)
    engine.components["branch"] = FakeBranch()
    return LoadStoreBuffers(engine), engine


def run_cycle(buffers, engine, cycle):  # Runs the two phases the buffers take part in, in the agreed order
    engine.cycle = cycle
    buffers.write_result(cycle)
    buffers.execute(cycle)


def make_record(issue_no, opcode, **fields):  # A fake IssuedInstruction, e.g. make_record(1, "L.D", dest="F0")
    instruction = Instruction(index=issue_no - 1, opcode=opcode, raw=opcode, **fields)
    return IssuedInstruction(issue_no=issue_no, instruction=instruction, iteration=1, issue_cycle=1)


class TestBuffersStep3(unittest.TestCase):  # Step 3: buffer entries, accept, on_cdb, snapshot
    def test_tags_follow_config_sizes(self):
        buffers, _ = make_buffers(station_sizes={"A": 1, "M": 1, "I": 1, "L": 2, "S": 3, "B": 1})
        self.assertEqual([e.tag for e in buffers.loads], ["L1", "L2"])  # 2 load buffers
        self.assertEqual([e.tag for e in buffers.stores], ["S1", "S2", "S3"])  # 3 store buffers

    def test_fill_all_load_buffers(self):
        buffers, _ = make_buffers()  # Default: 3 load buffers
        tags = [buffers.accept(make_record(n, "L.D", dest="F0"), 8 * n, None, None, 1) for n in (1, 2, 3)]
        self.assertEqual(tags, ["L1", "L2", "L3"])  # Filled in order
        load = make_record(4, "L.D", dest="F2")
        self.assertFalse(buffers.has_free(load.instruction, 1))  # No load buffer left
        self.assertFalse(buffers.can_issue(load.instruction, 40, 1))  # So the issue unit must stall
        store = make_record(5, "S.D", src2="F2")
        self.assertTrue(buffers.has_free(store.instruction, 1))  # Store buffers are separate and still free

    def test_accept_fills_the_row(self):
        buffers, _ = make_buffers()
        tag = buffers.accept(make_record(1, "S.D", src1="R1", src2="F2"), 16, None, "M1", 2)
        row = buffers.stores[0]
        self.assertEqual(tag, "S1")
        self.assertTrue(row.busy)
        self.assertEqual((row.op, row.address, row.v, row.q), ("S.D", 16, None, "M1"))  # Waits for M1

    def test_store_waiting_on_m1_receives_value(self):
        buffers, engine = make_buffers()
        buffers.accept(make_record(1, "S.D", src2="F2"), 0, None, "M1", 1)  # S1 waits for M1
        buffers.accept(make_record(2, "S.D", src2="F4"), 8, None, "A1", 1)  # S2 waits for A1
        engine.cycle = 7  # The broadcast happens in cycle 7
        buffers.on_cdb("M1", 3.5)
        self.assertEqual((buffers.stores[0].v, buffers.stores[0].q), (3.5, None))  # S1 took the value
        self.assertEqual(buffers.stores[0].v_arrival, 7)  # and remembers it arrived in cycle 7
        self.assertEqual((buffers.stores[1].v, buffers.stores[1].q), (None, "A1"))  # S2 ignored it

    def test_snapshot_and_idle(self):
        buffers, _ = make_buffers()
        self.assertTrue(buffers.is_idle())  # Nothing in the buffers yet
        buffers.accept(make_record(1, "L.D", dest="F0"), 0, None, None, 1)
        self.assertFalse(buffers.is_idle())  # A load is waiting
        snap = buffers.snapshot()
        self.assertEqual(snap["loads"][0]["tag"], "L1")
        self.assertTrue(snap["loads"][0]["busy"])
        self.assertEqual(snap["loads"][0]["address"], 0)
        self.assertFalse(snap["loads"][1]["busy"])  # L2 still empty
        self.assertEqual(len(snap["stores"]), 3)  # Every store row is listed, even empty ones


class TestClashesStep4(unittest.TestCase):  # Step 4: Lecture 13 address clashes
    # Lecture example: LD F0,10(R1) / SD F1,12(R2) / LD F2,14(R3) / SD F3,16(R4) with R1=10, R2=8, R3=6, R4=4
    # -> every effective address is 20
    def setUp(self):
        self.buffers, _ = make_buffers()
        self.ld_f0 = make_record(1, "LD", dest="F0", src1="R1", immediate=10)
        self.sd_f1 = make_record(2, "SD", src1="R2", src2="F1", immediate=12)
        self.ld_f2 = make_record(3, "LD", dest="F2", src1="R3", immediate=14)
        self.sd_f3 = make_record(4, "SD", src1="R4", src2="F3", immediate=16)

    def test_store_waits_for_earlier_load(self):  # Case 1 (WAR): SD F1 must not pass LD F0
        self.buffers.accept(self.ld_f0, 20, None, None, 1)
        self.assertFalse(self.buffers.can_issue(self.sd_f1.instruction, 20, 2))

    def test_load_waits_for_earlier_store(self):  # Case 2 (RAW): LD F2 must not pass SD F1
        self.buffers.accept(self.sd_f1, 20, 1.0, None, 1)
        self.assertFalse(self.buffers.can_issue(self.ld_f2.instruction, 20, 2))

    def test_store_waits_for_earlier_store(self):  # Case 3 (WAW): SD F3 must not pass SD F1
        self.buffers.accept(self.sd_f1, 20, 1.0, None, 1)
        self.assertFalse(self.buffers.can_issue(self.sd_f3.instruction, 20, 2))

    def test_load_after_load_is_fine(self):  # Two loads of the same address never conflict
        self.buffers.accept(self.ld_f0, 20, None, None, 1)
        self.assertTrue(self.buffers.can_issue(self.ld_f2.instruction, 20, 2))

    def test_different_addresses_are_fine(self):  # Loads and stores may reorder when addresses differ
        self.buffers.accept(self.sd_f1, 20, 1.0, None, 1)
        self.assertTrue(self.buffers.can_issue(self.ld_f2.instruction, 40, 2))

    def test_clash_lasts_until_the_end_of_the_write_cycle(self):  # Quiz 3 model answer: S.D waits for L.D
        buffers, engine = make_buffers()  # (writes 10) and issues in 11, not in 10
        store = make_record(1, "S.D", src1="R0", src2="F2")
        buffers.accept(store, 16, 6.0, None, 1)  # Hit: executes 2, writes memory in 3
        load = make_record(2, "L.D", dest="F0", src1="R0")
        run_cycle(buffers, engine, 1)
        run_cycle(buffers, engine, 2)
        run_cycle(buffers, engine, 3)
        self.assertEqual(store.write_cycle, 3)
        self.assertFalse(buffers.can_issue(load.instruction, 16, 3))  # Still "uncompleted" in its write cycle
        self.assertTrue(buffers.can_issue(load.instruction, 16, 4))  # Issues the cycle after
        self.assertTrue(buffers.can_issue(load.instruction, 40, 3))  # Other addresses were never blocked

    def test_partial_overlap_counts(self):  # Byte ranges: SD at 16 touches 16..23
        self.buffers.accept(self.sd_f1, 16, 1.0, None, 1)
        lw = make_record(5, "LW", dest="R5", src1="R0", immediate=20)
        self.assertFalse(self.buffers.can_issue(lw.instruction, 20, 2))  # LW 20..23 is inside 16..23
        self.assertTrue(self.buffers.can_issue(lw.instruction, 24, 2))  # LW 24..27 is after it

    def test_clash_ends_when_store_leaves_buffer(self):  # Once the store has written, the load may issue
        self.buffers.accept(self.sd_f1, 20, 1.0, None, 1)
        self.buffers.stores[0].clear(free_from=6)  # Store wrote to memory in cycle 5 (step 5 will do this)
        self.assertTrue(self.buffers.can_issue(self.ld_f2.instruction, 20, 5))


class TestExecutionStep5(unittest.TestCase):  # Step 5: execution timing, results, stores, freeing, flush
    # TA: a load/store takes only cache time. Defaults: hit latency 1, miss penalty 10 -> hit 1 cycle, miss 11

    def test_load_hit_timing_and_value(self):  # Hit = 1 cycle: issued 1, executes 2, writes 3
        buffers, engine = make_buffers(hit=True)
        record = make_record(1, "L.D", dest="F0")
        buffers.accept(record, 8, None, None, 1)  # Address 8 holds 2.0 at start
        run_cycle(buffers, engine, 1)
        self.assertIsNone(record.exec_start)  # Not in its issue cycle
        run_cycle(buffers, engine, 2)
        self.assertEqual((record.exec_start, record.exec_end), (2, 2))
        self.assertEqual(buffers.ready_results(2), [])  # Not in its exec_end cycle
        self.assertEqual(buffers.ready_results(3), [(record, "L1", 2.0)])  # Ready the cycle after

    def test_load_miss_timing(self):  # Miss = 1 + 10 = 11 cycles: executes 2..12
        buffers, engine = make_buffers(hit=False)
        record = make_record(1, "L.D", dest="F0")
        buffers.accept(record, 0, None, None, 1)
        for cycle in range(1, 15):
            run_cycle(buffers, engine, cycle)
        self.assertEqual((record.exec_start, record.exec_end), (2, 12))
        self.assertEqual(buffers.loads[0].cache_results, [(0, "miss")])

    def test_instruction_latency_is_ignored(self):  # TA: no third field, only hit time and miss time count
        latencies = dict(Config().latencies, **{"L.D": 5})  # Even if a load latency of 5 were entered
        buffers, engine = make_buffers(hit=True, latencies=latencies)
        record = make_record(1, "L.D", dest="F0")
        buffers.accept(record, 0, None, None, 1)
        for cycle in range(1, 4):
            run_cycle(buffers, engine, cycle)
        self.assertEqual((record.exec_start, record.exec_end), (2, 2))  # Still 1 cycle (the hit)

    def test_store_waits_for_value_then_writes(self):  # Value on CDB in 5 -> executes 6 -> writes 7 (like Lecture 13: 16, 17)
        buffers, engine = make_buffers()
        record = make_record(1, "S.D", src1="R1", src2="F2")
        buffers.accept(record, 16, None, "M1", 1)  # Waits for M1
        for cycle in range(1, 5):
            run_cycle(buffers, engine, cycle)
        self.assertIsNone(record.exec_start)  # Still waiting for its value
        engine.cycle = 5
        buffers.write_result(5)
        buffers.on_cdb("M1", 6.0)  # In the real engine the CDB broadcasts during write_result
        buffers.execute(5)
        self.assertIsNone(record.exec_start)  # Value arrived this cycle: cannot start yet
        for cycle in range(6, 8):
            run_cycle(buffers, engine, cycle)
        self.assertEqual((record.exec_start, record.exec_end, record.write_cycle), (6, 6, 7))
        self.assertFalse(buffers.stores[0].busy)  # Freed in its write cycle
        self.assertEqual(buffers.stores[0].free_from, 8)  # Usable again from the next cycle
        self.assertEqual(engine.get("memory").read_value(16, "L.D"), 6.0)  # 3.00 at 16-23 became 6.00
        self.assertTrue(buffers.is_idle())

    def test_store_changes_memory_only_when_it_writes(self):  # Executes 2..12 on a miss, writes 13
        buffers, engine = make_buffers(hit=False)
        memory, cache = engine.get("memory"), engine.get("cache")
        record = make_record(1, "S.D", src1="R1", src2="F2")
        buffers.accept(record, 16, 6.0, None, 1)  # Address 16 holds 3.0 at start
        for cycle in range(1, 13):
            run_cycle(buffers, engine, cycle)
        self.assertEqual(record.exec_end, 12)
        self.assertEqual(memory.read_value(16, "L.D"), 3.0)  # Still the old value while executing
        run_cycle(buffers, engine, 13)
        self.assertEqual(record.write_cycle, 13)
        self.assertEqual(memory.read_value(16, "L.D"), 6.0)  # Changes in the write cycle
        self.assertEqual([call[0] for call in cache.calls], ["begin_access", "finish_access", "write"])  # Start, data, write
        self.assertEqual(cache.calls[2], ("write", 16, bytes([0, 0, 0, 0, 0, 0, 0x18, 0x40])))  # 6.0 written at 16 (little-endian)

    def test_no_limit_on_memory_operations(self):  # Limit turned off: every ready load/store starts at once
        buffers, engine = make_buffers()
        records = [make_record(n, "L.D", dest="F0") for n in (1, 2, 3)]  # Three loads...
        records.append(make_record(4, "S.D", src1="R0", src2="F2"))  # ...and a store, all at different addresses
        for n, record in enumerate(records[:3]):
            buffers.accept(record, 8 * n, None, None, 1)  # Addresses 0, 8, 16
        buffers.accept(records[3], 40, 1.0, None, 1)  # Address 40, value ready
        for cycle in range(1, 4):
            run_cycle(buffers, engine, cycle)
        self.assertEqual([r.exec_start for r in records], [2, 2, 2, 2])  # All four start in cycle 2

    def test_load_executes_behind_unresolved_branch(self):  # TA (8 Dec): execute yes, write waits (the CDB holds it)
        buffers, engine = make_buffers()
        record = make_record(1, "L.D", dest="F0")
        buffers.accept(record, 0, None, None, 1)
        engine.get("branch").allowed = False  # An older branch is still unresolved
        run_cycle(buffers, engine, 2)
        self.assertEqual((record.exec_start, record.exec_end), (2, 2))  # Executes anyway

    def test_store_waits_for_branch_before_writing(self):  # A store must not write memory behind a branch
        buffers, engine = make_buffers()
        record = make_record(1, "S.D", src1="R0", src2="F2")
        buffers.accept(record, 16, 6.0, None, 1)
        engine.get("branch").allowed = False  # An older branch is still unresolved
        for cycle in range(1, 6):
            run_cycle(buffers, engine, cycle)
        self.assertEqual(record.exec_end, 2)  # Executed in cycle 2
        self.assertIsNone(record.write_cycle)  # But has not written
        self.assertEqual(engine.get("memory").read_value(16, "L.D"), 3.0)  # Memory unchanged
        self.assertTrue(buffers.stores[0].busy)  # Still holding address and value
        engine.get("branch").allowed = True  # Branch resolved (predicted correctly)
        run_cycle(buffers, engine, 6)
        self.assertEqual(record.write_cycle, 6)  # Writes now
        self.assertEqual(engine.get("memory").read_value(16, "L.D"), 6.0)

    def test_release_frees_next_cycle(self):
        buffers, engine = make_buffers(station_sizes={"A": 1, "M": 1, "I": 1, "L": 1, "S": 1, "B": 1})
        record = make_record(1, "L.D", dest="F0")
        buffers.accept(record, 0, None, None, 1)
        for cycle in range(1, 4):
            run_cycle(buffers, engine, cycle)
        buffers.release("L1", 4)  # The CDB broadcast it in cycle 4
        self.assertFalse(buffers.has_free(record.instruction, 4))  # Not in the same cycle
        self.assertTrue(buffers.has_free(record.instruction, 5))  # From the next cycle

    def test_ld_with_f_register_reads_a_double(self):  # Lecture 13 notation: LD F0 means a double
        buffers, engine = make_buffers()
        record = make_record(1, "LD", dest="F0", src1="R0", immediate=0)
        buffers.accept(record, 0, None, None, 1)  # Address 0 holds 4.0 at start
        for cycle in range(1, 4):
            run_cycle(buffers, engine, cycle)
        self.assertEqual(buffers.ready_results(4), [(record, "L1", 4.0)])  # 4.0, not 4616189618054758400

    def test_sd_with_f_register_writes_a_double(self):  # SD F1 with 2.5 must store 2.5, not the integer 2
        buffers, engine = make_buffers()
        record = make_record(1, "SD", src1="R0", src2="F1", immediate=16)
        buffers.accept(record, 16, 2.5, None, 1)
        for cycle in range(1, 5):
            run_cycle(buffers, engine, cycle)
        memory = engine.get("memory")
        self.assertEqual(memory.read_bytes(16, 8), bytes([0, 0, 0, 0, 0, 0, 0x04, 0x40]))  # IEEE 754 for 2.5 (little-endian)
        self.assertEqual(memory.read_value(16, "L.D"), 2.5)

    def test_ld_with_r_register_stays_integer(self):  # LD R1 is a real 64-bit integer load
        buffers, engine = make_buffers()
        engine.get("memory").store_value(100, 123456789012, "SD")  # An integer placed at 100
        record = make_record(1, "LD", dest="R1", src1="R0", immediate=100)
        buffers.accept(record, 100, None, None, 1)
        for cycle in range(1, 4):
            run_cycle(buffers, engine, cycle)
        self.assertEqual(buffers.ready_results(4), [(record, "L1", 123456789012)])

    def test_flush_removes_younger_entries(self):
        buffers, engine = make_buffers()
        for n in (1, 2, 3):
            buffers.accept(make_record(n, "L.D", dest="F0"), 8 * n, None, None, 1)
        buffers.flush(1)  # A mispredicted branch with issue_no 1: drop everything issued after it
        self.assertEqual([e.busy for e in buffers.loads], [True, False, False])


if __name__ == "__main__":
    unittest.main()
