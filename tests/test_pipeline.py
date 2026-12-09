# Tests for core/pipeline.py (Member 5). Run: python -m unittest discover -s tests -t .
# Expected tables here follow the rules in core/pipeline.py; they are NOT the Tutorial 2 solutions
# (those tests come once we have the official tables).

import struct  # Builds the 8 bytes of a double for memory checks
import unittest  # Python's built-in test framework

from core.config import Config  # Real config: latencies, cache times
from core.engine import Component, Engine  # Real cycle loop, so Previous/Next/Reset are tested too
from core.instruction import Instruction  # Programs are built by hand (the parser is not merged yet)
from core.memory import Memory  # Member 3's real memory
from core.pipeline import BUBBLE, RegularPipeline  # The class under test, and the test-only integer placeholder


class FakeRegisters(Component):  # TODO(Member 4): replace with core.registers.RegisterFiles when merged
    def __init__(self, engine):
        super().__init__(engine)
        self.values = {f"R{i}": 0 for i in range(32)}  # Integer registers start at 0
        self.values.update({f"F{i}": 0.0 for i in range(32)})  # FP registers start at 0.0
        self.values.update(engine.config.int_registers)  # Preloaded values
        self.values.update(engine.config.fp_registers)

    def read(self, reg):  # Agreed interface: (value, qi); qi is always None in regular mode
        return self.values[reg], None

    def write(self, reg, value):
        if reg != "R0":  # R0 is always 0
            self.values[reg] = value

    def snapshot(self):
        return dict(self.values)


class FakeCache(Component):  # TODO(Member 4): replace with core.cache.Cache when merged
    def __init__(self, engine):  # Only remembers which blocks were used (no size limit, no LRU, write-through)
        super().__init__(engine)
        self.blocks = set()
        self.accesses = []  # (address, is_write, results) for every call, to check it is called once

    def access(self, addr, size, is_write=False, data=None):  # Same as Member 4's Cache.access: timed and counted
        assert not is_write, "stores must call access() then write(), like Member 4's cache"
        config = self.engine.config
        results, cycles = [], 0
        for block in range(addr // config.block_size, (addr + size - 1) // config.block_size + 1):
            hit = block in self.blocks
            cycles += config.cache_hit_latency + (0 if hit else config.cache_miss_penalty)
            results.append((block, "hit" if hit else "miss"))
            self.blocks.add(block)
        self.accesses.append((addr, results))
        return self.engine.get("memory").read_bytes(addr, size), cycles, results

    def write(self, addr, data):  # Same as Member 4's Cache.write: the real write, not counted (write-through)
        self.engine.get("memory").write_bytes(addr, data)

    def snapshot(self):
        return {"blocks": sorted(self.blocks)}


def build_with_fakes(engine):  # Same components and order as core.pipeline.build_pipeline
    engine.add_component("registers", FakeRegisters(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", FakeCache(engine))
    engine.add_component("pipeline", RegularPipeline(engine))


def build_with_bubbles(engine):  # TEST ONLY: like build_with_fakes, but the pipeline accepts BUBBLE placeholders
    engine.add_component("registers", FakeRegisters(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", FakeCache(engine))
    engine.add_component("pipeline", RegularPipeline(engine, allow_bubbles=True))


def ins(index, opcode, dest=None, src1=None, src2=None, immediate=None, raw=""):  # Short Instruction builder
    return Instruction(index=index, opcode=opcode, dest=dest, src1=src1, src2=src2,
                       immediate=immediate, raw=raw or opcode)


def double_bytes(value):  # Memory preload dict {address: byte} for one double at address 0
    return dict(enumerate(struct.pack(">d", value)))


def run(program, latencies=None, build=build_with_fakes, **config_values):  # Runs a program to the end; returns the engine
    config_values.setdefault("cache_miss_penalty", 0)  # Timing tests: every access 1 cycle unless asked
    config = Config(**config_values)
    config.latencies.update(latencies or {})
    engine = Engine(config, program, build)
    engine.run()
    return engine


def stages(engine, row):  # The row's cells in cycle order, e.g. ["IF", "ID", "s", "A1", ...]
    cells = engine.current()["components"]["pipeline"]["rows"][row]["cells"]
    return [cells[c] for c in sorted(cells)]


def cycle_of(engine, row, stage):  # First cycle in which a row shows the given stage
    cells = engine.current()["components"]["pipeline"]["rows"][row]["cells"]
    return min(c for c, s in cells.items() if s == stage)


class TestForwardingAndStalls(unittest.TestCase):
    def test_1_fp_to_fp_forwarding_no_stall(self):  # 1-cycle ADD.D: result forwarded straight to MUL.D
        program = [ins(0, "ADD.D", "F2", "F0", "F4"), ins(1, "MUL.D", "F6", "F2", "F8")]
        engine = run(program, {"ADD.D": 1, "MUL.D": 3})
        self.assertEqual(stages(engine, 0), ["IF", "ID", "A1", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "M1", "M2", "M3", "MEM", "WB"])  # No s

    def test_2_load_use_one_stall(self):  # Loaded value only exists after MEM
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "ADD.D", "F2", "F0", "F4")]
        engine = run(program)
        self.assertEqual(stages(engine, 0), ["IF", "ID", "EX", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "A1", "A2", "MEM", "WB"])
        self.assertEqual(stages(engine, 1).count("s"), 1)  # Exactly one stall

    def test_3_alu_to_store_value_no_stall(self):  # Store needs its value only at MEM
        program = [ins(0, "ADD.D", "F2", "F0", "F4"), ins(1, "S.D", None, "R1", "F2", 0)]
        engine = run(program, {"ADD.D": 1})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])

    def test_4_fp_result_waits_for_last_fp_stage(self):  # MUL.D result usable the cycle after M3
        program = [ins(0, "MUL.D", "F0", "F2", "F4"), ins(1, "ADD.D", "F6", "F0", "F8")]
        engine = run(program, {"MUL.D": 3, "ADD.D": 2})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "s", "A1", "A2", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "A1"), cycle_of(engine, 0, "M3") + 1)


