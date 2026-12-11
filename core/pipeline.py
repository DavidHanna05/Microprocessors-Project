# Regular pipeline mode: the in-order IF ID EX MEM WB pipeline with full forwarding (Tutorial 2 style).
# Owner: Member 5

import math 

from core.branch import TwoBitPredictor  # Member 4's 2-bit counter (starts at 11 = strongly taken)
from core.engine import Component, Engine  # Base class of every part, and the cycle loop with snapshots
from core.instruction import INT_REGISTER_OPS, INT_RESULT_BITS, OpType, wrap_int  # Categories, integer widths

SUPPORTED = ("ADD.D", "SUB.D", "MUL.D", "DIV.D",  # FP ops (double precision only, clarification 9)
             "ADDI", "SUBI", "DADDI", "DSUBI", "DSUB",  # Integer ALU ops
             "L.D", "LD", "LW", "S.D", "SD", "SW",  # Loads and stores
             "BEQ", "BNE", "BEQZ", "BNEZ")  # Branches
BRANCHES = ("BEQ", "BNE", "BEQZ", "BNEZ")  # Checked by opcode, so the test-only BUBBLE needs no category
UNIT_LETTER = {OpType.FP_ADD: "A", OpType.FP_MUL: "M", OpType.FP_DIV: "D"}  # Stage names A1.., M1.., D1..
STALL = "s"  # What a stalled cell shows (Tutorial 2 style)
BUBBLE = "BUBBLE"  # TEST ONLY: placeholder for an integer slot. Takes one IF and one ID cycle, then leaves.
ADDRESS_CYCLES = 1  # EX of a load/store = the address add. Its memory time is only the cache time, as in Tomasulo
# (TA's ruling): the configured LW/LD/L.D/SW/SD/S.D latency is not used in either mode.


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


def compute_int(opcode, x, y):  # Result of one integer ALU op; y is the immediate, or the second register (DSUB)
    result = x + y if opcode in ("ADDI", "DADDI") else x - y  # Add, or subtract (SUBI, DSUBI, DSUB)
    return wrap_int(result, INT_RESULT_BITS[opcode])  # ADDI/SUBI keep 32 bits, the D... ops keep 64


def branch_taken(opcode, x, y):  # Outcome of a branch: True = taken (y is 0 for BEQZ/BNEZ)
    return x == y if opcode in ("BEQ", "BEQZ") else x != y


