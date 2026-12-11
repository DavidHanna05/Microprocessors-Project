# Tests for core/cache.py (Member 4). Run: python -m unittest discover -s tests -t .

import struct  # struct.pack("<d", x) gives the 8 little-endian bytes of a double
import unittest  # Python's built-in test framework

from core.cache import Cache  # The class under test
from core.config import Config  # Real config, so defaults match the program
from core.memory import Memory  # Real memory, the cache reads and writes it

DEFAULT_DOUBLES = [4.0, 2.0, 3.0, 6.0, 5.0, 10.0, 7.0, 8.0, 9.0, 9.0]  # Clarification 12: addresses 0-79


class FakeEngine:  # Only what the cache needs: config and get(name)
    def __init__(self, config):
        self.config = config  # The Config under test
        self.components = {}  # name -> component

    def get(self, name):  # Same as Engine.get
        return self.components[name]


def make_cache(**config_values):  # Builds memory + cache; returns (cache, memory)
    values = dict(cache_size=32, block_size=16, cache_hit_latency=1, cache_miss_penalty=10)  # Test defaults
    values.update(config_values)  # A test may change some of them
    engine = FakeEngine(Config(**values))  # Fake engine with a real Config
    memory = Memory(engine)  # Real memory
    for i, value in enumerate(DEFAULT_DOUBLES):  # Make sure the 10 default doubles are there
        memory.store_value(i * 8, value, "S.D")  # (harmless if Memory already preloads them)
    engine.components["memory"] = memory  # Registered so the cache can find it
    cache = Cache(engine)  # The cache under test
    engine.components["cache"] = cache
    return cache, memory


def d(x):  # Bytes of a double, little-endian (like core/memory.py)
    return struct.pack("<d", x)


