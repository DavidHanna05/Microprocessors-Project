# Tests for core/pipeline.py (Member 5). Run: python -m unittest discover -s tests -t .
# Expected tables here follow the rules in core/pipeline.py; they are NOT the Tutorial 2 solutions
# (those tests come once we have the official tables).

import struct  # Builds the 8 bytes of a double for memory checks
import unittest  # Python's built-in test framework

from core.config import Config  # Real config: latencies, cache times
from core.engine import Component, Engine  # Real cycle loop, so Previous/Next/Reset are tested too
from core.instruction import Instruction  # Programs are built by hand (the parser is not merged yet)
from core.memory import Memory  # Member 3's real memory
from core.pipeline import BUBBLE, RegularPipeline, build_pipeline  # The class under test, and the test-only integer placeholder
from core.parser import parse_program  # Member 1's parser: integer and branch tests are written as text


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

    def begin_access(self, addr, size, owner=None, booked_is_hit=False):  # Same as Member 4's Cache.begin_access
        config = self.engine.config
        results, cycles = [], 0
        for block in range(addr // config.block_size, (addr + size - 1) // config.block_size + 1):
            hit = block in self.blocks
            cycles += config.cache_hit_latency + (0 if hit else config.cache_miss_penalty)
            results.append((block, "hit" if hit else "miss"))
            self.blocks.add(block)
        self.accesses.append((addr, results))
        return cycles, results

    def finish_access(self, addr, size):  # Same as Member 4's Cache.finish_access: the bytes at the end of MEM
        return self.engine.get("memory").read_bytes(addr, size)

    def access(self, addr, size, is_write=False, data=None):  # Same as Member 4's Cache.access: begin + finish at once
        cycles, results = self.begin_access(addr, size)
        return self.finish_access(addr, size), cycles, results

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
    return dict(enumerate(struct.pack("<d", value)))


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
        self.assertEqual(stages(engine, 1), ["IF", "ID", "A1", "A2", "MEM", "s", "WB"])  # Younger waits before WB
        self.assertLess(cycle_of(engine, 0, "WB"), cycle_of(engine, 1, "WB"))
        self.assert_one_per_cycle(engine, "WB")

    def test_5b_waw_writes_stay_in_order(self):  # L.D F2 must not write F2 before the older MUL.D F2
        program = [ins(0, "MUL.D", "F2", "F4", "F6"), ins(1, "L.D", "F2", "R1", immediate=0)]
        engine = run(program, {"MUL.D": 3})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "s", "EX", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "WB"), cycle_of(engine, 0, "WB") + 1)

    def test_6_mem_shared_wb_oldest_first(self):  # ADD.D (older) and L.D both reach MEM in 5 and WB in 6
        program = [ins(0, "ADD.D", "F2", "F0", "F4"), ins(1, "L.D", "F6", "R1", immediate=0)]
        engine = run(program, {"ADD.D": 2})
        self.assertEqual(stages(engine, 0), ["IF", "ID", "A1", "A2", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "s", "WB"])  # MEM shared (ADD.D uses no memory)
        self.assert_one_per_cycle(engine, "WB")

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
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX"] + ["s"] * 10 + ["MEM", "WB"])  # Waits in EX behind the miss
        self.assertEqual(len(engine.get("cache").accesses), 2)  # Each load calls the cache exactly once

    def test_store_miss_takes_full_cache_time(self):  # Stores are timed and counted too, then really written
        program = [ins(0, "S.D", None, "R1", "F2", 16)]
        engine = run(program, fp_registers={"F2": 6.0}, cache_hit_latency=1, cache_miss_penalty=10)
        self.assertEqual(stages(engine, 0).count("MEM"), 1 + 10)  # Miss: hit latency + penalty
        self.assertEqual(engine.get("cache").accesses, [(16, [(1, "miss")])])  # One counted access, block 1
        self.assertEqual(engine.get("memory").read_bytes(16, 8), struct.pack("<d", 6.0))  # All 8 bytes written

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
        self.assertEqual(engine.get("memory").read_bytes(16, 8), struct.pack("<d", 10.0))  # All 8 bytes

    def test_load_after_store_miss_reads_the_stored_value(self):  # The load must not read before the store writes
        from core.pipeline import build_pipeline  # Also with Member 4's real cache
        program = [ins(0, "S.D", None, "R0", "F4", 16), ins(1, "L.D", "F8", "R0", immediate=16)]
        for build in (build_with_fakes, build_pipeline):
            with self.subTest(build=build.__name__):
                engine = run(program, build=build, fp_registers={"F4": 6.0}, cache_miss_penalty=10)  # Store misses
                self.assertEqual(engine.get("memory").read_value(16, "L.D"), 6.0)  # Store wrote (memory held 3.0)
                self.assertEqual(engine.get("registers").read("F8")[0], 6.0)  # Load got the stored value, not 3.0

    def test_load_after_store_miss_hits_the_block_the_store_brought(self):  # Real cache: the store's miss
        from core.pipeline import build_pipeline  # brings block 1 in before the load reaches MEM -> hit, 1 MEM cycle
        program = [ins(0, "S.D", None, "R0", "F4", 16), ins(1, "L.D", "F8", "R0", immediate=16)]
        engine = run(program, build=build_pipeline, fp_registers={"F4": 6.0}, cache_miss_penalty=10)
        rows = engine.current()["components"]["pipeline"]["rows"]
        self.assertEqual([tuple(result) for result in rows[1]["cache"]], [(1, "hit")])  # Block 1 is there by then
        self.assertEqual(list(rows[1]["cells"].values()).count("MEM"), 1)  # Only the hit latency in MEM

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

    def test_unsupported_opcode_is_refused(self):  # Only SUPPORTED opcodes run; .S is not required (clarification 9)
        for opcode in ("ADD.S", "SUB.S", "MUL.S", "DIV.S", "L.S", "S.S"):
            with self.subTest(opcode=opcode):
                with self.assertRaises(ValueError) as error:
                    run([ins(0, "ADD.D", "F1", "F2", "F3"), ins(1, opcode, "F1", "F2", "F3")])
                self.assertIn(f"Line 2: {opcode} is not supported", str(error.exception))


