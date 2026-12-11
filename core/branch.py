# Branch station, 2-bit predictor, and flushing wrongly issued instructions.
# Owner: Member 4 (moved from Member 5, 7 Dec team plan)

from core.engine import Component  # Every part of the simulator inherits Component
from core.instruction import StationKind, make_tag  # Station kinds and tag names ("B1", "B2", ...)

STATE_NAMES = {3: "strongly taken", 2: "weakly taken", 1: "weakly not taken", 0: "strongly not taken"}  # Lecture 3


class TwoBitPredictor:  # 2-bit predictor of Lecture 3 (slide 78); plain class so the pipeline can reuse it
    def __init__(self):
        self.counter = 3  # Binary 11 = strongly taken (clarification 7)

    def predict(self):  # True = predict taken
        return self.counter >= 2  # 11 and 10 predict taken, 01 and 00 predict not taken

    def update(self, taken):  # Next state, exactly as the Lecture 3 diagram (slide 78): 11 -> 10 -> 00 -> 01 -> 11
        if taken:
            if self.counter == 0:  # 00 -> 01: one taken outcome is not enough to predict taken again
                self.counter = 1
            else:  # 01, 10 and 11 all go to 11 (strongly taken)
                self.counter = 3
        else:
            if self.counter == 3:  # 11 -> 10: one miss, still predicts taken
                self.counter = 2
            else:  # 10, 01 and 00 all go to 00 (strongly not taken)
                self.counter = 0
        # A prediction must miss twice before it changes (11 -> 10 -> 00, or 00 -> 01 -> 11)

    def bits(self):  # The state as two bits, e.g. "11"
        return format(self.counter, "02b")  # 3 -> "11", 1 -> "01"

    def name(self):  # The state in words, e.g. "strongly taken"
        return STATE_NAMES[self.counter]


class BranchStation:  # One B station entry
    def __init__(self, tag):
        self.tag = tag  # "B1", "B2", ...
        self.free_from = 0  # First cycle this station may take a new branch (0 = free at the start)
        self.clear()  # Start empty

    def clear(self):  # Empties the station: at the start, when the branch resolves, on flush
        self.busy = False  # Holds no branch
        self.op = None  # BEQ, BNE, BEQZ, BNEZ
        self.vj = None  # First compared value
        self.vk = None  # Second compared value (0 for BEQZ/BNEZ)
        self.qj = None  # Tag that will produce vj (None = vj is ready)
        self.qk = None  # Tag that will produce vk
        self.vj_arrival = None  # Cycle vj became known: execution starts in a LATER cycle
        self.vk_arrival = None  # Same for vk
        self.record = None  # The IssuedInstruction of this branch
        self.predicted_taken = None  # What the predictor said at issue
        self.checkpoint_id = None  # Register Qi checkpoint taken at issue (restored on a misprediction)
        self.remaining = None  # Execution cycles left (None = not started)
        self.taken = None  # Real outcome, None until execution ends
        self.resolved = False  # True once the outcome was used (end of execute); the station frees at write