class TestCache(unittest.TestCase):
    def test_block_on_its_way_is_not_a_hit(self):  # TA: a block reaches the cache only when its miss is over
        cache, _ = make_cache(cache_size=64)
        cycles1, results1 = cache.begin_access(112, 4, owner=1)  # SW 112: misses block 7, slot booked ("filling")
        cycles2, results2 = cache.begin_access(116, 4, owner=2)  # SW 116, before the first miss is over
        self.assertEqual(results1, [(7, "miss")])
        self.assertEqual(results2, [(7, "miss")])  # Block 7 has not arrived: a miss, not a hit
        self.assertEqual((cycles1, cycles2), (11, 11))  # Both pay hit latency + miss penalty
        self.assertEqual((cache.hits, cache.misses), (0, 2))
        booked = [slot for slot in cache.slots if slot["valid"] and slot["block"] == 7]
        self.assertEqual(len(booked), 1)  # One slot for block 7, not two
        self.assertTrue(booked[0]["filling"])  # Still waiting for memory
        cache.finish_access(112, 4)  # The first miss is over: the block arrives
        self.assertFalse(booked[0]["filling"])
        cycles3, results3 = cache.begin_access(120, 4, owner=3)  # Now it really is in the cache
        self.assertEqual((cycles3, results3), (1, [(7, "hit")]))

    def test_regular_pipeline_counts_a_booked_block_as_a_hit(self):  # In order: the older miss finishes first
        cache, _ = make_cache(cache_size=64)
        cache.begin_access(16, 8)  # S.D 0(R1), R1 = 16: misses block 1
        cycles, results = cache.begin_access(16, 8, booked_is_hit=True)  # L.D 0(R1), timed in ID
        self.assertEqual((cycles, results), (1, [(1, "hit")]))  # It reaches MEM after the block arrived

    def test_flushed_wait_on_booked_block_is_undone(self):  # A wrong-path access on a booked block
        cache, _ = make_cache(cache_size=64)
        cache.begin_access(112, 4, owner=1)  # Right path: misses block 7
        cache.begin_access(116, 4, owner=5)  # Wrong path: also a miss on the booked block
        cache.flush(after_issue_no=3)  # Branch #3 mispredicted: owner 5 is undone
        self.assertEqual((cache.hits, cache.misses), (0, 1))  # Only the right-path miss is counted
        booked = [slot for slot in cache.slots if slot["valid"] and slot["block"] == 7]
        self.assertEqual(len(booked), 1)  # Block 7 is still booked for the right-path store
        self.assertTrue(booked[0]["filling"])

    def test_1_starts_empty(self):
        cache, _ = make_cache()
        self.assertEqual(len(cache.slots), 2)  # 32 / 16 = 2 slots
        self.assertTrue(all(not s["valid"] for s in cache.slots))  # Every slot invalid
        self.assertEqual((cache.hits, cache.misses), (0, 0))  # Nothing counted yet

    def test_2_first_access_misses(self):
        cache, _ = make_cache()
        data, cycles, results = cache.access(0, 8)  # L.D from address 0
        self.assertEqual(results, [(0, "miss")])  # Block 0 was not cached
        self.assertEqual(cycles, 11)  # Hit latency 1 + penalty 10
        self.assertEqual(data, d(4.0))  # Address 0 holds 4.0

    def test_3_same_block_then_hits(self):
        cache, _ = make_cache()
        cache.access(0, 8)  # Miss, brings block 0 (addresses 0-15)
        data, cycles, results = cache.access(8, 8)  # Same block
        self.assertEqual(results, [(0, "hit")])
        self.assertEqual(cycles, 1)  # Only the hit latency
        self.assertEqual(data, d(2.0))  # Address 8 holds 2.0
        self.assertEqual((cache.hits, cache.misses), (1, 1))

    def test_4_brief_loop_pattern(self):
        cache, _ = make_cache(cache_size=256)
        kinds = [cache.access(a, 8)[2][0][1] for a in (0, 8, 16, 24)]  # Hit/miss of each access
        self.assertEqual(kinds, ["miss", "hit", "miss", "hit"])

    def test_5_access_spanning_two_blocks(self):
        cache, _ = make_cache()
        data, cycles, results = cache.access(12, 8)  # Bytes 12-19: blocks 0 and 1
        self.assertEqual(results, [(0, "miss"), (1, "miss")])  # Two block accesses
        self.assertEqual(cycles, 22)  # 11 + 11
        self.assertEqual(data, d(2.0)[4:] + d(3.0)[:4])  # Second half of 2.0, first half of 3.0

    def test_6_lru_eviction(self):
        cache, _ = make_cache()  # 2 slots
        for addr in (0, 16, 0, 32):  # Blocks 0, 1, 0, then 2
            cache.access(addr, 8)
        cached = {s["block"] for s in cache.slots if s["valid"]}  # Blocks now in the cache
        self.assertEqual(cached, {0, 2})  # Block 1 was least recently used, so it was evicted

    def test_7_store_flow(self):
        cache, memory = make_cache()
        cache.access(16, 8)  # S.D starts: one counted miss
        self.assertEqual((cache.hits, cache.misses), (0, 1))
        cache.write(16, d(6.0))  # S.D write-result cycle
        self.assertEqual((cache.hits, cache.misses), (0, 1))  # write() is not counted
        self.assertEqual(memory.read_bytes(16, 8), d(6.0))  # Write-through: all 8 memory bytes changed
        data, cycles, results = cache.access(16, 8)  # A following load
        self.assertEqual(results, [(1, "hit")])
        self.assertEqual(data, d(6.0))  # The cache holds the new bytes

    def test_8_write_keeps_lru_order(self):
        cache, _ = make_cache()
        cache.access(0, 8)  # Block 0 used first
        cache.access(16, 8)  # Block 1 used second
        before = [(s["block"], s["last_used"]) for s in cache.slots]  # LRU state
        counter = cache.use_counter
        cache.write(0, d(1.5))  # Write to block 0
        self.assertEqual([(s["block"], s["last_used"]) for s in cache.slots], before)  # Unchanged
        self.assertEqual(cache.use_counter, counter)

    def test_9_write_after_eviction(self):
        cache, memory = make_cache()
        cache.access(16, 8)  # Store starts on block 1
        cache.access(0, 8)  # Block 0
        cache.access(32, 8)  # Block 2 evicts block 1 (LRU)
        self.assertIsNone(cache._find(1))  # Block 1 is gone
        counts = (cache.hits, cache.misses)
        cache.write(16, d(6.0))  # Must not crash: write-allocate brings block 1 back silently
        self.assertEqual((cache.hits, cache.misses), counts)  # Not counted
        self.assertEqual(memory.read_bytes(16, 8), d(6.0))  # Memory updated
        self.assertEqual(bytes(cache._find(1)["data"][0:8]), d(6.0))  # Cache updated

    def test_10_access_with_is_write(self):
        cache, memory = make_cache()
        result = cache.access(24, 8, is_write=True, data=d(7.5))  # Old-style store call
        self.assertEqual(result, (None, 0, []))
        self.assertEqual((cache.hits, cache.misses), (0, 0))  # Not counted
        self.assertEqual(memory.read_bytes(24, 8), d(7.5))  # Written through

    def test_11_snapshot_plain_types(self):
        cache, _ = make_cache()
        cache.access(0, 8)  # Miss
        cache.access(8, 8)  # Hit
        snap = cache.snapshot()

        def check(value):  # Recursively checks for plain types only
            if isinstance(value, dict):
                for k, v in value.items():
                    self.assertIsInstance(k, str)
                    check(v)
            elif isinstance(value, list):
                for v in value:
                    check(v)
            else:
                self.assertIsInstance(value, (int, str, bool, type(None)))

        check(snap)
        self.assertEqual((snap["hits"], snap["misses"]), (1, 1))
        self.assertEqual(snap["last_results"], [[0, "hit"]])
        slot0 = snap["slots"][0]
        self.assertEqual((slot0["valid"], slot0["block"], slot0["start"], slot0["end"]), (True, 0, 0, 15))
        self.assertEqual(bytes(slot0["bytes"]), d(4.0) + d(2.0))  # Block 0 = addresses 0-15
        self.assertFalse(snap["slots"][1]["valid"])  # Second slot still empty

    def test_12_out_of_range(self):
        cache, _ = make_cache()  # Memory is 1024 bytes
        with self.assertRaises(ValueError):
            cache.access(1020, 8)  # Bytes 1020-1027 do not all exist
        with self.assertRaises(ValueError):
            cache.write(-8, d(1.0))  # Negative address


