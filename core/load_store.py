# Load and store buffers, effective address calculation, address clash handling.
# Owner: Member 3

from core.engine import Component  # Every part of the simulator inherits Component
from core.instruction import OpType, StationKind, make_tag, register_file_of  # Categories, tag names, "F"/"R" of a register


class BufferEntry:  # One row of the load or store buffer table
    # Make a new empty row with a name
    def __init__(self, tag):
        self.tag = tag  # Fixed name of this row, e.g. "L1" or "S2"; never changes
        self.done_cycle = None  # Cycle its last instruction completed (wrote memory / the CDB)
        self.done_address = None  # Bytes that instruction used, still checked for clashes in that cycle
        self.done_size = None
        self.clear(free_from=1)  # Start empty, usable from cycle 1

    # Empty a row
    def clear(self, free_from):  # Empties the row; it can take a new instruction from cycle free_from
        self.busy = False  # True while an instruction is in this row
        self.op = None  # Opcode, e.g. "L.D"
        self.address = None  # Effective address (offset + base), computed at issue
        self.size = None  # Bytes it touches: 4 (LW/SW/L.S/S.S) or 8 (LD/SD/L.D/S.D)
        self.v = None  # Stores only: the value to write to memory, once it is known
        self.q = None  # Stores only: tag of the station that will produce the value (None = value known)
        self.v_arrival = None  # Stores only: cycle the value arrived on the CDB (None = it was ready at issue)
        self.remaining = None  # Cycles left in execution (None = not started yet)
        self.result = None  # Loads only: the value read from memory, waiting for the CDB
        self.cache_results = None  # What the cache said at the start, e.g. [(1, "miss")] (shown in the GUI)
        self.record = None  # The IssuedInstruction in this row (its issue/execute/write cycles)
        self.free_from = free_from  # First cycle this row may accept a new instruction

    # The instruction in this row completed: empty the row but remember its bytes for this cycle's clash check
    def finish(self, cycle):  # Lecture 13 quiz: a load/store is "uncompleted" until the END of its write cycle
        self.done_cycle = cycle  # So a clashing load/store can issue only from cycle + 1
        self.done_address = self.address
        self.done_size = self.size
        self.clear(free_from=cycle + 1)  # Row is free for a new instruction next cycle


# Limit turned OFF: any number of non-clashing loads/stores may execute at the same time (clashes are still
# stopped at issue by has_clash). To limit them to 2 again, uncomment this line and the 4 marked lines in execute.
# MAX_MEMORY_OPS = 2  # At most two loads/stores execute at the same time (assumed to use different blocks)

# Lecture 13 writes LD F0 / SD F1 (old notation for a double): with an F register the bytes are a float, not an integer
FP_FORMAT_OF = {"LD": "L.D", "SD": "S.D", "LW": "L.S", "SW": "S.S"}  # Integer opcode -> float opcode of the same size


# Is the data a float or an integer? (LD F0 -> float)
def data_opcode(instruction):  # Opcode whose byte format matches the register, e.g. LD F0 -> "L.D", LD R1 -> "LD"
    register = instruction.dest if instruction.op_type == OpType.LOAD else instruction.src2  # Load writes dest; store reads src2
    if register is not None and register_file_of(register) == "F":  # FP register: the value is a float
        return FP_FORMAT_OF.get(instruction.opcode, instruction.opcode)  # L.D/S.D/L.S/S.S stay as they are
    return instruction.opcode  # R register: keep the integer format (LW, LD, SW, SD)


# Do two memory accesses share any byte?
def overlaps(start_a, size_a, start_b, size_b):  # True if bytes start_a.. and start_b.. share at least one address
    return start_a < start_b + size_b and start_b < start_a + size_a  # Each one starts before the other ends
    # e.g. SD at 16 (16..23) and LW at 20 (20..23) overlap; SD at 16 and LW at 24 (24..27) do not