class TestEngine(unittest.TestCase):
    def test_9_reset_starts_from_empty_state(self):
        program = [ins(0, "L.D", "F0", "R1", immediate=0), ins(1, "S.D", None, "R1", "F0", 8)]
        config = Config(memory_preload=double_bytes(4.0), cache_miss_penalty=0)
        engine = Engine(config, program, build_with_fakes)
        start_bytes = engine.get("memory").read_bytes(8, 8)  # Default memory: 2.0 at 8-15 (clarification 12)
        engine.run()
        first_table = engine.current()["components"]["pipeline"]["rows"]
        self.assertEqual(engine.get("memory").read_bytes(8, 8), struct.pack("<d", 4.0))  # Store happened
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
    def test_q1_store_waits_after_ex(self):  # Lecture 3 FP figure: S.D does EX, then waits (s) for its value
        program = [ins(0, "ADD.D", "F2", "F4", "F6"), ins(1, "S.D", None, "R0", "F2", 0)]
        engine = run(program, {"ADD.D": 4})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "s", "s", "MEM", "WB"])
        self.assertEqual(cycle_of(engine, 1, "MEM"), 7)  # A4 ends in 6, forwarded into MEM 7. ADD.D is in MEM in 7
        # too, but it does not use memory (relaxed rule), so the store does not wait for it

    def test_q1_lecture_figure(self):  # Full example of the figure: L.D / MUL.D / ADD.D / S.D, latencies 7 and 4
        program = [ins(0, "L.D", "F4", "R2", immediate=0), ins(1, "MUL.D", "F0", "F4", "F6"),
                   ins(2, "ADD.D", "F2", "F0", "F8"), ins(3, "S.D", None, "R2", "F2", 0)]
        engine = run(program, {"MUL.D": 7, "ADD.D": 4})
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s"] + [f"M{i}" for i in range(1, 8)] + ["MEM", "WB"])
        self.assertEqual(stages(engine, 2), ["IF", "s", "ID"] + ["s"] * 6 + ["A1", "A2", "A3", "A4", "MEM", "WB"])
        cells = engine.current()["components"]["pipeline"]["rows"][3]["cells"]
        self.assertEqual([cells[c] for c in range(12, 18)], ["ID", "EX", "s", "s", "MEM", "WB"])
        # S.D waits after EX for ADD.D's A4 (cycle 15), then uses MEM in 16. The textbook figure waits one more
        # cycle so its MEM is not in the same cycle as ADD.D's ("extra hardware could easily handle this case");
        # our relaxed rule assumes that hardware: ADD.D only passes through MEM, it does not use memory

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