class TestStructuralHazards(unittest.TestCase):
    def assert_one_per_cycle(self, engine, stage):  # Never two rows in the same MEM/WB cycle
        rows = engine.current()["components"]["pipeline"]["rows"]
        cycles = [c for row in rows for c, s in row["cells"].items() if s == stage]
        self.assertEqual(len(cycles), len(set(cycles)), f"two instructions in {stage} at once")

    def test_5_wb_conflict_oldest_first(self):  # MUL.D and ADD.D would both reach MEM/WB in cycle 6/7
        program = [ins(0, "MUL.D", "F0", "F2", "F4"), ins(1, "ADD.D", "F6", "F8", "F10")]
        engine = run(program, {"MUL.D": 3, "ADD.D": 2})
        self.assertEqual(stages(engine, 0), ["IF", "ID", "M1", "M2", "M3", "MEM", "WB"])  # Older: no stall
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "A1", "A2", "MEM", "WB"])  # Younger stalls in ID
        self.assertLess(cycle_of(engine, 0, "WB"), cycle_of(engine, 1, "WB"))
        self.assert_one_per_cycle(engine, "WB")

    def test_5b_waw_writes_stay_in_order(self):  # L.D F2 must not write F2 before the older MUL.D F2
        program = [ins(0, "MUL.D", "F2", "F4", "F6"), ins(1, "L.D", "F2", "R1", immediate=0)]
        engine = run(program, {"MUL.D": 3})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "s", "EX", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "WB"), cycle_of(engine, 0, "WB") + 1)

    def test_6_mem_conflict_oldest_first(self):  # ADD.D (older) and L.D both want MEM in cycle 5
        program = [ins(0, "ADD.D", "F2", "F0", "F4"), ins(1, "L.D", "F6", "R1", immediate=0)]
        engine = run(program, {"ADD.D": 2})
        self.assertEqual(stages(engine, 0), ["IF", "ID", "A1", "A2", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "EX", "MEM", "WB"])
        self.assert_one_per_cycle(engine, "MEM")

    def test_7_div_is_pipelined(self):  # Second independent DIV.D enters D1 the next cycle
        program = [ins(0, "DIV.D", "F0", "F2", "F4"), ins(1, "DIV.D", "F6", "F8", "F10")]
        engine = run(program, {"DIV.D": 4})
        self.assertEqual(cycle_of(engine, 1, "D1"), cycle_of(engine, 0, "D1") + 1)
        self.assertNotIn("s", stages(engine, 1))

    def test_instructions_behind_a_stall_wait_in_if(self):  # The third instruction cannot enter ID
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "ADD.D", "F2", "F0", "F4"),
                   ins(2, "MUL.D", "F6", "F8", "F10")]
        engine = run(program, {"MUL.D": 3})
        self.assertEqual(stages(engine, 2)[:4], ["IF", "s", "ID", "M1"])