class TestBeginFinish(unittest.TestCase):  # The two halves of an access: data arrives at the end of the miss
    def test_13_miss_reserves_then_fills(self):
        cache, memory = make_cache()
        cycles, results = cache.begin_access(0, 8)  # Load starts: miss
        self.assertEqual((cycles, results), (11, [(0, "miss")]))
        slot = cache.snapshot()["slots"][0]
        self.assertEqual((slot["valid"], slot["filling"], slot["block"]), (True, True, 0))  # Reserved, no data
        self.assertEqual(cache.finish_access(0, 8), d(4.0))  # Last miss cycle: the data arrives
        slot = cache.snapshot()["slots"][0]
        self.assertFalse(slot["filling"])
        self.assertEqual(bytes(slot["bytes"]), d(4.0) + d(2.0))  # Whole block 0 is in the cache now
        self.assertEqual((cache.hits, cache.misses), (0, 1))  # finish_access is not counted

    def test_14_hit_is_not_filling(self):
        cache, _ = make_cache()
        cache.access(0, 8)  # Block 0 cached (begin + finish)
        cycles, results = cache.begin_access(8, 8)
        self.assertEqual((cycles, results), (1, [(0, "hit")]))
        self.assertFalse(cache.snapshot()["slots"][0]["filling"])
        self.assertEqual(cache.finish_access(8, 8), d(2.0))

    def test_15_store_write_fills_a_reserved_block(self):
        cache, memory = make_cache()
        cache.begin_access(16, 8)  # Store starts: miss, block 1 reserved
        cache.write(16, d(6.0))  # Its write (pipeline: end of MEM) fills the block first, then writes
        self.assertEqual(memory.read_bytes(16, 8), d(6.0))
        self.assertFalse(cache.snapshot()["slots"][0]["filling"])  # Block 1 arrived
        self.assertEqual(cache.finish_access(16, 8), d(6.0))  # And holds the new bytes

    def test_16_flush_undoes_an_abandoned_miss(self):
        cache, _ = make_cache()
        cache.begin_access(0, 8, owner=5)  # Wrong-path load #5 misses, then is flushed
        cache.begin_access(16, 8, owner=3)  # Right-path load #3 is still missing
        cache.flush(4)  # Branch #4 mispredicted: #5 will never call finish_access
        slots = cache.snapshot()["slots"]
        self.assertFalse(slots[0]["valid"])  # #5's reservation is gone: the slot is empty again
        self.assertEqual((slots[1]["block"], slots[1]["filling"]), (1, True))  # #3 still waits for its own finish
        self.assertEqual(cache.misses, 1)  # Only #3's miss is still counted