def run_text(text, counter=None, **config_values):  # Program text with Member 4's real registers, memory and cache
    config_values.setdefault("cache_miss_penalty", 0)  # Timing tests: every access 1 cycle unless asked
    engine = Engine(Config(**config_values), parse_program(text), build_pipeline)
    if counter is not None:
        engine.get("pipeline").predictor.counter = counter  # Start the 2-bit counter elsewhere than 11
    engine.run()
    return engine


def reg(engine, name):  # Value of a register at the end of the run
    return engine.get("registers").read(name)[0]


def pipeline_of(engine):  # The pipeline's snapshot at the shown cycle
    return engine.current()["components"]["pipeline"]


class TestIntegerOps(unittest.TestCase):  # Integer ALU ops use the same rules as FP ops, with stages EX or EX1..EXn
    def test_addi_forwarded_to_dependent_addi_no_stall(self):  # EX -> EX forwarding
        engine = run_text("ADDI R1, R0, #5\nADDI R2, R1, #3")
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])
        self.assertEqual(reg(engine, "R2"), 8)

    def test_addi_to_load_address_no_stall(self):  # The address is computed in EX, so the base is forwarded there
        engine = run_text("ADDI R1, R0, #8\nL.D F0, 0(R1)")
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])
        self.assertEqual(reg(engine, "F0"), 2.0)  # Address 8 holds 2.0 at startup (clarification 12)

    def test_load_to_load_address_one_stall(self):  # A loaded base register only exists after MEM
        engine = run_text("LD R1, 80(R0)\nL.D F0, 0(R1)", memory_preload={80: 16})  # Bytes 80-87 = 16 (little-endian)
        self.assertEqual(reg(engine, "R1"), 16)
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "EX", "MEM", "WB"])
        self.assertEqual(reg(engine, "F0"), 3.0)  # Address 16 holds 3.0

    def test_longer_integer_latency_uses_ex1_to_exn(self):  # Pipelined like the FP units
        config = Config(cache_miss_penalty=0)
        config.latencies["ADDI"] = 3
        engine = Engine(config, parse_program("ADDI R1, R0, #1\nADDI R2, R1, #1"), build_pipeline)
        engine.run()
        self.assertEqual(stages(engine, 0), ["IF", "ID", "EX1", "EX2", "EX3", "MEM", "WB"])
        self.assertEqual(stages(engine, 1), ["IF", "ID", "s", "s", "EX1", "EX2", "EX3", "MEM", "WB"])  # After EX3

    def test_dsub_and_32_bit_wrap(self):
        engine = run_text("ADDI R1, R0, #10\nADDI R2, R0, #3\nDSUB R3, R2, R1\n"
                          "ADDI R4, R0, #2147483647\nADDI R5, R4, #1")
        self.assertEqual(reg(engine, "R3"), -7)  # 3 - 10
        self.assertEqual(reg(engine, "R5"), -2147483648)  # ADDI keeps 32 bits: the largest int + 1 wraps

    def test_r0_is_never_written_or_waited_for(self):
        engine = run_text("ADDI R0, R0, #5\nADDI R1, R0, #1")
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "WB"])  # No RAW stall on R0
        self.assertEqual((reg(engine, "R0"), reg(engine, "R1")), (0, 1))

    def test_load_store_time_is_only_cache_time_like_tomasulo(self):  # TA's ruling: L.D/S.D latency not added
        for opcode in ("L.D", "S.D", "LD", "SD", "LW", "SW"):
            with self.subTest(opcode=opcode):
                config = Config(cache_hit_latency=2, cache_miss_penalty=3)
                config.latencies[opcode] = 5  # Ignored, as in Tomasulo
                line = f"{opcode} {'F2' if '.' in opcode else 'R2'}, 0(R0)"
                engine = Engine(config, parse_program(line), build_pipeline)
                engine.run()
                self.assertEqual(stages(engine, 0), ["IF", "ID", "EX"] + ["MEM"] * 5 + ["WB"])  # Miss: 2 + 3

    def test_word_store_and_load_move_4_bytes(self):
        engine = run_text("ADDI R1, R0, #-1\nSW R1, 100(R0)\nLW R2, 100(R0)")
        memory = engine.get("memory")
        self.assertEqual(memory.read_bytes(100, 5), bytes([0xFF, 0xFF, 0xFF, 0xFF, 0]))  # Only 4 bytes change
        self.assertEqual(reg(engine, "R2"), -1)  # LW sign-extends


