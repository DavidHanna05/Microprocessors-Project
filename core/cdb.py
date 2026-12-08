# Common data bus: picks one result per cycle and broadcasts it to stations, buffers and registers.
# Owner: Member 2

from core.engine import Component  # Base class: gives us self.engine and the phase methods

# Components that produce results for the CDB (stores and branches do not use the CDB)
PRODUCERS = ["stations", "load_store"]


class CDB(Component):  # One bus: at most one result is broadcast per cycle
    def __init__(self, engine):
        super().__init__(engine)  # Keeps self.engine so we can reach the producers and broadcast
        self.sent = None  # What was broadcast this cycle: (record, tag, value), or None if the bus was idle
        self.waiting = []  # Results that were ready this cycle but lost: (record, tag, value)
        self.held = []  # Tags that finished but may not write yet: an older branch is unresolved

    def write_result(self, cycle):  # Phase 1 of every cycle: put the oldest ready result on the bus
        self.sent = None  # Forget last cycle's broadcast
        self.waiting = []  # And last cycle's losers (they ask again below if still ready)
        self.held = []  # And last cycle's held results (they are checked again below)
        candidates = self._collect(cycle)  # Every result ready this cycle, with the component it came from
        if len(candidates) == 0:  # Nothing finished: no broadcast at all (a broadcast with tag None
            return  # would wrongly match every register and station whose Q is None)
        winner = self._oldest(candidates)  # Smallest issue_no = issued first = goes first
        record, tag, value, owner = winner  # Unpack the four parts of the winner
        record.write_cycle = cycle  # "Write result" column of the status table
        self.engine.broadcast(tag, value)  # Every component's on_cdb sees (tag, value)
        owner.release(tag, cycle)  # Free the winner's station/buffer from the next cycle
        self.sent = (record, tag, value)  # Remembered for the snapshot
        self._remember_losers(candidates, winner)  # The others stay busy and try again next cycle

    def _collect(self, cycle):  # Asks every producer for its ready results
        candidates = []  # List of (record, tag, value, owner)
        for name in PRODUCERS:  # "stations" then "load_store"
            owner = self.engine.get(name)  # The component that holds these results
            for record, tag, value in owner.ready_results(cycle):  # Only results that ended before this cycle
                if self._may_write(record):  # No older branch is waiting to resolve
                    candidates.append((record, tag, value, owner))  # Keep the owner so we can release it later
                else:  # Executed behind an unresolved branch: keep the result, do not write it yet
                    self.held.append(tag)  # Shown in the panel; it is offered again next cycle
        return candidates  # Empty if nothing may write

    def _may_write(self, record):  # TA's rule: execute behind a branch, but write only after it resolves
        return self.engine.get("branch").can_execute(record)  # Member 5: False while an older branch is unresolved

    def _oldest(self, candidates):  # The candidate issued first (smallest issue_no)
        best = candidates[0]  # Start with the first one
        for candidate in candidates:  # Compare with every other one
            if candidate[0].issue_no < best[0].issue_no:  # candidate[0] is its record: smaller = older
                best = candidate  # Found an older one
        return best  # The oldest ready result wins the bus

    def _remember_losers(self, candidates, winner):  # Saves the results that must wait, for the panel
        for candidate in candidates:  # Every ready result
            if candidate is not winner:  # Everyone except the winner
                self.waiting.append((candidate[0], candidate[1], candidate[2]))  # record, tag, value

    def snapshot(self):  # Plain values for the panel: what is on the bus and who is waiting
        sent = None  # Bus idle unless something was broadcast this cycle
        if self.sent is not None:  # Something was broadcast
            record, tag, value = self.sent  # Unpack it
            sent = {"tag": tag, "value": value, "instruction": str(record)}  # e.g. tag "M1", value 6.0
        waiting = []  # Tags that are ready but lost this cycle
        for record, tag, value in self.waiting:  # Each loser
            waiting.append(tag)  # Only the tag is shown, e.g. ["A2"]
        held = []  # Tags held back by an unresolved branch
        for tag in self.held:  # Copy, so the snapshot does not change later
            held.append(tag)
        return {"sent": sent, "waiting": waiting, "held": held}  # Panel: CDB: M1 = 6.0, waiting: A2, held: A1