class TestMispredictRollback(unittest.TestCase):  # Wrong-path loads/stores leave no trace in the cache
    def state(self, cache):  # What the evaluators can see: blocks, data, LRU order and counters
        snap = cache.snapshot()
        return ([(s["valid"], s["block"], s["filling"], s["bytes"], s["last_used"]) for s in snap["slots"]],
                snap["hits"], snap["misses"])

    def test_17_wrong_path_miss_evicting_a_block_is_undone(self):
        cache, memory = make_cache()  # 2 slots
        cache.access(0, 8)  # Right path: block 0 (no owner needed)
        cache.access(16, 8)  # Right path: block 1
        before = self.state(cache)
        cache.begin_access(32, 8, owner=6)  # Wrong-path load #6: miss, evicts block 0 (LRU)
        cache.finish_access(32, 8)  # It even finished (the data arrived)
        cache.begin_access(16, 8, owner=7)  # Wrong-path load #7: hit, changes LRU
        cache.flush(5)  # Branch #5 mispredicted
        self.assertEqual(self.state(cache), before)  # Blocks, bytes, LRU times and counters as before
        self.assertEqual(cache.undo_log, [])  # Nothing left to undo
        self.assertEqual(cache.access(0, 8)[2], [(0, "hit")])  # Block 0 is really back (with 4.0 inside)
        self.assertEqual(cache.access(0, 8)[0], d(4.0))

    def test_18_older_access_after_the_wrong_one_is_kept(self):
        cache, _ = make_cache()
        cache.begin_access(32, 8, owner=6)  # Wrong-path #6 brings block 2 in
        cache.finish_access(32, 8)
        cache.begin_access(32, 8, owner=4)  # Then right-path #4 (older, it was waiting) hits that block
        cache.flush(5)  # Branch #5: only #6 is undone
        slot = cache.snapshot()["slots"][0]
        self.assertEqual((slot["valid"], slot["block"]), (True, 2))  # #4 used the block, so it stays
        self.assertEqual((cache.hits, cache.misses), (1, 0))  # #6's miss removed, #4's hit kept

    def test_19_only_younger_than_the_branch(self):
        cache, _ = make_cache()
        cache.begin_access(0, 8, owner=3)  # Older than branch #5: stays
        cache.begin_access(16, 8, owner=8)  # Younger: undone
        cache.flush(5)
        self.assertEqual([s["block"] for s in cache.snapshot()["slots"]], [0, None])
        self.assertEqual([e["owner"] for e in cache.undo_log], [3])  # Kept in case an older branch flushes later


if __name__ == "__main__":
    unittest.main()