class TestCache(unittest.TestCase):
    def test_8_miss_mem_time_is_hit_latency_plus_penalty(self):
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "L.D", "F2", "R1", immediate=8)]
        engine = run(program, cache_hit_latency=1, cache_miss_penalty=10, block_size=16)
        self.assertEqual(stages(engine, 0).count("MEM"), 1 + 10)  # Miss
        self.assertEqual(stages(engine, 1).count("MEM"), 1)  # Same block: hit
        self.assertEqual(stages(engine, 1), ["IF", "ID"] + ["s"] * 10 + ["EX", "MEM", "WB"])  # Waits in ID, no freeze
        self.assertEqual(len(engine.get("cache").accesses), 2)  # Each load calls the cache exactly once

    def test_store_miss_takes_full_cache_time(self):  # Stores are timed and counted too, then really written
        program = [ins(0, "S.D", None, "R1", "F2", 16)]
        engine = run(program, fp_registers={"F2": 6.0}, cache_hit_latency=1, cache_miss_penalty=10)
        self.assertEqual(stages(engine, 0).count("MEM"), 1 + 10)  # Miss: hit latency + penalty
        self.assertEqual(engine.get("cache").accesses, [(16, [(1, "miss")])])  # One counted access, block 1
        self.assertEqual(engine.get("memory").read_bytes(16, 8), struct.pack(">d", 6.0))  # All 8 bytes written

    def test_hit_latency_above_one(self):
        program = [ins(0, "L.D", "F0", "R1", immediate=0)]
        engine = run(program, cache_hit_latency=2, cache_miss_penalty=3)
        self.assertEqual(stages(engine, 0).count("MEM"), 2 + 3)


class TestValues(unittest.TestCase):
    def test_load_compute_store(self):  # Data really moves: memory -> F0 -> F2 -> memory
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "MUL.D", "F2", "F0", "F4"),
                   ins(2, "S.D", None, "R1", "F2", 16)]
        engine = run(program, memory_preload=double_bytes(4.0), fp_registers={"F4": 2.5})
        registers = engine.current()["components"]["registers"]
        self.assertEqual(registers["F0"], 4.0)
        self.assertEqual(registers["F2"], 10.0)
        self.assertEqual(engine.get("memory").read_bytes(16, 8), struct.pack(">d", 10.0))  # All 8 bytes

    def test_load_after_store_miss_reads_the_stored_value(self):  # The load must not read before the store writes
        from core.pipeline import build_pipeline  # Also with Member 4's real cache
        program = [ins(0, "S.D", None, "R0", "F4", 16), ins(1, "L.D", "F8", "R0", immediate=16)]
        for build in (build_with_fakes, build_pipeline):
            with self.subTest(build=build.__name__):
                engine = run(program, build=build, fp_registers={"F4": 6.0}, cache_miss_penalty=10)  # Store misses
                self.assertEqual(engine.get("memory").read_value(16, "L.D"), 6.0)  # Store wrote (memory held 3.0)
                self.assertEqual(engine.get("registers").read("F8")[0], 6.0)  # Load got the stored value, not 3.0

    def test_register_written_only_at_wb(self):
        program = [ins(0, "ADD.D", "F2", "F0", "F4")]
        config = Config(fp_registers={"F0": 1.0, "F4": 2.0})
        engine = Engine(config, program, build_with_fakes)
        for _ in range(4):  # IF ID A1 A2
            engine.step()
        self.assertEqual(engine.current()["components"]["registers"]["F2"], 0.0)  # Not yet
        engine.run()  # MEM WB
        self.assertEqual(engine.current()["components"]["registers"]["F2"], 3.0)

    def test_divide_by_zero_does_not_crash(self):
        engine = run([ins(0, "DIV.D", "F2", "F4", "F6")], fp_registers={"F4": 1.0})
        self.assertEqual(engine.current()["components"]["registers"]["F2"], float("inf"))

    def test_unsupported_opcode_is_refused(self):  # Integer ops and branches do not run in this mode
        with self.assertRaises(ValueError) as error:
            run([ins(0, "DADDI", "R1", "R1", immediate=8)])
        self.assertIn("Line 1: DADDI", str(error.exception))


