# Cycle loop: runs every component once per cycle in the agreed order and keeps a snapshot of every cycle.
# Owner: Member 3 (Phase 0)

import copy  # deepcopy freezes a snapshot so later cycles cannot change it

from core.instruction import IssuedInstruction  # One record per issue of an instruction

MAX_CYCLES = 10_000  # Safety stop in case a bug makes the program never finish


class Component:  # Base class: every part of the simulator (stations, buffers, cache, ...) inherits from it
    def __init__(self, engine):
        self.engine = engine  # Lets a component reach the config, other components, broadcast() and new_issue()

    # The three phases of one cycle, called in this order (Lectures 11-13: write result, execute, issue)
    def write_result(self, cycle):  # Phase 1: put a finished result on the CDB / write a store to memory
        pass

    def execute(self, cycle):  # Phase 2: start or continue execution, count down remaining cycles
        pass

    def issue(self, cycle):  # Phase 3: accept the next instruction from the queue (only the issue unit uses this)
        pass

    def on_cdb(self, tag, value):  # Called for every CDB broadcast; take the value if waiting for this tag
        pass

    def flush(self, after_issue_no):  # Drop everything issued after a mispredicted branch (issue_no > after_issue_no)
        pass

    def snapshot(self):  # Returns this component's state for the GUI (plain dicts/lists/values)
        return {}

    def is_idle(self):  # True when it holds no unfinished work; the run ends when every component is idle
        return True


class Engine:
    def __init__(self, config, program, build_components):
        self.config = config  # The Config the user entered
        self.program = program  # List of Instruction objects from the parser
        self.build_components = build_components  # Function that creates and registers all components (used again by reset)
        self.reset()  # Start at cycle 0

    def reset(self):  # Back to the state before cycle 1
        self.cycle = 0  # Current clock cycle
        self.components = {}  # name -> Component, in the order they run inside each phase
        self.issued = []  # Every IssuedInstruction so far, in issue order (the status table rows)
        self._next_issue_no = 1  # issue_no given to the next issued instruction
        self._iterations = {}  # instruction index -> times issued so far
        self.cdb_log = []  # (tag, value) broadcasts during the current cycle
        self.build_components(self)  # Each member's component registers itself with add_component
        self.history = [self._take_snapshot()]  # history[n] = state at the end of cycle n (history[0] = start)
        self.view = 0  # Index of the snapshot the GUI is showing (differs from cycle after Previous)

    def add_component(self, name, component):  # Registers a component; registration order = run order in each phase
        self.components[name] = component

    def get(self, name):  # Lets one component find another, e.g. self.engine.get("registers")
        return self.components[name]

    def new_issue(self, instruction):  # Called by the issue stage: makes the record for one issue
        n = self._iterations.get(instruction.index, 0) + 1  # This line's iteration number
        self._iterations[instruction.index] = n  # Remember it for the next time the line is issued
        record = IssuedInstruction(issue_no=self._next_issue_no, instruction=instruction,
                                   iteration=n, issue_cycle=self.cycle)  # Issued in the current cycle
        self._next_issue_no += 1  # Next issue gets the next number
        self.issued.append(record)  # Add a row to the status table
        return record  # The issue stage stores this in the station it issues to

    def broadcast(self, tag, value):  # Puts one result on the CDB: every component gets it
        self.cdb_log.append((tag, value))  # Recorded so the GUI can show what was on the bus this cycle
        for component in self.components.values():
            component.on_cdb(tag, value)  # Only components waiting for this tag will keep the value

    def flush(self, after_issue_no):  # Removes everything issued after a mispredicted branch
        for record in self.issued:
            if record.issue_no > after_issue_no and not record.finished:
                record.flushed = True  # Kept in the status table but marked as flushed
        for component in self.components.values():
            component.flush(after_issue_no)  # Each component clears its own entries

    @property
    def finished(self):  # The run is over when every component has no work left
        return all(c.is_idle() for c in self.components.values())

    def step(self):  # Runs exactly one cycle; returns False if the program had already finished
        if self.finished:
            return False
        if self.cycle >= MAX_CYCLES:  # Protects the GUI from an endless loop caused by a bug
            raise RuntimeError(f"Stopped after {MAX_CYCLES} cycles: the program never finished")
        self.cycle += 1  # Move the clock forward
        self.cdb_log = []  # Nothing on the bus yet this cycle
        for phase in ("write_result", "execute", "issue"):  # Agreed order inside one cycle
            for component in self.components.values():
                getattr(component, phase)(self.cycle)  # e.g. component.write_result(self.cycle)
        self.history.append(self._take_snapshot())  # Save the end-of-cycle state
        self.view = self.cycle  # The GUI now shows the newest cycle
        return True

    def run(self):  # Runs until the program finishes (the "Run to end" button)
        while self.step():
            pass
        self.view = self.cycle  # Show the final cycle

    # GUI navigation: Previous/Next only move through saved snapshots, nothing is recomputed
    def next(self):  # "Next cycle" button
        if self.view < self.cycle:  # We went back with Previous: just show the next saved snapshot
            self.view += 1
        else:
            self.step()  # Already at the newest cycle: simulate a new one
        return self.current()

    def previous(self):  # "Previous cycle" button
        if self.view > 0:
            self.view -= 1
        return self.current()

    def current(self):  # Snapshot the GUI should draw now
        return self.history[self.view]

    def _take_snapshot(self):  # Copies the whole state at this moment
        return copy.deepcopy({
            "cycle": self.cycle,  # Clock cycle of this snapshot
            "issued": self.issued,  # Status table rows
            "cdb": self.cdb_log,  # What was broadcast this cycle
            "finished": self.finished,  # Lets the GUI disable Next/Run at the end
            "components": {name: c.snapshot() for name, c in self.components.items()},  # Each panel reads its own entry
        })
