# Reservation stations (FP add/sub, FP mul/div, integer) and their execution latencies.
# Owner: Member 2

import math  # math.inf and math.nan: results of dividing by zero

from core.engine import Component  # Base class: gives us self.engine and the phase methods
from core.instruction import INT_REGISTER_OPS, INT_RESULT_BITS, StationKind, make_tag, wrap_int  # Kinds, tags, integer width

# The station kinds this file owns (loads/stores belong to Member 3, branches to Member 5)
MY_KINDS = [StationKind.FP_ADD, StationKind.FP_MUL, StationKind.INT]


class Station:  # One reservation station entry, one row of the table in the lectures
    def __init__(self, tag, kind):
        self.tag = tag  # Name other parts wait for, e.g. "A1"; it never changes dah register renaming 3ashan yesheel WAR and WAW hazards
        self.kind = kind  # StationKind.FP_ADD, FP_MUL or INT
        self.free_from = 0  # First cycle this station may take a new instruction (0 = free at the start)
        self.clear()  # Start empty: sets every other field to None

    def clear(self):  # Empties the station: used at the start, on release and on flush
        self.busy = False  # Not holding an instruction
        self.op = None  # Opcode of the instruction, e.g. "MUL.D"
        self.vj = None  # Value of the first operand (once it is known)
        self.vk = None  # Value of the second operand (once it is known)
        self.qj = None  # Tag that will produce the first operand; None = value already in vj
        self.qk = None  # Tag that will produce the second operand; None = value already in vk
        self.a = None  # Immediate of ADDI/SUBI-type instructions (the "A" field)
        self.remaining = None  # Execution cycles left; None = execution has not started
        self.record = None  # The IssuedInstruction (issue_no, cycles) held by this station 3ashan el older t write first
        self.vj_arrival = None  # Cycle vj became known: execution may start only in a LATER cycle
        self.vk_arrival = None  # Same for vk dol saved 3ashan lama both yewsalo abda2 execution
        self.result = None  # Value computed when execution ends; kept until the CDB broadcasts it