class LoadStoreBuffers(Component):  # All load buffers (L1..) and store buffers (S1..)
    # Create all the load and store rows
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        config = engine.config  # The values the user entered
        self.loads = [BufferEntry(make_tag(StationKind.LOAD, i + 1))  # L1, L2, ...
                      for i in range(config.size_of(StationKind.LOAD))]  # as many as the user chose
        self.stores = [BufferEntry(make_tag(StationKind.STORE, i + 1))  # S1, S2, ...
                       for i in range(config.size_of(StationKind.STORE))]  # as many as the user chose

    # Give me the load list or the store list
    def _buffers_for(self, instruction):  # The list an instruction belongs in: loads or stores
        return self.loads if instruction.op_type == OpType.LOAD else self.stores

    # Find an empty row I can use
    def _free_entry(self, instruction, cycle):  # First empty row of the right kind, or None if all are taken
        for entry in self._buffers_for(instruction):  # Look through the rows in order (L1 first)
            if not entry.busy and entry.free_from <= cycle:  # Empty AND not freed in this same cycle
                return entry
        return None  # Structural hazard: no free buffer

    # Is there an empty row? yes/no
    def has_free(self, instruction, cycle):  # True if a row of the right kind can take this instruction now
        return self._free_entry(instruction, cycle) is not None

    # Does an earlier unfinished load/store use the same bytes?
    def has_clash(self, instruction, address, cycle=None):  # Address clash check (Lecture 13, "Implementations")
        # Everything still in a buffer was issued earlier (issue is in program order) and is unfinished
        if instruction.op_type == OpType.LOAD:  # A load only checks the A field of the active stores
            others = self.stores  # Load after load is harmless (no one changes memory)
        else:  # A store checks the active loads AND stores
            others = self.loads + self.stores
        for entry in others:
            if entry.busy and overlaps(address, instruction.access_size, entry.address, entry.size):
                return True  # Same memory bytes: issuing now could cause a RAW, WAR or WAW hazard in memory
            if entry.done_cycle is not None and entry.done_cycle == cycle and \
                    overlaps(address, instruction.access_size, entry.done_address, entry.done_size):
                return True  # Completed THIS cycle (writing now): still uncompleted until the cycle ends (quiz 3)
        return False  # No conflict

    # Can this instruction come in now? (free row and no clash)
    def can_issue(self, instruction, address, cycle):  # Asked by the issue unit before accept()
        return self.has_free(instruction, cycle) and not self.has_clash(instruction, address, cycle)  # Free row, no clash

    # Put the instruction into a row
    def accept(self, record, address, v, q, cycle):  # Puts an issued load/store into a free row; returns its tag
        entry = self._free_entry(record.instruction, cycle)  # The row it goes into
        if entry is None:  # The issue unit must call can_issue first
            raise RuntimeError(f"No free buffer for {record.instruction}")
        entry.busy = True  # Row is now in use
        entry.op = record.instruction.opcode  # e.g. "S.D"
        entry.address = address  # Computed by the issue unit: offset + base register value
        entry.size = record.instruction.access_size  # 4 or 8 bytes, used by the clash check
        entry.v = v  # Store value if ready (None for loads)
        entry.q = q  # Tag to wait for if not ready (None for loads)
        entry.v_arrival = None  # Value (if any) was known at issue, not from the CDB
        entry.remaining = None  # Execution has not started
        entry.record = record  # Keep the record so we can fill in its cycles later
        return entry.tag  # e.g. "S1"; the issue unit stores it in record.tag

    # A value was broadcast; a store waiting for it takes it
    def on_cdb(self, tag, value):  # A result was broadcast; stores waiting for this tag take the value
        for entry in self.stores:  # Loads never wait on the CDB (their base was ready at issue)
            if entry.busy and entry.q == tag:  # This store was waiting for exactly this result
                entry.v = value  # Take the value
                entry.q = None  # No longer waiting
                entry.v_arrival = self.engine.cycle  # Remember when, so execution starts next cycle at the earliest

    # ---------- Step 5: execution, writing, freeing ----------

    # Is this row allowed to start executing now?
    def _can_start(self, entry, cycle):  # True if this row has everything it needs to start executing now
        record = entry.record#entry is a buffer row, record is the issued instruction in that row
        if record.issue_cycle >= cycle:  # Issued this cycle: may start next cycle at the earliest
            return False
        if entry.q is not None:  # Store still waiting for its value on the CDB
            return False
        if entry.v_arrival is not None and entry.v_arrival >= cycle:  # Value arrived this cycle: start next cycle
            return False
        return True  # TA (8 Dec): may EXECUTE behind an unresolved branch; only the write waits (see write_result)

    # Begin executing: ask the cache, set the countdown
    def _start(self, entry, cycle):  # Begins execution: start the cache access and work out how long it takes
        # Loads AND stores start the access here: the cache says hit or miss and how many cycles it takes.
        # On a miss the block is only reserved; its data arrives in the last cycle (_finish below).
        cache_cycles, results = self.engine.get("cache").begin_access(  # Counted: hit/miss + LRU
            entry.address, entry.size, owner=entry.record.issue_no)  # owner: lets a flush finish an abandoned miss
        entry.cache_results = results  # e.g. [(0, "miss")], for the panel
        entry.remaining = cache_cycles  # TA: a load/store takes only cache time = hit latency (+ miss penalty on a miss)
        entry.record.exec_start = cycle  # Shown in the "Execute" column of the status table

    # Each cycle: start ready rows, count down running ones
    def execute(self, cycle):  # Phase 2: start every ready load/store and count down the running ones
        entries = self.loads + self.stores  # Every row
        # running = sum(1 for e in entries if e.busy and e.remaining is not None and e.remaining > 0)  # [limit] Using memory now.add 1 for every row e that is busy, has started, and isn't finished
        ready = [e for e in entries if e.busy and e.remaining is None and self._can_start(e, cycle)]  # Can start now.list of rows waiting to start and are allowed
        ready.sort(key=lambda e: e.record.issue_no)  # Oldest first (they start in program order). smaller issue no is older
        for entry in ready:
            # if running >= MAX_MEMORY_OPS:  # [limit] Both memory slots taken: the rest wait for a later cycle
            #     break  # [limit]
            self._start(entry, cycle)
            # running += 1  # [limit]
        for entry in entries:  # Count down every running row (including those just started)
            if entry.busy and entry.remaining is not None and entry.remaining > 0:
                entry.remaining -= 1  # One more cycle of execution done
                if entry.remaining == 0:  # Last cycle: S + L - 1
                    entry.record.exec_end = cycle  # Result can be written from the next cycle
                    self._finish(entry)  # The block has arrived: a load reads its bytes now

    # Last cache cycle: the data arrives
    def _finish(self, entry):  # End of the cache time: the missed block is in the cache now
        data = self.engine.get("cache").finish_access(entry.address, entry.size)  # Bytes at this address
        if entry.record.instruction.op_type == OpType.LOAD:  # A load turns the bytes into a number (kept for the CDB)
            fmt_op = data_opcode(entry.record.instruction)  # Byte format from the register file (LD F0 -> double)
            entry.result = self.engine.get("memory").bytes_to_value(data, fmt_op)
        # A store only needed the block; its value is written later, in write_result

    # Each cycle: finished stores write to memory
    def write_result(self, cycle):  # Phase 1: stores finished last cycle (or earlier) now complete; no CDB for stores
        for entry in self.stores:
            if entry.busy and entry.record.exec_end is not None and entry.record.exec_end < cycle:
                if not self.engine.get("branch").can_execute(entry.record):  # Older branch unresolved: no memory write yet
                    continue  # Stays busy (holding address and value); tried again next cycle
                data = self.engine.get("memory").value_to_bytes(entry.v, data_opcode(entry.record.instruction))  # Value -> bytes
                self.engine.get("cache").write(entry.address, data)  # The actual write: not counted, write-through to memory
                entry.record.write_cycle = cycle  # Shown in the "Write" column (Lecture 13: S.D executes 16, writes 17)
                entry.finish(cycle)  # Row is free for a new store next cycle; clashes wait until then too

    # Tell the CDB which loads have a value ready
    def ready_results(self, cycle):  # Asked by the CDB: loads whose value can be broadcast this cycle
        return [(e.record, e.tag, e.result) for e in self.loads
                if e.busy and e.record.exec_end is not None and e.record.exec_end < cycle]  # Finished before this cycle

    # Free a load's row after the CDB broadcast it
    def release(self, tag, cycle):  # Called by the CDB after it broadcast this load's value
        for entry in self.loads:
            if entry.tag == tag:
                entry.finish(cycle)  # Free from next cycle; a clashing store waits until then too

    # Wrong branch: remove instructions issued after it
    def flush(self, after_issue_no):  # Wrong branch prediction: drop every load/store issued after the branch
        for entry in self.loads + self.stores:
            if entry.busy and entry.record.issue_no > after_issue_no:  # Younger than the branch
                entry.clear(free_from=self.engine.cycle + 1)  # They may have executed, but never wrote memory/CDB: nothing to undo

    # Are all rows empty?
    def is_idle(self):  # The run can only end when no load or store is left in a buffer
        return not any(entry.busy for entry in self.loads + self.stores)

    # Give the GUI the whole table
    def snapshot(self):  # What the buffers panel draws: one row per buffer
        return {"loads": [self._row(entry) for entry in self.loads],
                "stores": [self._row(entry) for entry in self.stores]}

    # Turn one row into plain values for the GUI
    def _row(self, entry):  # One table row as plain values (no objects, so the snapshot copy is simple)
        return {
            "tag": entry.tag,  # L1, S2, ...
            "busy": entry.busy,  # Yes/No column
            "op": entry.op,  # Opcode or None
            "address": entry.address,  # Effective address or None
            "v": entry.v,  # Store value (blank for loads)
            "q": entry.q,  # Tag the store waits for (blank for loads)
            "remaining": entry.remaining,  # Cycles left, None before execution
            "result": entry.result,  # Loads: value read, waiting for the CDB
            "cache": entry.cache_results,  # Hit/miss per block touched, e.g. [(0, "miss")]
            "instruction": str(entry.record.instruction) if entry.record else None,  # Original line text
        }