class BranchUnit(Component):  # The B stations plus the predictor
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        self.predictor = TwoBitPredictor()  # One counter for the program (tests have one branch)
        size = engine.config.size_of(StationKind.BRANCH)  # How many B stations the user chose
        self.stations = [BranchStation(make_tag(StationKind.BRANCH, n)) for n in range(1, size + 1)]  # B1..Bn
        self.log = []  # One plain dict per resolved branch, for the predictor panel

    # ---------- issue ----------

    def _free_station(self, cycle):  # First station that can take a branch now, or None
        for station in self.stations:
            if not station.busy and station.free_from <= cycle:  # Freed this cycle still counts as busy
                return station
        return None

    def has_free(self, cycle):  # Asked by the issue unit (structural hazard check)
        return self._free_station(cycle) is not None

    def predict(self, index):  # Prediction for the branch at program line `index` (True = taken)
        return self.predictor.predict()  # One counter is used for every branch

    def accept(self, record, vj, vk, qj, qk, predicted_taken, checkpoint_id, cycle):  # Issue a branch; returns its tag
        station = self._free_station(cycle)  # The issue unit already checked has_free
        station.busy = True
        station.op = record.instruction.opcode  # e.g. "BNE"
        station.record = record  # Link to the status table row
        station.vj, station.qj = vj, qj  # First operand: value or tag
        if record.instruction.src2 is None:  # BEQZ/BNEZ compare with 0
            station.vk, station.qk = 0, None  # Constant 0, always ready
        else:
            station.vk, station.qk = vk, qk  # Second operand: value or tag
        station.vj_arrival = cycle - 1 if station.qj is None else None  # Ready at issue = arrived before this cycle
        station.vk_arrival = cycle - 1 if station.qk is None else None  # None: on_cdb sets it later
        station.predicted_taken = predicted_taken  # Compared with the outcome when the branch resolves
        station.checkpoint_id = checkpoint_id  # Restored if the prediction was wrong
        return station.tag

    def on_cdb(self, tag, value):  # A broadcast: stations waiting for this tag take the value
        cycle = self.engine.cycle  # Broadcast cycle; usable from the next cycle
        for station in self.stations:
            if not station.busy:
                continue
            if station.qj == tag:  # Waiting for this result as vj
                station.vj, station.qj, station.vj_arrival = value, None, cycle
            if station.qk == tag:  # Waiting for this result as vk
                station.vk, station.qk, station.vk_arrival = value, None, cycle

    # ---------- execute ----------

    def execute(self, cycle):  # Like an integer station: start when ready, count down, compute the outcome
        for station in self.stations:
            if not station.busy:  # Nothing to execute
                continue
            if station.remaining is None:  # Not started yet
                if not self._can_start(station, cycle):  # Operands missing or too early
                    continue
                station.remaining = self.engine.config.latency_of(station.op)  # e.g. 1 for BNE
                station.record.exec_start = cycle  # First execute cycle (status table)
            if station.remaining > 0:  # Executing (also true in the start cycle)
                station.remaining -= 1  # One cycle of execution
                if station.remaining == 0:  # Last cycle: start S, latency L ends in S+L-1
                    station.record.exec_end = cycle  # Status table
                    station.taken = self._outcome(station)  # Taken or not
        self._resolve_finished(cycle)  # The outcome is known now: resolve in this same cycle (no write stage)

    def _can_start(self, station, cycle):  # True if the branch may begin executing this cycle
        if station.qj is not None or station.qk is not None:  # Still waiting for an operand
            return False
        if station.vj_arrival >= cycle or station.vk_arrival >= cycle:  # Arrived on the CDB this cycle
            return False  # Usable from the next cycle
        return station.record.issue_cycle < cycle  # Issued in N, executes in N+1 at the earliest

    def _outcome(self, station):  # Compares the operands: True = taken
        if station.op == "BEQ":
            return station.vj == station.vk
        if station.op == "BNE":
            return station.vj != station.vk
        if station.op == "BEQZ":
            return station.vj == 0
        return station.vj != 0  # BNEZ

    # ---------- used by the CDB and the store buffers ----------

    def can_execute(self, record):  # Means "may WRITE": False while an older branch is unresolved
        for station in self.stations:
            if station.busy and not station.resolved and station.record.issue_no < record.issue_no:  # Unresolved
                return False  # The result must wait (TA's ruling: no writes before the branch resolves)
        return True

    def release(self, tag, cycle):  # Frees a station (used when its branch resolves)
        for station in self.stations:
            if station.tag == tag:
                station.clear()  # Empty
                station.free_from = cycle + 1  # Freed this cycle, usable from the next one
                return

    def _resolve_finished(self, cycle):  # End of execute: every branch whose comparison is done resolves now.
        # A branch writes no value, so it needs no write-result cycle: it resolves in its last execute cycle and,
        # because issue runs after execute, the correct path issues in that same cycle (team decision).
        finished = [s for s in self.stations  # Busy and executed (this cycle or earlier)
                    if s.busy and not s.resolved and s.taken is not None and s.record.exec_end <= cycle]
        finished.sort(key=lambda s: s.record.issue_no)  # Oldest first (a sorted copy: safe to change stations)
        for station in finished:
            if not station.busy:  # Cleared by an older branch's flush earlier in this loop
                continue
            if not self.can_execute(station.record):  # An older branch is still unresolved
                continue  # Resolve in program order: wait for it
            self._resolve(station, cycle)

    def _resolve(self, station, cycle):  # Compares outcome with prediction; flushes on a miss
        record = station.record  # The branch's status table row
        instruction = record.instruction  # The program line (index, target_index)
        taken = station.taken  # Real outcome
        correct = taken == station.predicted_taken  # Was the prediction right?
        self.predictor.update(taken)  # 2-bit counter learns the real outcome
        registers = self.engine.get("registers")  # Holds the Qi checkpoint of this branch
        if correct:  # Right path: nothing to undo
            registers.drop_checkpoint(station.checkpoint_id)
        else:  # Wrong path was issued
            self.engine.flush(record.issue_no)  # Every component drops work younger than the branch
            registers.restore(station.checkpoint_id)  # Qi table back to when the branch issued
            next_index = instruction.target_index if taken else instruction.index + 1  # The correct next line
            self.engine.get("issue").redirect(next_index)  # Issue continues from there
        self.log.append({  # Plain dict for the predictor panel
            "cycle": cycle, "issue_no": record.issue_no, "instruction": instruction.raw,
            "predicted": "taken" if station.predicted_taken else "not taken",  # What we guessed
            "actual": "taken" if taken else "not taken",  # What happened
            "correct": correct, "flushed": not correct,  # A wrong guess always flushes
        })
        station.resolved = True  # Outcome used now; the station itself frees in its write-result cycle

    def write_result(self, cycle):  # Phase 1: a resolved branch leaves its station the cycle after execute,
        for station in self.stations:  # like every other station (freed in its write cycle, reusable next cycle)
            if station.busy and station.resolved and station.record.exec_end < cycle:
                station.record.write_cycle = cycle  # Write column: the cycle its station is freed
                station.clear()
                station.free_from = cycle + 1

    def flush(self, after_issue_no):  # Misprediction: drop branches issued after the mispredicted one
        cycle = self.engine.cycle  # flush gets no cycle argument
        for station in self.stations:
            if station.busy and station.record.issue_no > after_issue_no:  # Younger = wrong path
                station.clear()
                station.free_from = cycle + 1  # Usable from the next cycle

    def is_idle(self):  # The run ends only when no branch is waiting to resolve
        return not any(station.busy for station in self.stations)

    # ---------- for the panel ----------

    def snapshot(self):  # Plain data for the predictor panel
        return {
            "bits": self.predictor.bits(),  # e.g. "11"
            "state_name": self.predictor.name(),  # e.g. "strongly taken"
            "next_prediction": "taken" if self.predictor.predict() else "not taken",  # For the next branch issued
            "stations": [self._station_row(s) for s in self.stations],  # B1..Bn
            "log": list(self.log),  # Resolved branches (already plain dicts)
        }

    def _station_row(self, station):  # One table row with plain values only
        def word(taken):  # True/False/None -> "taken"/"not taken"/None
            return None if taken is None else ("taken" if taken else "not taken")
        return {
            "tag": station.tag, "busy": station.busy, "op": station.op,  # Which station, and what it holds
            "vj": station.vj, "vk": station.vk, "qj": station.qj, "qk": station.qk,  # Operands
            "remaining": station.remaining,  # Execution cycles left
            "predicted": word(station.predicted_taken),  # Prediction made at issue
            "outcome": word(station.taken),  # Real outcome once executed
            "instruction": station.record.instruction.raw if station.record else "",  # Program line text
        }