class TestBranches(unittest.TestCase):  # Outcome known at the end of ID; 2-bit counter from Member 4 (starts at 11)
    def test_branch_waits_in_if_for_alu_result(self):  # Tutorial 2 Ex 1 C: "F s D", the value is forwarded into ID
        engine = run_text("ADDI R1, R0, #1\nBNEZ R1, END\nADD.D F2, F4, F4\nEND: ADD.D F6, F4, F4")
        self.assertEqual(stages(engine, 1), ["IF", "s", "ID", "EX", "MEM", "WB"])

    def test_branch_waits_twice_for_a_load(self):  # Loaded value only after MEM
        engine = run_text("LD R1, 0(R0)\nBNEZ R1, END\nADD.D F2, F4, F4\nEND: ADD.D F6, F4, F4")
        self.assertEqual(stages(engine, 1), ["IF", "s", "s", "ID", "EX", "MEM", "WB"])

    def test_correct_prediction_no_flush(self):  # 11 predicts taken; the target is fetched during the branch's ID
        engine = run_text("BEQ R0, R0, END\nADDI R5, R0, #7\nEND: ADDI R6, R0, #9")
        rows = pipeline_of(engine)["rows"]
        self.assertEqual([r["instruction"] for r in rows], ["BEQ R0, R0, END", "ADDI R6, R0, #9"])  # Target fetched, skipped line never
        self.assertFalse(any(r["flushed"] for r in rows))
        self.assertEqual(rows[1]["cells"], {2: "IF", 3: "ID", 4: "EX", 5: "MEM", 6: "WB"})  # No cycle lost
        self.assertEqual((reg(engine, "R5"), reg(engine, "R6")), (0, 9))
        self.assertEqual(pipeline_of(engine)["branches"], ["BEQ R0, R0, END: predicted taken, was taken"])

    def test_wrong_prediction_flushes_and_writes_nothing(self):  # Counter 00 predicts not taken; BEQ R0, R0 is taken
        for wrong in ("S.D F4, 0(R0)", "ADDI R5, R0, #7"):  # A store and an ALU op on the wrong path
            with self.subTest(wrong=wrong):
                engine = run_text(f"BEQ R0, R0, END\n{wrong}\nEND: ADDI R6, R0, #9", counter=0,
                                  fp_registers={"F4": 1.0})
                rows = pipeline_of(engine)["rows"]
                self.assertEqual(rows[1]["cells"], {2: "IF"})  # Fetched during the branch's ID, then removed
                self.assertTrue(rows[1]["flushed"])
                self.assertEqual(rows[2]["cells"], {3: "IF", 4: "ID", 5: "EX", 6: "MEM", 7: "WB"})  # Target next
                self.assertEqual(engine.get("memory").read_bytes(0, 8), struct.pack("<d", 4.0))  # Memory unchanged
                self.assertEqual((reg(engine, "R5"), reg(engine, "R6")), (0, 9))  # Register unchanged
                self.assertEqual(pipeline_of(engine)["branches"],
                                 ["BEQ R0, R0, END: predicted not taken, was taken: mispredicted, 1 flushed"])

    def test_loop_and_predictor_state(self):  # Outcomes T, T, N from 11: only the exit is mispredicted
        engine = run_text("ADDI R1, R0, #3\nLOOP: SUBI R1, R1, #1\nBNEZ R1, LOOP\nADDI R2, R0, #1")
        pipeline = pipeline_of(engine)
        self.assertEqual(reg(engine, "R1"), 0)
        self.assertEqual(reg(engine, "R2"), 1)  # The instruction after the loop runs once
        self.assertEqual(pipeline["branches"][-1],
                         "BNEZ R1, LOOP: predicted taken, was not taken: mispredicted, 1 flushed")  # The fetched SUBI
        self.assertEqual(sum(r["flushed"] for r in pipeline["rows"]), 1)  # Only on the exit
        self.assertEqual(pipeline["predictor"], "10 (weakly taken)")  # 11, 11, 11 -> 10 after the miss
        engine.reset()
        self.assertEqual(pipeline_of(engine)["predictor"], "11 (strongly taken)")  # Reset starts again from 11


