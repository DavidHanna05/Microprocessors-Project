# Instruction queue and issue stage: sends the next instruction to a free station and renames registers.
# Owner: Member 1

from core.engine import Component  # Base class of every simulator part
from core.instruction import OpType  # Category of an instruction decides where it is issued

QUEUE_SHOWN = 8  # How many upcoming instructions the queue panel lists


class IssueUnit(Component):  # Issues ONE instruction per cycle, in program order (FIFO)
    def __init__(self, engine):
        super().__init__(engine)
        self.program = engine.program  # Parsed instructions; program[pc] is the head of the queue
        self.pc = 0  # Index of the next instruction to issue
        self.stall_reason = None  # Why the head could not issue this cycle (shown in the GUI), None if it issued
        self.last_issued = None  # Text of the instruction issued this cycle (shown in the GUI)

    def issue(self, cycle):  # Phase 3 of every cycle (after write result and execute)
        self.stall_reason = None  # Fresh start every cycle
        self.last_issued = None
        if self.is_idle():  # Nothing left to issue
            return
        instruction = self.program[self.pc]  # Head of the queue; nothing behind it may go first (FIFO)
        op_type = instruction.op_type  # e.g. OpType.LOAD
        if op_type in (OpType.LOAD, OpType.STORE):
            issued = self._issue_memory(instruction, cycle)  # Loads and stores: address + clash check
        elif op_type == OpType.BRANCH:
            issued = self._issue_branch(instruction, cycle)  # Branches: predict and checkpoint
        else:
            issued = self._issue_alu(instruction, cycle)  # FP add/sub, mul/div and integer ALU
        if issued:
            self.last_issued = instruction.raw  # Shown as "issued this cycle"

    # ---- one function per kind of instruction ----

    def _issue_alu(self, instruction, cycle):  # ADD.D/SUB.D/MUL.D/DIV.D/ADDI/SUBI -> A, M or I station
        stations = self.engine.get("stations")
        kind = instruction.station_kind  # A, M or I
        if not stations.has_free(kind, cycle):  # Structural hazard: all stations of this kind are busy
            return self._stall(f"no free {kind.value} station")
        vj, qj = self._operand(instruction.src1)  # First source: value (V) or producer tag (Q)
        vk, qk = self._operand(instruction.src2)  # Second source; None/None for ADDI (uses the immediate)
        record = self.engine.new_issue(instruction)  # Status table row (made only once we know it issues)
        tag = stations.accept(record, vj, vk, qj, qk, cycle)  # Station fills Busy/Op/Vj/Vk/Qj/Qk/A
        self._finish(record, tag, instruction.dest)  # Rename the destination AFTER reading the sources
        return True

    def _issue_memory(self, instruction, cycle):  # L.D/LD/LW and S.D/SD/SW -> load or store buffer
        load_store = self.engine.get("load_store")
        base_value, base_qi = self.engine.get("registers").read(instruction.src1)  # Base register
        if base_qi is not None:  # The address is computed now, in program order (Lecture 13 slide 32)
            return self._stall(f"base register {instruction.src1} not ready (waiting for {base_qi})")
        address = instruction.immediate + base_value  # Effective address = offset + base
        if not load_store.can_issue(instruction, address, cycle):  # Full buffer OR address clash
            if not load_store.has_free(instruction, cycle):
                return self._stall(f"no free {instruction.station_kind.value} buffer")
            return self._stall(f"address clash at {address}")  # An older unfinished access uses these bytes
        v, q = (None, None)  # Loads have no value to carry
        if instruction.op_type == OpType.STORE:
            v, q = self._operand(instruction.src2)  # Value to store: ready value or producer tag
        record = self.engine.new_issue(instruction)  # Status table row
        tag = load_store.accept(record, address, v, q, cycle)  # e.g. "L1" or "S1"
        self._finish(record, tag, instruction.dest)  # Loads rename their destination; stores have dest None
        return True

    def _issue_branch(self, instruction, cycle):  # BEQ/BNE/BEQZ/BNEZ -> B station, then follow the prediction
        branch = self.engine.get("branch")
        if not branch.has_free(cycle):  # Structural hazard on the branch stations
            return self._stall("no free B station")
        vj, qj = self._operand(instruction.src1)  # First compared register
        vk, qk = self._operand(instruction.src2)  # Second one; None/None for BEQZ/BNEZ (compared with 0)
        taken = branch.predict(instruction.index)  # 2-bit counter (starts at 11 = taken)
        checkpoint_id = self.engine.get("registers").checkpoint()  # Saved Qi table, restored on a misprediction
        record = self.engine.new_issue(instruction)  # Status table row
        tag = branch.accept(record, vj, vk, qj, qk, taken, checkpoint_id, cycle)  # e.g. "B1"
        record.tag = tag  # Branches write no register, so there is nothing to rename
        self.pc = instruction.target_index if taken else self.pc + 1  # Keep issuing on the predicted path
        return True

    # ---- helpers ----

    def _operand(self, reg):  # Register -> (value, tag): exactly one of them is used by the station
        if reg is None:  # No such operand (ADDI's second source, BEQZ's second register)
            return None, None
        value, qi = self.engine.get("registers").read(reg)  # Register file: value and Qi (producer tag)
        if qi is None:  # Value is ready: copy it now (V field)
            return value, None
        return None, qi  # Value still being computed: wait for this tag on the CDB (Q field) -> handles RAW

    def _finish(self, record, tag, dest):  # Common end of a successful ALU/memory issue
        record.tag = tag  # Status table shows which station it went to
        if dest is not None:
            self.engine.get("registers").set_qi(dest, tag)  # Renaming: dest now waits for THIS tag (no WAR/WAW)
        self.pc += 1  # Next instruction in program order

    def _stall(self, reason):  # The head cannot issue: nothing issues this cycle (in-order issue)
        self.stall_reason = reason  # Shown in the queue panel
        return False

    # ---- interface used by the branch unit and the engine ----

    def redirect(self, index):  # Wrong prediction: continue issuing from the correct instruction
        self.pc = index

    def is_idle(self):  # Nothing left to issue (a branch can still bring us back with redirect)
        return self.pc >= len(self.program)

    def snapshot(self):  # Plain data for the program panel
        return {
            "pc": self.pc,  # Next instruction to issue (highlighted in the code listing)
            "program": [{"index": i.index, "label": i.label, "text": i.raw} for i in self.program],  # Code listing
            "queue": [i.raw for i in self.program[self.pc:self.pc + QUEUE_SHOWN]],  # Waiting, head first
            "stall_reason": self.stall_reason,  # Why the head did not issue this cycle (None if it did)
            "last_issued": self.last_issued,  # What issued this cycle
        }