class Row:  # One instruction of the program as it flows through the pipeline (what is known about one instruction)
    def __init__(self, number, instruction):
        self.number = number  # Position in program order (0 = oldest)
        self.instruction = instruction  # The parsed Instruction
        self.place = "IF"  # Where it is now
        self.plan = {}  # step -> stage name, fixed when it leaves ID
        self.exec_start = None  # Step of its first execute stage
        self.mem_start = None  # First MEM step
        self.mem_end = None  # Last MEM step (a cache miss makes it later)
        self.write_step = None  # Step of its WB: the register is written then
        self.cache_cycles = None  # Cycles of its cache access (set on its first try to leave ID)
        self.ready_step = None  # Step at whose end its result can be forwarded (None for stores)
        self.value = None  # Result: FP result, loaded value, or value stored
        self.address = None  # Effective address (loads and stores)
        self.cache_result = None  # "hit"/"miss"
        self.predicted = None  # Branches: prediction made in ID (True = taken)
        self.taken = None  # Branches: real outcome, computed in ID
        self.resolved = False  # Branches: True once the outcome was compared with the prediction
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
        self.mem_taken = set()  # Steps in which a load/store uses memory (a cache miss reserves all its cycles)
        self.wb_taken = set()  # Steps in which some instruction writes back (only one write-back per cycle)
        self.last_memory_end = 0  # Last MEM step of the newest load/store (they use memory in order)
        self.predictor = TwoBitPredictor()  # One 2-bit counter (tests have one branch, clarification 7)
        self.branch_log = []  # One line per resolved branch, for the window

    # ---------- one cycle ----------
    def execute(self, cycle):  # Everything happens here, oldest instruction first
        self.step += 1  # The pipeline moves one step this cycle
        for row in self.rows:  # Oldest first, so the oldest wins every conflict
            if row.place == "PLANNED":
                self._follow_plan(row, cycle)  # Already left ID: do the stage its plan says
            elif row.place == "ID" and row.instruction.opcode == BUBBLE:
                row.place = "DONE"  # Placeholder: no hazards, no stages, only its ID cycle
            elif row.place == "ID":
                if row.instruction.opcode in BRANCHES and not row.resolved:
                    self._resolve_branch(row)  # Its outcome was known at the end of its ID cycle: act on it now
                if self._try_leave_id(row):  # Hazards cleared: plan made, start its first execute stage
                    self._follow_plan(row, cycle)
                else:
                    row.cells[cycle] = STALL  # Waits in ID
            elif row.place == "IF":
                if (self._id_is_free() and self._may_decode(row)  # The instruction ahead left ID (handled first)
                        and self.step not in self._frozen_steps(row)):  # and no older instruction stalls now
                    row.place = "ID"
                    row.cells[cycle] = "ID"  # Decode
                    if row.instruction.opcode in BRANCHES:
                        self._decode_branch(row)  # Outcome and prediction; the prediction picks what is fetched next
                else:
                    row.cells[cycle] = STALL  # Waits in IF: ID busy, a branch waiting for its operands, or a stall ahead
        someone_stalls = any(r.cells.get(cycle) == STALL for r in self.rows)  # A stall stalls the fetch too
        if self.pc < len(self.engine.program) and not any(r.place == "IF" for r in self.rows) and not someone_stalls:
            row = Row(len(self.rows), self.engine.program[self.pc])  # Fetch the next instruction
            row.cells[cycle] = "IF"
            self.rows.append(row)
            self.pc += 1  # One fetch per cycle

    def _id_is_free(self):  # True if no instruction is in ID right now
        return not any(r.place == "ID" for r in self.rows)

    # ---------- branches: outcome known at the end of ID (Tutorial 2 Exercise 1 C/D) ----------
    def _may_decode(self, row):  # A branch compares its registers in ID, so it enters ID only when they can be
        if row.instruction.opcode not in BRANCHES:  # forwarded into that cycle (Exercise 1 C: BNEZ "F s D")
            return True
        return all(self._ready_before(self._producer(row, reg), self.step) for reg in row.instruction.sources)

    def _decode_branch(self, row):  # Its ID cycle: compute the outcome, predict, and choose the next fetch
        instruction = row.instruction
        x = self._operand(row, instruction.src1)  # First compared register (forwarded if needed)
        y = 0 if instruction.src2 is None else self._operand(row, instruction.src2)  # BEQZ/BNEZ compare with 0
        row.taken = branch_taken(instruction.opcode, x, y)  # Real outcome, known at the end of this cycle
        row.predicted = self.predictor.predict()  # Member 4's 2-bit counter decides what is fetched meanwhile
        if row.predicted:  # A branch target buffer gives the target address in IF (Tutorial 2 Exercise 1 D),
            self.pc = instruction.target_index  # so the target is fetched in this same cycle: no penalty if right
        # Predicted not taken: pc already points to the next instruction, fetched in this cycle

    def _resolve_branch(self, row):  # The step after its ID: compare outcome and prediction, flush if wrong
        instruction = row.instruction
        row.resolved = True
        self.predictor.update(row.taken)  # The counter learns the real outcome (Lecture 3 state diagram)
        correct = row.taken == row.predicted
        flushed = 0  # Wrong-path instructions removed
        if not correct:  # Wrong path fetched: only IF can hold it (in order, and the branch is still in ID)
            for younger in self.rows[row.number + 1:]:
                younger.place = "FLUSHED"  # Never decoded, so it never writes a register or memory
                flushed += 1
            self.pc = instruction.target_index if row.taken else instruction.index + 1  # Correct next instruction
        self.branch_log.append(f"{instruction}: predicted {'taken' if row.predicted else 'not taken'}, "
                               f"was {'taken' if row.taken else 'not taken'}"
                               + ("" if correct else f": mispredicted, {flushed} flushed"))

    # ---------- hazard detection in ID ----------
    def _try_leave_id(self, row):  # Starts execution this step if every hazard check passes
        instruction = row.instruction
        is_memory = instruction.op_type in (OpType.LOAD, OpType.STORE)  # Loads and stores
        start = self.step  # First execute stage would be this step
        frozen = self._frozen_steps(row)  # Steps in which an older instruction stalls: this one stalls too
        if start in frozen:
            return False  # A stall stalls everything behind it: wait in ID
        ahead = self._ahead_in_line(row)  # Older instruction in the same (integer) EX line, or None
        if ahead is not None and start < ahead.mem_start:  # It is still in EX (or stalled there):
            return False  # EX is busy, so this one stalls in ID
        if is_memory:
            if not self._ready_before(self._producer(row, instruction.src1), start):
                return False  # Base register not produced yet (e.g. LD R1 then L.D 0(R1)): stall
            self._prepare_memory(row)  # Address and cache time, counted once even if the instruction waits here
        elif instruction.op_type != OpType.BRANCH:  # FP or integer op needs its operands at its first execute stage
            for reg in instruction.sources:  # 1. Data hazards (RAW) with full forwarding
                if not self._ready_before(self._producer(row, reg), start):
                    return False  # Value not produced yet: stall
        latency = ADDRESS_CYCLES if is_memory else self.engine.config.latency_of(instruction.opcode)  # Execute stages
        older_writer = self._producer(row, instruction.dest) if instruction.dest else None

        plan = {}  # step -> stage, built step by step
        step = start
        for name in self._stage_names(instruction.op_type, latency):  # Execute stages, one per step
            while step in frozen:  # An older instruction stalls in this step: so does this one
                plan[step] = STALL
                step += 1
            plan[step] = name
            step += 1
        last_execute = step - 1  # Its result can be forwarded after this step (FP and integer ops)
        mem = step  # 2. Structural hazards: first step it may enter MEM
        store_value_from = self._producer(row, instruction.src2) if instruction.op_type == OpType.STORE else None
        while True:
            if mem in frozen:  # Frozen by an older stall
                mem += 1
                continue
            if is_memory:  # Only loads/stores really use memory; other instructions just pass through MEM
                mem_end = mem + row.cache_cycles - 1  # A cache miss keeps memory busy for all its cycles
                if (mem <= self.last_memory_end  # Loads/stores use memory one at a time, in program order
                        or any(s in self.mem_taken for s in range(mem, mem_end + 1))
                        or not self._ready_before(store_value_from, mem)):  # A store needs its value first
                    mem += 1  # Wait in EX (s)
                    continue
            break
        mem_end = mem + row.cache_cycles - 1 if is_memory else mem
        for s in range(step, mem):
            plan[s] = STALL  # Waiting in EX
        for s in range(mem, mem_end + 1):
            plan[s] = "MEM"  # A cache miss keeps MEM busy for hit latency + penalty steps
        if older_writer is not None and mem_end + 1 <= older_writer.write_step:  # WAW: write after the older write
            return False  # (team answer Q5: stall in ID)
        write_step = mem_end + 1  # WB right after MEM, unless
        writes = self._written_file(instruction) is not None  # (stores and branches write no register)
        while write_step in frozen or (writes and write_step in self.wb_taken):  # an older one stalls, or already
            write_step += 1  # writes back in that step (one write-back per cycle): wait after MEM (s)
        for s in range(mem_end + 1, write_step):
            plan[s] = STALL
        plan[write_step] = "WB"
        self._make_plan(row, plan, start, last_execute, mem, mem_end, write_step)  # All clear: fix the plan
        return True

    def _frozen_steps(self, row):  # Steps in which an older instruction shows a stall (s) in its plan
        return {step for older in self.rows[:row.number] if older.place != "FLUSHED"
                for step, stage in older.plan.items() if stage == STALL}

    @staticmethod
    def _stage_names(op_type, latency):  # Names of the execute stages, e.g. A1 A2 / M1..M10 / EX / EX1 EX2
        if op_type in UNIT_LETTER:  # FP unit: A1..An, M1..Mn or D1..Dn
            return [f"{UNIT_LETTER[op_type]}{i}" for i in range(1, latency + 1)]
        if latency == 1:
            return ["EX"]  # Integer op, branch or address calculation with the usual latency 1
        return [f"EX{i}" for i in range(1, latency + 1)]  # User chose a longer latency

    def _ahead_in_line(self, row):  # Newest older instruction that also uses the integer EX unit (not an FP unit)
        if row.instruction.op_type in UNIT_LETTER:  # FP ops have their own pipelined units: nobody blocks them in EX
            return None
        for older in reversed(self.rows[:row.number]):
            if (older.place != "FLUSHED" and older.mem_start is not None
                    and older.instruction.op_type not in UNIT_LETTER):
                return older
        return None

    @staticmethod
    def _written_file(instruction):  # Register file written in WB: "R", "F", or None
        dest = instruction.dest
        if dest is None or dest == "R0":  # Stores and branches write nothing; writes to R0 are ignored
            return None
        return dest[0]  # "R1" -> "R", "F2" -> "F"

    def _producer(self, row, reg):  # Newest older instruction that writes reg (None: value is in the register file)
        if reg is None or reg == "R0":  # R0 is always 0: nothing to wait for
            return None
        for older in reversed(self.rows[:row.number]):
            if older.place != "FLUSHED" and older.instruction.dest == reg:  # Flushed rows never write
                return older
        return None

    @staticmethod
    def _ready_before(producer, step):  # True if the producer's value can be forwarded to `step`
        if producer is None:
            return True  # Value is in the register file
        return producer.ready_step is not None and producer.ready_step < step  # None: not even planned yet

    def _make_plan(self, row, plan, start, last_execute, mem, mem_end, write_step):  # Fixes the plan of every step
        op_type = row.instruction.op_type
        row.plan.update(plan)
        if op_type in (OpType.LOAD, OpType.STORE):
            for step in range(mem, mem_end + 1):
                self.mem_taken.add(step)  # No other load/store may use memory in those steps
            self.last_memory_end = mem_end
        row.exec_start = start
        row.mem_start = mem
        row.mem_end = mem_end
        row.write_step = write_step  # The register is written in this step
        if self._written_file(row.instruction) is not None:  # Writes a register (not a store or branch)
            self.wb_taken.add(row.write_step)  # No other instruction may write back in this step
        if op_type == OpType.LOAD:
            row.ready_step = mem_end  # Loaded value is forwarded after MEM
        elif op_type != OpType.STORE:  # A store produces no register value
            row.ready_step = last_execute  # FP or integer result is forwarded after the last execute stage
        row.place = "PLANNED"

    def _prepare_memory(self, row):  # Once per load/store: effective address, then the counted cache access
        if row.cache_cycles is not None:
            return  # Already done on an earlier try (the instruction was waiting in ID)
        instruction = row.instruction
        row.address = (instruction.immediate or 0) + self._operand(row, instruction.src1)  # offset + base (forwarded)
        # Timed and counted now; a load reads its value and a store writes its bytes at the end of MEM
        row.cache_cycles, row.cache_result = self._cache_time(row)

    # ---------- doing the work of each stage ----------
    def _follow_plan(self, row, cycle):  # Shows the planned stage and does its work
        stage = row.plan[self.step]
        row.cells[cycle] = stage
        instruction = row.instruction
        if self.step == row.exec_start and instruction.op_type in UNIT_LETTER:  # FP op: operands were forwarded in time
            x = self._operand(row, instruction.src1)
            y = self._operand(row, instruction.src2)
            row.value = compute_fp(instruction.opcode, x, y)
        elif self.step == row.exec_start and instruction.op_type == OpType.INT_ALU:  # Integer op: same forwarding
            x = self._operand(row, instruction.src1)
            y = (self._operand(row, instruction.src2) if instruction.opcode in INT_REGISTER_OPS
                 else instruction.immediate)  # DSUB uses a register, the others an immediate
            row.value = compute_int(instruction.opcode, x, y)
        elif self.step == row.mem_end and instruction.op_type == OpType.LOAD:  # Last MEM step: the block has arrived,
            row.value = self._cache_read(row)  # read the value now (after older stores)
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

    def _cache_time(self, row):  # cache.begin_access(addr, size) -> (cache_cycles, results); data comes at the end
        size = row.instruction.access_size  # 8 bytes (L.D, LD, S.D, SD) or 4 (LW, SW)
        return self.engine.get("cache").begin_access(row.address, size, booked_is_hit=True)  # Counted: hit/miss.
        # Timed in ID but used in MEM: an older miss on the same block always finishes its MEM first (memory in order),
        # so a block it booked is there when this access reaches MEM -> hit (Tomasulo, which overlaps them, says miss)

    def _cache_read(self, row):  # Last MEM step of a load: cache.finish_access gives the bytes that arrived
        data = self.engine.get("cache").finish_access(row.address, row.instruction.access_size)
        return self.engine.get("memory").bytes_to_value(data, row.instruction.opcode)  # e.g. 8 bytes -> double

    def _cache_store(self, row):  # Member 4's cache: the real write, at the end of MEM (access() was counted before)
        data = self.engine.get("memory").value_to_bytes(row.value, row.instruction.opcode)  # e.g. double -> 8 bytes
        self.engine.get("cache").write(row.address, data)  # Block arrives if it was missing, then cache + memory change

    # ---------- engine hooks ----------
    def is_idle(self):  # Finished when everything was fetched and written back
        return (self.pc >= len(self.engine.program)
                and all(row.place in ("DONE", "FLUSHED") for row in self.rows))

    def snapshot(self):  # Stage table for the pipeline window: one row per instruction, cycle -> cell
        return {
            "rows": [{"instruction": str(row.instruction),  # Text shown at the start of the row
                      "cells": dict(row.cells),  # cycle -> "IF", "ID", "A1", "MEM", "s", ...
                      "cache": row.cache_result,  # Hit/miss of a load/store (None for other instructions)
                      "flushed": row.place == "FLUSHED"}  # Wrong-path instruction after a mispredicted branch
                     for row in self.rows],
            "predictor": f"{self.predictor.bits()} ({self.predictor.name()})",  # e.g. "11 (strongly taken)"
            "branches": list(self.branch_log),  # Resolved branches, oldest first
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