class TestTutorial2Exercise1(unittest.TestCase):  # Practice Assignment 2 (Winter 2026), Exercise 1, parts C and D
    # Program below (not in tests/programs: it needs preloaded registers, and Member 1's test runs those files in
    # Tomasulo mode). One instruction after the loop plays the "incorrect instruction". R2 = 0, R3 = 8: two
    # iterations (the tutorial's R3 = R2 + 396 gives 99); the first one is what the tutorial shows. Latencies 1, MEM 1 cycle (no cache in the tutorial). Stage names: F=IF, D=ID, X=EX, M=MEM, W=WB.
    # Derived from the rules row by row (NOT copied from the printed solution):
    # LD: no hazards. DADDI R1: needs the loaded R1 -> 1 stall in ID. SD: waits in IF behind it; its R1 is forwarded
    # into MEM 7. DADDI R2, DSUB: forwarded, no stalls. BNEZ: needs R4 in ID, DSUB's EX ends in 8 -> waits in IF
    # in 8, ID 9 (outcome at the end of 9). Part C (predict not taken): the next line is fetched in 9 and flushed
    # in 10; LD is fetched in 10. Part D (predict taken): LD is fetched in 9, during BNEZ's ID (no cycle lost).
    TEXT = ("LOOP: LD R1, 0(R2)\nDADDI R1, R1, #1\nSD R1, 0(R2)\nDADDI R2, R2, #4\nDSUB R4, R3, R2\n"
            "BNEZ R4, LOOP\nDADDI R5, R5, #1")
    COMMON = {
        0: {1: "IF", 2: "ID", 3: "EX", 4: "MEM", 5: "WB"},
        1: {2: "IF", 3: "ID", 4: "s", 5: "EX", 6: "MEM", 7: "WB"},
        2: {3: "IF", 4: "s", 5: "ID", 6: "EX", 7: "MEM", 8: "WB"},
        3: {5: "IF", 6: "ID", 7: "EX", 8: "MEM", 9: "WB"},
        4: {6: "IF", 7: "ID", 8: "EX", 9: "MEM", 10: "WB"},
        5: {7: "IF", 8: "s", 9: "ID", 10: "EX", 11: "MEM", 12: "WB"},
    }
    NEXT_LD = {10: "IF", 11: "ID", 12: "EX", 13: "MEM", 14: "WB"}
    DERIVED_C = {**COMMON, 6: {9: "IF"}, 7: NEXT_LD}  # Row 6 = the flushed wrong-path instruction
    DERIVED_D = {**COMMON, 6: {9: "IF", 10: "ID", 11: "EX", 12: "MEM", 13: "WB"}}

    PRINTED_C = {**COMMON, 6: {9: "IF", 10: "s", 11: "s", 12: "s", 13: "s"}, 7: NEXT_LD}  # Printed rows, renamed
    PRINTED_D = {**COMMON, 6: {9: "IF", 10: "ID", 11: "EX", 12: "MEM", 13: "WB"}}

    # Every differing cell: (row, cycle, ours, printed). C: the printed table keeps the flushed instruction as
    # "s" until 13; ours removes it (greyed row, no more cells). D: no differences.
    DIFFERENCES_C = [(6, 10, "", "s"), (6, 11, "", "s"), (6, 12, "", "s"), (6, 13, "", "s")]

    def part(self, counter):  # Runs the exercise with the counter at `counter` (0 = predict not taken)
        engine = Engine(Config(cache_miss_penalty=0, int_registers={"R2": 0, "R3": 8}),
                        parse_program(self.TEXT), build_pipeline)
        engine.get("pipeline").predictor.counter = counter
        engine.run()
        return pipeline_of(engine)["rows"]

    @staticmethod
    def differences(rows, printed):
        found = []
        for row in printed:
            ours = rows[row]["cells"]
            for cycle in sorted(set(ours) | set(printed[row])):
                if ours.get(cycle, "") != printed[row].get(cycle, ""):
                    found.append((row, cycle, ours.get(cycle, ""), printed[row].get(cycle, "")))
        return found

    def test_part_c_matches_derived_table(self):
        rows = self.part(counter=0)
        for row, expected in self.DERIVED_C.items():
            self.assertEqual(rows[row]["cells"], expected, f"row {row}")
        self.assertTrue(rows[6]["flushed"])

    def test_part_c_differences_from_printed_solution(self):
        self.assertEqual(self.differences(self.part(counter=0), self.PRINTED_C), self.DIFFERENCES_C)

    def test_part_d_matches_derived_table(self):
        rows = self.part(counter=3)
        for row, expected in self.DERIVED_D.items():
            self.assertEqual(rows[row]["cells"], expected, f"row {row}")
        self.assertFalse(any(r["flushed"] for r in rows[:7]))  # First iteration predicted right: nothing flushed

    def test_part_d_is_exactly_the_printed_solution(self):
        self.assertEqual(self.differences(self.part(counter=3), self.PRINTED_D), [])