class TestEngine(unittest.TestCase):
    def test_9_reset_starts_from_empty_state(self):
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "S.D", None, "R1", "F0", 8)]
        config = Config(memory_preload=double_bytes(4.0), cache_miss_penalty=0)
        engine = Engine(config, program, build_with_fakes)
        start_bytes = engine.get("memory").read_bytes(8, 8)  # Default memory: 2.0 at 8-15 (clarification 12)
        engine.run()
        first_table = engine.current()["components"]["pipeline"]["rows"]
        self.assertEqual(engine.get("memory").read_bytes(8, 8), struct.pack(">d", 4.0))  # Store happened
        engine.reset()
        start = engine.current()
        self.assertEqual(start["cycle"], 0)
        self.assertEqual(start["components"]["pipeline"]["rows"], [])  # Empty table
        self.assertEqual(start["components"]["registers"]["F0"], 0.0)  # Registers back to preload
        self.assertEqual(engine.get("memory").read_bytes(8, 8), start_bytes)  # Memory back to start
        self.assertEqual(engine.get("cache").blocks, set())  # Cache empty
        engine.run()
        self.assertEqual(engine.current()["components"]["pipeline"]["rows"], first_table)  # Same run again

    def test_previous_shows_saved_cycle(self):
        engine = run([ins(0, "ADD.D", "F2", "F0", "F4")])
        last = engine.cycle
        engine.previous()
        self.assertEqual(engine.current()["cycle"], last - 1)
        self.assertEqual(engine.current()["components"]["pipeline"]["rows"][0]["cells"].get(last), None)


