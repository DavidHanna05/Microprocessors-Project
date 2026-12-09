# Regular pipeline mode: the in-order IF ID EX MEM WB pipeline with full forwarding (Tutorial 2 style).
# Owner: Member 5

import math 

from core.engine import Component, Engine  # Base class of every part, and the cycle loop with snapshots
from core.instruction import OpType  # Category of each instruction

SUPPORTED = ("ADD.D", "SUB.D", "MUL.D", "DIV.D", "L.D", "S.D")  # Opcodes the regular pipeline runs
UNIT_LETTER = {OpType.FP_ADD: "A", OpType.FP_MUL: "M", OpType.FP_DIV: "D"}  # Stage names A1.., M1.., D1..
STALL = "s"  # What a stalled cell shows (Tutorial 2 style)
DOUBLE_SIZE = 8  # L.D and S.D move 8 bytes
BUBBLE = "BUBBLE"  # TEST ONLY: placeholder for an integer slot. Takes one IF and one ID cycle, then leaves.


def compute_fp(opcode, x, y):  # Result of one FP operation
    if opcode == "ADD.D":
        return x + y  # Addition
    if opcode == "SUB.D":
        return x - y  # Subtraction
    if opcode == "MUL.D":
        return x * y  # Multiplication
    if y == 0:  # DIV.D by zero: Python would crash, gives a special value instead  (infinty or not a number)
        if x == 0 or math.isnan(x):
            return math.nan  # 0 / 0 has no answer
        return math.copysign(math.inf, x) * math.copysign(1.0, y)  # +inf or -inf, sign from both operands
    return x / y  # Division


class Row:  # One instruction of the program as it flows through the pipeline (what is known about one instruction)
    def __init__(self, number, instruction):
        self.number = number  # Position in program order (0 = oldest)
        self.instruction = instruction  # The parsed Instruction
        self.place = "IF"  # Where it is now
        self.plan = {}  # step -> stage name, fixed when it leaves ID
        self.exec_start = None  # Step of its first execute stage
        self.mem_end = None  # Last MEM step (a cache miss makes it later)
        self.write_step = None  # Step of its WB: the register is written then
        self.cache_cycles = None  # Cycles of its cache access (set on its first try to leave ID)
        self.ready_step = None  # Step at whose end its result can be forwarded (None for stores)
        self.value = None  # Result: FP result, loaded value, or value stored
        self.address = None  # Effective address (loads and stores)
        self.cache_result = None  # "hit"/"miss"
        self.cells = {}  # cycle -> IF, ID, A1, MEM, s, ... (what the GUI shows in the table)