class TestStructuralRule(unittest.TestCase):  # MEM: only loads/stores conflict; WB: one write-back per cycle
    def test_fp_and_integer_cannot_write_back_together(self):  # ADD.D and ADDI would both write back in 6
        engine = run_text("ADD.D F2, F2, F4\nADDI R1, R1, #1")
        self.assertEqual(cycle_of(engine, 0, "WB"), 6)
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "s", "WB"])  # Waits once after MEM: WB in 7
        self.assertEqual(cycle_of(engine, 1, "WB"), 7)

    def test_two_fp_writes_in_the_same_cycle_conflict(self):  # Same register file: one write port
        engine = run_text("ADD.D F2, F4, F4\nADD.D F6, F4, F4")  # ADD.D latency 2 (default)
        self.assertEqual(stages(engine, 1), ["IF", "ID", "A1", "A2", "MEM", "WB"])  # One cycle behind: no conflict
        config = Config(cache_miss_penalty=0)
        config.latencies.update({"MUL.D": 3, "ADD.D": 2})
        engine = Engine(config, parse_program("MUL.D F0, F4, F4\nADD.D F2, F4, F4"), build_pipeline)
        engine.run()  # ADD.D would write back in 7, like MUL.D: it waits once after MEM (oldest first)
        self.assertEqual(stages(engine, 1), ["IF", "ID", "A1", "A2", "MEM", "s", "WB"])

    def test_two_memory_accesses_conflict(self):  # A load and a store both really use memory
        engine = run_text("L.D F0, 0(R0)\nS.D F4, 8(R0)", cache_hit_latency=2)
        self.assertEqual(cycle_of(engine, 0, "MEM"), 4)  # L.D uses memory in 4 and 5
        self.assertEqual(cycle_of(engine, 1, "MEM"), 6)  # The store waits after EX until memory is free

    def test_a_stall_stalls_everything_behind_it(self):  # ADDI waits for WB: BNE and the next ADD.D wait too
        engine = run_text("ADDI R1, R0, #0\nADDI R2, R0, #3\nLOOP: ADD.D F2, F2, F4\nADDI R1, R1, #1\n"
                          "BNE R1, R2, LOOP\nADD.D F8, F2, F6")
        rows = pipeline_of(engine)["rows"]
        self.assertEqual(rows[3]["cells"][8], "s")  # ADDI R1 waits after MEM (ADD.D writes back in 8)
        self.assertEqual(rows[4]["cells"][8], "s")  # so BNE stalls in that cycle too
        self.assertEqual(rows[5]["cells"][8], "s")  # and so does the ADD.D fetched behind it
        for cycle in range(1, engine.cycle + 1):  # Whenever someone stalls, every younger one in flight stalls
            stalled = [i for i, r in enumerate(rows) if r["cells"].get(cycle) == "s"]
            if stalled:
                for r in rows[stalled[0] + 1:]:
                    if cycle in r["cells"]:
                        self.assertEqual(r["cells"][cycle], "s", f"cycle {cycle}: {r['instruction']}")

    def test_store_miss_starts_only_after_its_value(self):  # The cache access waits for MUL.D, even on a miss
        engine = run_text("MUL.D F2, F4, F4\nS.D F2, 32(R0)", cache_miss_penalty=10)
        self.assertGreater(cycle_of(engine, 1, "MEM"), cycle_of(engine, 0, "M10"))  # MEM after the last M stage
        self.assertEqual(stages(engine, 1).count("MEM"), 11)  # Then the whole miss (1 + 10)

    def test_stall_in_ex_stalls_everything_behind_it(self):  # Nobody passes an instruction stalled in EX
        engine = run_text("ADDI R5, R0, #1\nSW R5, 104(R0)\nSW R5, 112(R0)\nADDI R1, R0, #100", cache_miss_penalty=10)
        self.assertEqual(stages(engine, 2)[:4], ["IF", "ID", "EX", "s"])  # Waits in EX while the first store misses
        self.assertGreaterEqual(cycle_of(engine, 3, "EX"), cycle_of(engine, 2, "MEM"))  # ADDI enters EX only after it
        self.assertLess(cycle_of(engine, 3, "MEM"), cycle_of(engine, 2, "WB"))  # ADDI uses no memory: it passes
        # through MEM while the store is still using memory (only loads/stores conflict in MEM)
        self.assertEqual(engine.get("registers").read("R1")[0], 100)

    def test_loop_write_back_conflict_every_iteration(self):  # ADD.D / ADDI / BNE, 3 iterations
        engine = run_text("LOOP: ADD.D F2, F2, F4\nADDI R1, R1, #1\nBNE R1, R2, LOOP", int_registers={"R2": 3})
        self.assertEqual(engine.cycle, 19)  # ADDI waits once after MEM for ADD.D's write-back, and that stall
        # stalls everything behind it too (BNE in ID, the next ADD.D in IF): one cycle per iteration
        self.assertEqual(stages(engine, 1), ["IF", "ID", "EX", "MEM", "s", "WB"])