class ReservationStations(Component):  # All FP add, FP mul/div and integer stations
    def __init__(self, engine):
        super().__init__(engine)  # Keeps self.engine so we can reach config and other parts
        self.stations = {}  # StationKind -> list of Station objects (A1, A2, ... in order)
        for kind in MY_KINDS:  # FP_ADD, FP_MUL, INT
            self.stations[kind] = self._make_stations(kind)  # Number of entries comes from the config

    def _make_stations(self, kind):  # Builds the entries of one kind, e.g. A1, A2, A3
        size = self.engine.config.size_of(kind)  # How many stations the user asked for
        entries = []  # The stations of this kind, in tag order
        for number in range(1, size + 1):  # Tags are numbered from 1, as in the lectures
            entries.append(Station(make_tag(kind, number), kind))  # e.g. Station("A1", FP_ADD)
        return entries  # e.g. [A1, A2, A3]

    def _free_station(self, kind, cycle):  # First station of this kind that can take an instruction now
        for station in self.stations[kind]:  # Lowest number first: A1 before A2, as in the lectures
            if not station.busy and station.free_from <= cycle:  # Freed this cycle still counts as busy (free from cycle+1)
                return station  # Found one
        return None  # All busy: a structural hazard, so the issue unit must stall

    def has_free(self, kind, cycle):  # Asked by the issue unit before issuing (structural hazard check) bt check en feeh makan fady 3ashan y7ot el instruction
        return self._free_station(kind, cycle) is not None

    def accept(self, record, vj, vk, qj, qk, cycle):  # Issue: put an instruction in a free station, return its tag
        station = self._free_station(record.instruction.station_kind, cycle)  # ADD.D -> A, MUL.D/DIV.D -> M, ADDI -> I
        if station is None:  # The issue unit must call has_free first, so this is a bug
            raise ValueError(f"No free station for {record.instruction}")
        station.busy = True  # Taken: no other instruction can use it until it writes its result
        station.op = record.instruction.opcode  # Decides the operation (+, -, *, /) and the latency later
        station.vj = vj  # Value read from the register file (None if still being computed)
        station.vk = vk  # Second value (None for ADDI-type, which uses the immediate instead)
        station.qj = qj  # Tag of the station that will produce vj (register renaming)
        station.qk = qk  # Tag of the station that will produce vk
        station.a = record.instruction.immediate  # Only ADDI/SUBI-type have one; otherwise None
        station.remaining = None  # Not started: execution can begin in cycle+1 at the earliest
        station.record = record  # Keeps issue_no (age for the CDB) and the cycle columns of the status table
        station.vj_arrival = self._arrival_at_issue(qj, cycle)  # Issue cycle if vj is here, else None (on_cdb sets it)
        station.vk_arrival = self._arrival_at_issue(qk, cycle)  # Same for vk
        return station.tag  # The issue unit stores it in the record and in the destination register's Qi

    def _arrival_at_issue(self, q, cycle):  # Arrival cycle of an operand at issue time
        if q is None:  # No tag to wait for: the value came from the register file during issue
            return cycle  # So it is known from the issue cycle
        return None  # Still being computed: on_cdb fills in the real arrival cycle when it is broadcast

    def on_cdb(self, tag, value):  # Another unit broadcast its result: stations waiting for that tag take it
        cycle = self.engine.cycle  # on_cdb gets no cycle argument, so read the current one from the engine
        for kind in MY_KINDS:  # Look at every station of every kind
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.busy:  # A free station waits for nothing
                    self._take_operands(station, tag, value, cycle)  # Check its two operands

    def _take_operands(self, station, tag, value, cycle):  # Fills vj and/or vk if they wait for this tag
        if station.qj == tag:  # vj was waiting for the unit that just broadcast
            station.vj = value  # The value comes straight from the CDB, not from the register file
            station.qj = None  # Nothing left to wait for on this operand
            station.vj_arrival = cycle  # Broadcast in cycle t: execution may start in t+1 at the earliest
        if station.qk == tag:  # Not "elif": both operands can wait for the same tag (MUL.D F0, F2, F2)
            station.vk = value  # Same for the second operand
            station.qk = None  # Second operand is ready now
            station.vk_arrival = cycle  # Usable from the next cycle, like vj

    def execute(self, cycle):  # Phase 2 of every cycle: start ready stations and count down running ones
        for kind in MY_KINDS:  # Every functional unit works in parallel, so check every station
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.busy:  # A free station has nothing to execute
                    self._execute_station(station, cycle)  # Start, continue or skip this one

    def _execute_station(self, station, cycle):  # One cycle of work for one station
        if station.remaining is None:  # Not started yet
            if not self._can_start(station, cycle):  # Operands missing or too early
                return  # Try again next cycle
            station.remaining = self.engine.config.latency_of(station.op)  # e.g. 10 for MUL.D
            station.record.exec_start = cycle  # First execute cycle, shown in the status table
        if station.remaining > 0:  # Executing (also true in the start cycle itself)
            station.remaining -= 1  # This cycle is one cycle of execution
            if station.remaining == 0:  # Last cycle: start S, latency L ends in S+L-1
                station.record.exec_end = cycle  # "Execution complete" column of the status table
                station.result = self._compute(station)  # Kept in the station until the CDB takes it
        # remaining == 0 before this cycle: finished, still busy, waiting for the CDB

    def ready_results(self, cycle):  # Asked by the CDB: finished results that may be written this cycle
        ready = []  # List of (record, tag, value)
        for kind in MY_KINDS:  # Look at every station
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.busy and station.remaining == 0 and station.record.exec_end < cycle:  # Ended earlier
                    ready.append((station.record, station.tag, station.result))  # A candidate for the CDB
        return ready  # The CDB picks the oldest; the others stay busy and are offered again next cycle

    def release(self, tag, cycle):  # Called by the CDB after it broadcast this station's result
        for kind in MY_KINDS:  # Find the station with this tag
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.tag == tag:  # Found it
                    station.clear()  # Empty: its result is now in the registers and waiting stations
                    station.free_from = cycle + 1  # Freed in the write cycle, usable from the next one
                    return  # Tags are unique, so stop looking

    def is_idle(self):  # The run ends only when no station holds an instruction
        for kind in MY_KINDS:  # Look at every station
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.busy:  # Still waiting, executing or waiting for the CDB
                    return False  # Work left
        return True  # All stations empty

    def flush(self, after_issue_no):  # Misprediction: drop every instruction issued after the branch
        cycle = self.engine.cycle  # flush gets no cycle argument, so read the current one from the engine
        for kind in MY_KINDS:  # Look at every station
            for station in self.stations[kind]:  # e.g. A1, A2, A3
                if station.busy and station.record.issue_no > after_issue_no:  # Younger than the branch = wrong path
                    station.clear()  # Forget it: it may have executed, but its result was never written, so nothing to undo
                    station.free_from = cycle + 1  # Same rule as release: usable from the next cycle

    def _can_start(self, station, cycle):  # True if the instruction may begin executing this cycle
        if station.qj is not None or station.qk is not None:  # Still waiting for an operand on the CDB
            return False  # RAW hazard: wait for the producer's broadcast
        if station.vj_arrival >= cycle or station.vk_arrival >= cycle:  # Operand arrived THIS cycle
            return False  # Broadcast in t is usable from t+1 (write result runs before execute)
        if station.record.issue_cycle >= cycle:  # Issued this cycle
            return False  # Issued in N, executes in N+1 at the earliest
        return True  # Ready. Even behind an unresolved branch it may execute (TA): the CDB holds back its write

    def _compute(self, station):  # The value this instruction produces
        if station.op in INT_RESULT_BITS:  # ADDI, SUBI, DADDI, DSUBI, DSUB
            second = station.vk if station.op in INT_REGISTER_OPS else station.a  # DSUB: register; others: immediate
            return self._compute_int(station.op, station.vj, second)
        return self._compute_fp(station.op, station.vj, station.vk)  # ADD.D, SUB.D, MUL.D, DIV.D

    def _compute_int(self, op, value, immediate):  # Integer ALU: register +/- immediate (or DSUB's second register)
        if op == "ADDI" or op == "DADDI":  # Add immediate
            result = value + immediate  # e.g. ADDI R1, R1, #8: R1 + 8
        else:  # SUBI, DSUBI or DSUB: subtract
            result = value - immediate  # e.g. SUBI R1, R1, #8: R1 - 8
        return wrap_int(result, INT_RESULT_BITS[op])  # ADDI/SUBI use 32 bits, DADDI/DSUBI use 64

    def _compute_fp(self, op, x, y):  # FP unit: the opcode name says which operation
        if op.startswith("ADD"):  # ADD.D (ADD.S works the same; single precision is not required)
            return x + y  # Vj + Vk
        if op.startswith("SUB"):  # SUB.D
            return x - y  # Vj - Vk (order matters: SUB.D F8, F6, F2 is F6 - F2)
        if op.startswith("MUL"):  # MUL.D
            return x * y  # Vj * Vk
        return self._divide(x, y)  # DIV.D

    def _divide(self, x, y):  # Division that never crashes (Python raises an error on / 0)
        if y != 0:  # Normal case
            return x / y  # Vj / Vk
        if x == 0 or math.isnan(x):  # 0 / 0 has no answer: IEEE 754 says NaN
            return math.nan
        if x > 0:  # Positive / 0 = +infinity (IEEE 754)
            return math.inf
        return -math.inf  # Negative / 0 = -infinity

    def snapshot(self):  # Plain values for the stations panel: {"A": [row, ...], "M": [...], "I": [...]}
        tables = {}  # Tag letter -> list of rows
        for kind in MY_KINDS:  # One table per station kind
            rows = []  # Rows of this table
            for station in self.stations[kind]:  # One row per station, in tag order
                rows.append(self._station_row(station))  # Copy its fields as plain values
            tables[kind.value] = rows  # Keyed by tag letter, like config.station_sizes
        return tables  # The engine deep-copies this into the history for Previous/Next

    def _station_row(self, station):  # One table row; only plain values, no objects
        instruction = ""  # Empty row text when the station is free
        if station.record is not None:  # Busy: show which instruction it holds
            instruction = str(station.record)  # e.g. "#3 MUL.D F2, F0, F4 (iteration 1)"
        return {"tag": station.tag, "busy": station.busy, "op": station.op,
                "vj": station.vj, "vk": station.vk, "qj": station.qj, "qk": station.qk,
                "a": station.a, "remaining": station.remaining, "instruction": instruction}