class RegularPipeline(Component):  # what is known about the whole pipeline
    def __init__(self, engine, allow_bubbles=False):  # allow_bubbles: tests only, see BUBBLE
        super().__init__(engine)  # Stores self.engine
        for instruction in engine.program:  # Refuse anything this mode does not run
            if instruction.opcode not in SUPPORTED and not (allow_bubbles and instruction.opcode == BUBBLE):
                raise ValueError(f"Line {instruction.index + 1}: {instruction.opcode} is not supported in "
                                 f"regular pipeline mode (only {', '.join(SUPPORTED)})")
        self.rows = []  # Fetched instructions, in program order
        self.pc = 0  # Index of the next instruction to fetch
        self.step = 0  # Steps the pipeline has moved
        self.mem_taken = set()  # Steps already reserved for MEM (a cache miss reserves all its cycles)
        self.last_memory_end = 0  # Last MEM step of the newest load/store (they use memory in order)

    # ---------- one cycle ----------
    def execute(self, cycle):  # Everything happens here, oldest instruction first
        self.step += 1  # The pipeline moves one step this cycle
        for row in self.rows:  # Oldest first, so the oldest wins every conflict
            if row.place == "PLANNED":
                self._follow_plan(row, cycle)  # Already left ID: do the stage its plan says
            elif row.place == "ID" and row.instruction.opcode == BUBBLE:
                row.place = "DONE"  # Placeholder: no hazards, no stages, only its ID cycle
            elif row.place == "ID":
                if self._try_leave_id(row):  # Hazards cleared: plan made, start its first execute stage
                    self._follow_plan(row, cycle)
                else:
                    row.cells[cycle] = STALL  # Waits in ID
            elif row.place == "IF":
                if self._id_is_free():  # The instruction ahead left ID (it was handled first)
                    row.place = "ID"
                    row.cells[cycle] = "ID"  # Decode
                else:
                    row.cells[cycle] = STALL  # Waits in IF behind a stalled ID
        if self.pc < len(self.engine.program) and not any(r.place == "IF" for r in self.rows):
            row = Row(len(self.rows), self.engine.program[self.pc])  # Fetch the next instruction
            row.cells[cycle] = "IF"
            self.rows.append(row)
            self.pc += 1  # One fetch per cycle

    def _id_is_free(self):  # True if no instruction is in ID right now
        return not any(r.place == "ID" for r in self.rows)

    # ---------- hazard detection in ID ----------
    def _try_leave_id(self, row):  # Starts execution this step if every hazard check passes
        instruction = row.instruction
        is_memory = instruction.op_type in (OpType.LOAD, OpType.STORE)  # L.D or S.D
        if is_memory:
            self._prepare_memory(row)  # Address and cache time, counted once even if the instruction waits here
        start = self.step  # First execute stage would be this step
        latency = self.engine.config.latency_of(instruction.opcode)  # Number of execute stages
        mem = start + latency  # MEM right after the last execute stage
        mem_end = mem + row.cache_cycles - 1 if is_memory else mem  # A cache miss keeps MEM busy for all its cycles
        if instruction.op_type == OpType.STORE:  # A store never waits in ID (Lecture 3 FP timing figure):
            mem = self._first_store_mem(row, mem)  # it does EX now and waits after EX (s) until it may use MEM
            mem_end = mem + row.cache_cycles - 1
            needs = []  # Its value is already checked by _first_store_mem
        elif is_memory:  # L.D only needs its base register, and R registers never change in this mode
            needs = []
        else:  # FP op needs both operands at its first execute stage
            needs = [(instruction.src1, start), (instruction.src2, start)]
        for reg, needed_step in needs:  # 1. Data hazards (RAW) with full forwarding
            producer = self._producer(row, reg)
            if producer is not None and producer.ready_step >= needed_step:
                return False  # Value not produced yet: stall
        if any(step in self.mem_taken for step in range(mem, mem_end + 1)):  # 2. Structural: MEM busy
            return False
        if is_memory and mem <= self.last_memory_end:  # Loads/stores use memory in program order
            return False
        older_writer = self._producer(row, instruction.dest) if instruction.dest else None
        if older_writer is not None and mem_end + 1 <= older_writer.write_step:  # WAW: write after the older write
            return False
        self._make_plan(row, start, latency, mem, mem_end)  # All clear: fix the plan
        return True

    def _first_store_mem(self, row, mem):  # Earliest MEM step for a store, at or after `mem`
        producer = self._producer(row, row.instruction.src2)  # Instruction that makes the stored value (or None)
        while True:
            mem_end = mem + row.cache_cycles - 1  # Last MEM step: the value is written then
            value_ready = producer is None or producer.ready_step < mem_end  # Forwarded in time for the write
            mem_free = not any(step in self.mem_taken for step in range(mem, mem_end + 1))  # One in MEM at a time
            in_order = mem > self.last_memory_end  # After older loads/stores
            if value_ready and mem_free and in_order:
                return mem
            mem += 1  # One more s after EX

    def _producer(self, row, reg):  # Newest older instruction that writes reg (None: value is in the register file)
        for older in reversed(self.rows[:row.number]):
            if older.instruction.dest == reg:
                return older
        return None

    def _make_plan(self, row, start, latency, mem, mem_end):  # Writes down the stage of every remaining step
        op_type = row.instruction.op_type
        if op_type in UNIT_LETTER:  # FP unit: A1..An, M1..Mn or D1..Dn
            names = [f"{UNIT_LETTER[op_type]}{i}" for i in range(1, latency + 1)]
        elif latency == 1:
            names = ["EX"]  # Usual address calculation
        else:
            names = [f"EX{i}" for i in range(1, latency + 1)]  # User chose a longer address calculation
        for offset, name in enumerate(names):
            row.plan[start + offset] = name  # One execute stage per step
        for step in range(start + latency, mem):
            row.plan[step] = STALL  # Only stores: waiting after EX for their value or for MEM
        for step in range(mem, mem_end + 1):
            row.plan[step] = "MEM"  # A cache miss keeps MEM busy for hit latency + penalty steps
            self.mem_taken.add(step)  # Nobody else may use MEM in those steps
        row.plan[mem_end + 1] = "WB"
        row.exec_start = start
        row.mem_end = mem_end
        row.write_step = mem_end + 1  # The register is written in this step
        if op_type == OpType.LOAD:
            row.ready_step = mem_end  # Loaded value is forwarded after MEM
            self.last_memory_end = mem_end
        elif op_type == OpType.STORE:
            self.last_memory_end = mem_end  # A store produces no register value
        else:
            row.ready_step = mem - 1  # FP result is forwarded after the last FP stage
        row.place = "PLANNED"

    def _prepare_memory(self, row):  # Once per load/store: effective address, then the counted cache access
        if row.cache_cycles is not None:
            return  # Already done on an earlier try (the instruction was waiting in ID)
        instruction = row.instruction
        row.address = (instruction.immediate or 0) + self._read_register(instruction.src1)  # offset + base
        if instruction.op_type == OpType.LOAD:
            _, row.cache_cycles, row.cache_result = self._cache_load(row)  # Time only: the value is read at the end of MEM
        else:  # Store: timed and counted now, its bytes are written at the end of MEM
            _, row.cache_cycles, row.cache_result = self.engine.get("cache").access(row.address, DOUBLE_SIZE, False)

    # ---------- doing the work of each stage ----------
    def _follow_plan(self, row, cycle):  # Shows the planned stage and does its work
        stage = row.plan[self.step]
        row.cells[cycle] = stage
        instruction = row.instruction
        if self.step == row.exec_start and instruction.op_type in UNIT_LETTER:  # FP op: operands were forwarded in time
            x = self._operand(row, instruction.src1)
            y = self._operand(row, instruction.src2)
            row.value = compute_fp(instruction.opcode, x, y)
        elif self.step == row.mem_end and instruction.op_type == OpType.LOAD:  # Last MEM step: read the value now,
            row.value = self.engine.get("memory").read_value(row.address, "L.D")  # after older stores wrote (write-through)
        elif self.step == row.mem_end and instruction.op_type == OpType.STORE:  # Last MEM step: the store is written
            row.value = self._operand(row, instruction.src2)  # Store value (forwarded into MEM)
            self._cache_store(row)
        elif stage == "WB":
            if instruction.dest is not None:
                self.engine.get("registers").write(instruction.dest, row.value)  # Write the register file
            row.place = "DONE"

    def _operand(self, row, reg):  # Value of a source register: forwarded from an older instruction, or read
        producer = self._producer(row, reg)
        if producer is None:
            return self._read_register(reg)  # Nobody older writes it: register file
        assert producer.value is not None, f"{reg} used before it was produced"  # Would be a scheduling bug
        return producer.value  # Forwarding

    # ---------- adapters to other members' parts (only these lines change if their interface changes) ----------
    def _read_register(self, reg):  # registers.read(reg) -> (value, qi), as agreed in CLAUDE.md
        value, _qi = self.engine.get("registers").read(reg)
        return value

    def _cache_load(self, row):  # cache.access(addr, size, is_write, data) -> (data, cache_cycles, results)
        data, cache_cycles, results = self.engine.get("cache").access(row.address, DOUBLE_SIZE, False)
        return self.engine.get("memory").bytes_to_value(data, "L.D"), cache_cycles, results  # 8 bytes -> double

    def _cache_store(self, row):  # Member 4's cache: the real write, at the end of MEM (access() was counted before)
        data = self.engine.get("memory").value_to_bytes(row.value, "S.D")  # double -> 8 bytes (IEEE 754)
        self.engine.get("cache").write(row.address, data)  # Cache and memory both change (write-through)

    # ---------- engine hooks ----------
    def is_idle(self):  # Finished when everything was fetched and written back
        return (self.pc >= len(self.engine.program)
                and all(row.place == "DONE" for row in self.rows))

    def snapshot(self):  # Stage table for the pipeline window: one row per instruction, cycle -> cell
        return {
            "rows": [{"instruction": str(row.instruction),  # Text shown at the start of the row
                      "cells": dict(row.cells),  # cycle -> "IF", "ID", "A1", "MEM", "s", ...
                      "cache": row.cache_result}  # Hit/miss of a load/store (None for FP ops)
                     for row in self.rows],
            "stalls": sum(cell == STALL for row in self.rows for cell in row.cells.values()),  # Total s cells
            "program": [str(instruction) for instruction in self.engine.program],  # Every instruction, so the
        }                                                   # table lists them all from cycle 0 (not yet fetched = empty)


def build_pipeline(engine):  # Registers the components of regular mode (same names as in Tomasulo mode)
    # TODO(Member 4): RegisterFiles and Cache are still stubs; this works once they are merged.
    from core.registers import RegisterFiles  # Imported here so this file loads before they exist
    from core.cache import Cache
    from core.memory import Memory
    engine.add_component("registers", RegisterFiles(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", Cache(engine))
    engine.add_component("pipeline", RegularPipeline(engine))  # Last: it uses the three above


def make_pipeline_engine(config, program):  # The GUI calls this when the user picks regular mode
    return Engine(config, program, build_pipeline)  # Engine gives Previous/Next/Run/Reset and snapshots