class TestTutorial2Exercise2WithIntegerOps(unittest.TestCase):  # Exercise 2 with real integer ops for the "..."
    # Each "..." is a DADDI on its own register (no dependency), so they use EX, MEM and WB like in the printed
    # table. Rule: MEM conflicts only between loads/stores; only ONE write-back per cycle (integer or FP).
    # Derived: every instruction moves normally; only the write-back waits. ADD.D's WB would be 11, the same
    # cycle as MUL.D's -> it waits once after MEM (s 11, WB 12). DADDI R7 and R8 write back in 9 and 10 (free).
    # L.D must write F2 after ADD.D (WAW, WB 12) -> it waits in ID in 9, EX 10, then ADD.D's stall in 11
    # stalls it too (s 11), MEM 12, WB 13.
    TEXT = ("MUL.D F0, F4, F6\nDADDI R5, R5, #1\nDADDI R6, R6, #1\nADD.D F2, F4, F6\n"
            "DADDI R7, R7, #1\nDADDI R8, R8, #1\nL.D F2, 0(R2)")
    DERIVED = {
        0: {1: "IF", 2: "ID", 3: "M1", 4: "M2", 5: "M3", 6: "M4", 7: "M5", 8: "M6", 9: "M7", 10: "MEM", 11: "WB"},
        1: {2: "IF", 3: "ID", 4: "EX", 5: "MEM", 6: "WB"},
        2: {3: "IF", 4: "ID", 5: "EX", 6: "MEM", 7: "WB"},
        3: {4: "IF", 5: "ID", 6: "A1", 7: "A2", 8: "A3", 9: "A4", 10: "MEM", 11: "s", 12: "WB"},
        4: {5: "IF", 6: "ID", 7: "EX", 8: "MEM", 9: "WB"},
        5: {6: "IF", 7: "ID", 8: "EX", 9: "MEM", 10: "WB"},
        6: {7: "IF", 8: "ID", 9: "s", 10: "EX", 11: "s", 12: "MEM", 13: "WB"},
    }

    def test_simulator_matches_derived_table(self):
        config = Config(cache_miss_penalty=0)
        config.latencies.update({"MUL.D": 7, "ADD.D": 4})
        engine = Engine(config, parse_program(self.TEXT), build_pipeline)
        engine.run()
        rows = pipeline_of(engine)["rows"]
        for row, expected in self.DERIVED.items():
            self.assertEqual(rows[row]["cells"], expected, f"row {row}")