class TestTeamAnswers(unittest.TestCase):  # One test per answer in "Regular Pipeline Answers" (9 Dec), Part 3 task 4
    def test_q1_store_waits_after_ex(self):  # Lecture 3 FP figure: S.D goes IF ID EX s s s MEM
        program = [ins(0, "ADD.D", "F2", "F4", "F6"), ins(1, "S.D", None, "R0", "F2", 0)]
        engine = run(program, {"ADD.D": 4})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "s", "s", "s", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "MEM"), 8)  # Same MEM cycle as when it waited in ID: same total

    def test_q1_lecture_figure(self):  # Full example of the figure: L.D / MUL.D / ADD.D / S.D, latencies 7 and 4
        program = [ins(0, "L.D", "F4", "R2", immediate=0), ins(1, "MUL.D", "F0", "F4", "F6"),
                   ins(2, "ADD.D", "F2", "F0", "F8"), ins(3, "S.D", None, "R2", "F2", 0)]
        engine = run(program, {"MUL.D": 7, "ADD.D": 4})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s"] + [f"M{i}" for i in range(1, 8)] + ["MEM", "WB"])
        self.assertEqual(stages(engine, 2), ["IF", "s", "ID"] + ["s"] * 6 + ["A1", "A2", "A3", "A4", "MEM", "WB"])
        cells = engine.current()["components"]["pipeline"]["rows"][3]["cells"]
        self.assertEqual([cells[c] for c in range(12, 19)], ["ID", "EX", "s", "s", "s", "MEM", "WB"])
        # S.D waits after EX for ADD.D's A4 (cycle 15), then one more cycle because ADD.D is in MEM in cycle 16

    def test_q1_other_instructions_still_stall_in_id(self):  # Only stores changed
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "MUL.D", "F2", "F0", "F4")]
        engine = run(program, {"MUL.D": 3})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "M1", "M2", "M3", "MEM", "WB"])  # Load-use: 1 stall

    def test_q4_load_then_store_of_the_loaded_value_no_stall(self):  # Forwarded MEM/WB -> MEM
        program = [ins(0, "L.D", "F2", "R0", immediate=0), ins(1, "S.D", None, "R0", "F2", 8)]
        engine = run(program)
        self.assertEqual(stages(engine, 0), ["IF", "ID", "EX", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])  # 0 stalls
        self.assertEqual(engine.get("memory").read_value(8, "L.D"), 4.0)  # The loaded 4.0 was stored at 8

    def test_q5_waw_div_then_load(self):  # No WB collision, yet the short L.D must write F2 after the long DIV.D
        program = [ins(0, "DIV.D", "F2", "F4", "F6"), ins(1, "L.D", "F2", "R0", immediate=0)]
        engine = run(program, {"DIV.D": 4}, fp_registers={"F4": 8.0, "F6": 2.0})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "s", "s", "EX", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "WB"), cycle_of(engine, 0, "WB") + 1)  # Writes in program order
        self.assertEqual(engine.get("registers").read("F2")[0], 4.0)  # Final F2 = the load (memory 0-7), not 8/2

    def test_q7_store_wb_does_not_delay_others(self):  # A store's W writes no register and blocks nobody
        program = [ins(0, "S.D", None, "R0", "F4", 16), ins(1, "L.D", "F6", "R0", immediate=8),
                   ins(2, "ADD.D", "F8", "F10", "F12")]
        engine = run(program, {"ADD.D": 1})
        self.assertEqual(stages(engine, 0), ["IF", "ID", "EX", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])  # No s: right behind the store
        self.assertEqual(stages(engine, 2), ["IF", "ID", "A1", "MEM", "WB"])


