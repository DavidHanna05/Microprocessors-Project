# Tests for core/pipeline.py (Member 5). Run: python -m unittest discover -s tests -t .
# Expected tables here follow the rules in core/pipeline.py; they are NOT the Tutorial 2 solutions
# (those tests come once we have the official tables).

import struct  # Builds the 8 bytes of a double for memory checks
import unittest  # Python's built-in test framework

from core.config import Config  # Real config: latencies, cache times
from core.engine import Component, Engine  # Real cycle loop, so Previous/Next/Reset are tested too
from core.instruction import Instruction  # Programs are built by hand (the parser is not merged yet)
from core.memory import Memory  # Member 3's real memory
from core.pipeline import RegularPipeline  # The class under test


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

    def access(self, addr, size, is_write, data=None):  # Agreed interface from CLAUDE.md
        config = self.engine.config
        memory = self.engine.get("memory")
        results, cycles = [], 0
        for block in range(addr // config.block_size, (addr + size - 1) // config.block_size + 1):
            hit = block in self.blocks
            cycles += config.cache_hit_latency + (0 if hit else config.cache_miss_penalty)
            results.append((block, "hit" if hit else "miss"))
            self.blocks.add(block)
        self.accesses.append((addr, is_write, results))
        if is_write:
            memory.write_bytes(addr, data)
            return None, cycles, results
        return memory.read_bytes(addr, size), cycles, results

    def snapshot(self):
        return {"blocks": sorted(self.blocks)}


def build_with_fakes(engine):  # Same components and order as core.pipeline.build_pipeline
    engine.add_component("registers", FakeRegisters(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", FakeCache(engine))
    engine.add_component("pipeline", RegularPipeline(engine))


def ins(index, opcode, dest=None, src1=None, src2=None, immediate=None, raw=""):  # Short Instruction builder
    return Instruction(index=index, opcode=opcode, dest=dest, src1=src1, src2=src2,
                       immediate=immediate, raw=raw or opcode)


def double_bytes(value):  # Memory preload dict {address: byte} for one double at address 0
    return dict(enumerate(struct.pack(">d", value)))


def run(program, latencies=None, **config_values):  # Runs a program to the end; returns the engine
    config_values.setdefault("cache_miss_penalty", 0)  # Timing tests: every access 1 cycle unless asked
    config = Config(**config_values)
    config.latencies.update(latencies or {})
    engine = Engine(config, program, build_with_fakes)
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
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX"] + ["s"] * 10 + ["MEM", "WB"])  # Frozen meanwhile
        self.assertEqual(len(engine.get("cache").accesses), 2)  # Each load calls the cache exactly once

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


if __name__ == "__main__":
    unittest.main()