class TestTutorial2Exercise2(unittest.TestCase):  # Practice Assignment 2 (Winter 2026), Exercise 2
    # Program in the tutorial: MUL.D F0,F4,F6 / ... / ... / ADD.D F2,F4,F6 / ... / ... / L.D F2,0(R2)
    # The four "..." lines are integer instructions. Regular mode does not run them (TA's ruling), so here they
    # are BUBBLE placeholders: each takes one IF and one ID cycle and nothing else (test only, see core/pipeline.py).
    # Latencies from the exercise: MUL.D 7, ADD.D 4. The tutorial has no cache, so MEM takes 1 cycle.
    # The printed solution says "cycle 10 is ok since only one of them is trying to use the memory" (only L.D
    # does) "but cycle 11 is a problem" (three writes to the FP register file). That is our relaxed rule: MEM
    # conflicts only between loads/stores, WB conflicts only on the same register file, oldest first.

    PROGRAM = [ins(0, "MUL.D", "F0", "F4", "F6"),  # MUL.D F0,F4,F6
               ins(1, BUBBLE),  # ... (integer)
               ins(2, BUBBLE),  # ... (integer)
               ins(3, "ADD.D", "F2", "F4", "F6"),  # ADD.D F2,F4,F6
               ins(4, BUBBLE),  # ... (integer)
               ins(5, BUBBLE),  # ... (integer)
               ins(6, "L.D", "F2", "R2", immediate=0)]  # L.D F2,0(R2)

    # Derived by hand from the team rules, row by row (NOT copied from the printed solution):
    # MUL.D: no hazards, M1..M7, MEM 10, WB 11.
    # ADD.D: fetched at 4; A1..A4 in 6-9, MEM 10. Its WB would be 11, the same cycle as MUL.D's (one write-back
    #        per cycle) -> it waits once after MEM (s 11) and writes back in 12.
    # Placeholders: each only takes an IF and an ID cycle.
    # L.D: writes F2 like ADD.D, so its WB must come after ADD.D's WB (12) -> waits in ID in 9, EX 10; ADD.D's
    #      stall in 11 stalls it too (s), then MEM 12, WB 13.
    DERIVED = {
        0: {1: "IF", 2: "ID", 3: "M1", 4: "M2", 5: "M3", 6: "M4", 7: "M5", 8: "M6", 9: "M7", 10: "MEM", 11: "WB"},
        1: {2: "IF", 3: "ID"},
        2: {3: "IF", 4: "ID"},
        3: {4: "IF", 5: "ID", 6: "A1", 7: "A2", 8: "A3", 9: "A4", 10: "MEM", 11: "s", 12: "WB"},
        4: {5: "IF", 6: "ID"},
        5: {6: "IF", 7: "ID"},
        6: {7: "IF", 8: "ID", 9: "s", 10: "EX", 11: "s", 12: "MEM", 13: "WB"},
    }

    # The printed solution's rows for the three real instructions (the placeholders are not in its timing list)
    PRINTED = {
        0: {1: "IF", 2: "ID", 3: "M1", 4: "M2", 5: "M3", 6: "M4", 7: "M5", 8: "M6", 9: "M7", 10: "MEM", 11: "WB"},
        3: {4: "IF", 5: "ID", 6: "A1", 7: "A2", 8: "A3", 9: "A4", 10: "MEM", 11: "WB"},
        6: {7: "IF", 8: "ID", 9: "EX", 10: "MEM", 11: "WB"},
    }

    # Every cell where our table differs from the printed one: (row, cycle, ours, printed); "" = empty.
    # ADD.D's differences come from the write-back conflict at cycle 11, the one the solution itself points
    # out (ours waits one cycle after MEM, oldest first). L.D's come from its WAW wait (it must write F2 after
    # ADD.D). MUL.D is identical.
    DIFFERENCES = [
        (3, 11, "s", "WB"), (3, 12, "WB", ""),
        (6, 9, "s", "EX"), (6, 10, "EX", "MEM"), (6, 11, "s", "WB"), (6, 12, "MEM", ""), (6, 13, "WB", ""),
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