class TestTutorial2Exercise2(unittest.TestCase):  # Practice Assignment 2 (Winter 2026), Exercise 2
    # Program in the tutorial: MUL.D F0,F4,F6 / ... / ... / ADD.D F2,F4,F6 / ... / ... / L.D F2,0(R2)
    # The four "..." lines are integer instructions. Regular mode does not run them (TA's ruling), so here they
    # are BUBBLE placeholders: each takes one IF and one ID cycle and nothing else (test only, see core/pipeline.py).
    # Latencies from the exercise: MUL.D 7, ADD.D 4. The tutorial has no cache, so MEM takes 1 cycle.
    # The printed solution puts MUL.D and ADD.D both in MEM in cycle 10 and says "cycle 10 is ok", which contradicts
    # its own note that only one instruction may use memory. Our rule: one MEM per cycle, oldest first.

    PROGRAM = [ins(0, "MUL.D", "F0", "F4", "F6"),  # MUL.D F0,F4,F6
               ins(1, BUBBLE),  # ... (integer)
               ins(2, BUBBLE),  # ... (integer)
               ins(3, "ADD.D", "F2", "F4", "F6"),  # ADD.D F2,F4,F6
               ins(4, BUBBLE),  # ... (integer)
               ins(5, BUBBLE),  # ... (integer)
               ins(6, "L.D", "F2", "R2", immediate=0)]  # L.D F2,0(R2)

    # Derived by hand from the team rules, row by row (NOT copied from the printed solution):
    # MUL.D: no hazards, M1..M7, MEM 10, WB 11.
    # ADD.D: fetched at 4; A1 at 6 would put MEM at 10, the same cycle as MUL.D -> it stalls once, A1 at 7,
    #        MEM 11, WB 12 (after MUL.D's WB at 11, so writes stay in order).
    # Placeholders: each only takes an IF and an ID cycle; the second one waits in IF while ADD.D waits in ID.
    # L.D: writes F2 like ADD.D, so its MEM must come after ADD.D's MEM (11) -> EX 11, MEM 12, WB 13.
    DERIVED = {
        0: {1: "IF", 2: "ID", 3: "M1", 4: "M2", 5: "M3", 6: "M4", 7: "M5", 8: "M6", 9: "M7", 10: "MEM", 11: "WB"},
        1: {2: "IF", 3: "ID"},
        2: {3: "IF", 4: "ID"},
        3: {4: "IF", 5: "ID", 6: "s", 7: "A1", 8: "A2", 9: "A3", 10: "A4", 11: "MEM", 12: "WB"},
        4: {5: "IF", 6: "s", 7: "ID"},
        5: {7: "IF", 8: "ID"},
        6: {8: "IF", 9: "ID", 10: "s", 11: "EX", 12: "MEM", 13: "WB"},
    }

    # The printed solution's rows for the three real instructions (the placeholders are not in its timing list)
    PRINTED = {
        0: {1: "IF", 2: "ID", 3: "M1", 4: "M2", 5: "M3", 6: "M4", 7: "M5", 8: "M6", 9: "M7", 10: "MEM", 11: "WB"},
        3: {4: "IF", 5: "ID", 6: "A1", 7: "A2", 8: "A3", 9: "A4", 10: "MEM", 11: "WB"},
        6: {7: "IF", 8: "ID", 9: "EX", 10: "MEM", 11: "WB"},
    }

    # Every cell where our table differs from the printed one: (row, cycle, ours, printed); "" = empty.
    # ADD.D's differences come from the MEM conflict at cycle 10 (ours waits one cycle). L.D's come from that
    # delay plus its own WAW wait (it must write F2 after ADD.D). MUL.D is identical.
    DIFFERENCES = [
        (3, 6, "s", "A1"), (3, 7, "A1", "A2"), (3, 8, "A2", "A3"), (3, 9, "A3", "A4"),
        (3, 10, "A4", "MEM"), (3, 11, "MEM", "WB"), (3, 12, "WB", ""),
        (6, 7, "", "IF"), (6, 8, "IF", "ID"), (6, 9, "ID", "EX"), (6, 10, "s", "MEM"),
        (6, 11, "EX", "WB"), (6, 12, "MEM", ""), (6, 13, "WB", ""),
    ]

    def setUp(self):
        self.engine = run(self.PROGRAM, {"MUL.D": 7, "ADD.D": 4, "L.D": 1}, build=build_with_bubbles,
                          cache_hit_latency=1, cache_miss_penalty=0)
        self.rows = self.engine.current()["components"]["pipeline"]["rows"]

    def test_simulator_matches_derived_table(self):
        for row, expected in self.DERIVED.items():
            self.assertEqual(self.rows[row]["cells"], expected, f"row {row}")

    def test_differences_from_printed_solution_are_exactly_these(self):
        found = []
        for row in self.PRINTED:
            ours, printed = self.rows[row]["cells"], self.PRINTED[row]
            for cycle in sorted(set(ours) | set(printed)):
                if ours.get(cycle, "") != printed.get(cycle, ""):
                    found.append((row, cycle, ours.get(cycle, ""), printed.get(cycle, "")))
        self.assertEqual(found, self.DIFFERENCES)

    def test_one_write_back_per_cycle(self):  # MUL.D 11, ADD.D 12, L.D 13: the printed cycle-11 conflict cannot happen
        wb_cycles = [c for row in self.rows for c, s in row["cells"].items() if s == "WB"]
        self.assertEqual(sorted(wb_cycles), [11, 12, 13])

    def test_bubbles_are_refused_without_the_test_flag(self):  # Users can never load a placeholder
        with self.assertRaises(ValueError):
            run(self.PROGRAM, {"MUL.D": 7, "ADD.D": 4, "L.D": 1}, build=build_with_fakes,
                cache_hit_latency=1, cache_miss_penalty=0)


if __name__ == "__main__":
    unittest.main()
