# Demo window for Member 3's part: runs a small load/store program cycle by cycle with the real Engine,
# our real Memory and LoadStoreBuffers, and simple stand-ins for the parts other members have not pushed yet.
# Run from the project folder:  python -m tests.demo_load_store_gui
# (Not a unittest file: its name does not start with test_, so "unittest discover" skips it.)

import tkinter as tk  # Python's built-in GUI library

from core.config import Config  # Default settings: hit latency 1, miss penalty 10, block size 16
from core.engine import Component, Engine  # The real cycle loop
from core.instruction import Instruction  # To write the demo program
from core.load_store import LoadStoreBuffers  # Our buffers
from core.memory import Memory  # Our memory
from gui.panels.buffers_panel import BuffersPanel  # Our panel
from gui.panels.memory_window import MemoryWindow  # Our window

# The demo program. The address is given directly (the real issue unit computes offset + base).
# (instruction, effective address, store value)
PROGRAM = [
    (Instruction(0, "L.D", dest="F0", src1="R0", immediate=0, raw="L.D F0, 0(R0)"), 0, None),  # Miss, block 0: 4.0
    (Instruction(1, "L.D", dest="F2", src1="R0", immediate=8, raw="L.D F2, 8(R0)"), 8, None),  # Hit, block 0: 2.0
    (Instruction(2, "S.D", src1="R0", src2="F4", immediate=16, raw="S.D F4, 16(R0)"), 16, 6.0),  # Writes 6.0 at 16-23
    (Instruction(3, "L.D", dest="F6", src1="R0", immediate=16, raw="L.D F6, 16(R0)"), 16, None),  # Clash: waits, reads 6.0
    (Instruction(4, "L.D", dest="F8", src1="R0", immediate=40, raw="L.D F8, 40(R0)"), 40, None),  # Block 2: 10.0
]


class DemoCache(Component):  # Stand-in for Member 4's cache: first touch of a block misses, later ones hit
    def __init__(self, engine):
        super().__init__(engine)
        self.blocks = set()  # Block numbers already in the cache (no size limit or LRU in this stand-in)

    def access(self, addr, size):  # Counted access at the start of a load/store
        config = self.engine.config
        cycles, results = 0, []
        for block in range(addr // config.block_size, (addr + size - 1) // config.block_size + 1):  # Blocks touched
            hit = block in self.blocks
            cycles += config.cache_hit_latency + (0 if hit else config.cache_miss_penalty)
            results.append((block, "hit" if hit else "miss"))
            self.blocks.add(block)  # Now it is in the cache
        return self.engine.get("memory").read_bytes(addr, size), cycles, results

    def write(self, addr, data):  # Store's write in its write cycle: write-through to memory
        self.engine.get("memory").write_bytes(addr, data)


class DemoBranch(Component):  # Stand-in for Member 5: there are no branches in the demo
    def can_execute(self, record):
        return True


class DemoCDB(Component):  # Stand-in for Member 2's CDB: broadcasts the oldest ready load
    def write_result(self, cycle):
        ready = self.engine.get("load_store").ready_results(cycle)  # [(record, tag, value), ...]
        if ready:
            record, tag, value = min(ready, key=lambda item: item[0].issue_no)  # Oldest wins
            self.engine.broadcast(tag, value)
            record.write_cycle = cycle
            self.engine.get("load_store").release(tag, cycle)


class DemoIssue(Component):  # Stand-in for Member 1's issue unit: one load/store per cycle, in order
    def __init__(self, engine):
        super().__init__(engine)
        self.pc = 0  # Next instruction to issue

    def issue(self, cycle):
        if self.pc >= len(PROGRAM):  # Everything issued
            return
        instruction, address, value = PROGRAM[self.pc]
        buffers = self.engine.get("load_store")
        if not buffers.can_issue(instruction, address, cycle):  # No free buffer or address clash: stall
            return
        record = self.engine.new_issue(instruction)  # New status-table row
        record.tag = buffers.accept(record, address, value, None, cycle)  # Into a buffer
        self.pc += 1

    def is_idle(self):
        return self.pc >= len(PROGRAM)


def build(engine):  # Registers the components in the agreed run order
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", DemoCache(engine))
    engine.add_component("load_store", LoadStoreBuffers(engine))
    engine.add_component("branch", DemoBranch(engine))
    engine.add_component("cdb", DemoCDB(engine))
    engine.add_component("issue", DemoIssue(engine))


def make_engine():  # Used by the window below and by the panel tests
    return Engine(Config(), [instruction for instruction, _, _ in PROGRAM], build)


class DemoWindow(tk.Tk):  # Buttons + status table + our buffers panel; "Memory" opens our memory window
    def __init__(self):
        super().__init__()
        self.title("Member 3 demo: load/store buffers and memory")
        self.engine = make_engine()
        self.memory_window = None  # Opened with the Memory button

        bar = tk.Frame(self)  # Top bar
        bar.pack(fill="x", padx=8, pady=6)
        for text, command in [("Previous", self.engine.previous), ("Next", self.engine.next),
                              ("Run to end", self.engine.run), ("Reset", self.engine.reset)]:
            tk.Button(bar, text=text, command=lambda c=command: self._press(c)).pack(side="left", padx=2)
        tk.Button(bar, text="Memory", command=self._open_memory).pack(side="left", padx=10)
        self.cycle_label = tk.Label(bar, font=("TkDefaultFont", 11, "bold"))
        self.cycle_label.pack(side="left", padx=10)

        self.status = tk.Text(self, height=7, width=70, font=("Consolas", 10))  # Simple status table
        self.status.pack(fill="x", padx=8)
        self.buffers_panel = BuffersPanel(self)
        self.buffers_panel.pack(fill="both", expand=True, padx=8, pady=6)
        self.render_all()

    def _press(self, command):  # Every button: do the action, then redraw
        command()
        self.render_all()

    def _open_memory(self):
        if self.memory_window is None or not self.memory_window.winfo_exists():
            self.memory_window = MemoryWindow(self, self.engine, self.render_all)
        self.render_all()

    def render_all(self):  # Draw the snapshot the engine is showing now
        snapshot = self.engine.current()
        self.cycle_label.config(text=f"Cycle {snapshot['cycle']}" + ("  (finished)" if snapshot["finished"] else ""))
        lines = [f"{'Instruction':<18}{'Issue':>6}{'Exec start':>12}{'Exec end':>10}{'Write':>7}"]
        for record in snapshot["issued"]:
            cells = [record.issue_cycle, record.exec_start, record.exec_end, record.write_cycle]
            cells = ["" if c is None else c for c in cells]
            lines.append(f"{str(record.instruction):<18}{cells[0]:>6}{cells[1]:>12}{cells[2]:>10}{cells[3]:>7}")
        self.status.delete("1.0", "end")
        self.status.insert("1.0", "\n".join(lines))
        self.buffers_panel.render(snapshot)
        if self.memory_window is not None and self.memory_window.winfo_exists():
            self.memory_window.render(snapshot)


if __name__ == "__main__":  # Only when run directly, not when imported by a test
    DemoWindow().mainloop()
