# Demo of Member 3's part before integration: python demo_p3.py
# Opens the real main window and runs the REAL memory, load/store buffers, stations and CDB on a small
# load/store program. The cache, branch unit and issue unit are small stand-ins until Members 4, 5 and 1 merge.
# Press "Memory" to open the memory window: bytes 16-23 change from 3.00 to 6.00 in cycle 15.
# Owner: Member 3

from core.cdb import CDB  # Member 2's real CDB (oldest ready result wins)
from core.config import Config  # Defaults: hit latency 1, miss penalty 10, block size 16
from core.engine import Component, Engine  # Real cycle loop
from core.instruction import Instruction  # To write the demo program
from core.load_store import LoadStoreBuffers  # Member 3: buffers
from core.memory import Memory  # Member 3: memory
from core.stations import ReservationStations  # Member 2's real stations (empty in this demo)
from gui.main_window import MainWindow  # The real GUI

# The demo program. The address is given directly (the real issue unit computes offset + base).
# (instruction, effective address, store value)
PROGRAM = [
    (Instruction(0, "L.D", dest="F0", src1="R0", immediate=0, raw="L.D F0, 0(R0)"), 0, None),  # Miss, block 0: 4.00
    (Instruction(1, "L.D", dest="F2", src1="R0", immediate=8, raw="L.D F2, 8(R0)"), 8, None),  # Hit, block 0: 2.00
    (Instruction(2, "S.D", src1="R0", src2="F4", immediate=16, raw="S.D F4, 16(R0)"), 16, 6.0),  # Writes 6.00 at 16-23
    (Instruction(3, "L.D", dest="F6", src1="R0", immediate=16, raw="L.D F6, 16(R0)"), 16, None),  # Clash: waits, reads 6.00
    (Instruction(4, "L.D", dest="F8", src1="R0", immediate=40, raw="L.D F8, 40(R0)"), 40, None),  # Miss, block 2: 10.00
]


class DemoCache(Component):  # Stand-in for Member 4's cache (same two calls): first touch of a block misses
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


class DemoBranch(Component):  # Stand-in for Member 5: there are no branches in this demo
    def can_execute(self, record):
        return True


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


def build(engine):  # Registers the components in the agreed run order (CLAUDE.md); called again on Reset
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", DemoCache(engine))
    engine.add_component("stations", ReservationStations(engine))
    engine.add_component("load_store", LoadStoreBuffers(engine))
    engine.add_component("branch", DemoBranch(engine))
    engine.add_component("cdb", CDB(engine))
    engine.add_component("issue", DemoIssue(engine))


def make_engine():  # Used by main() and by tests/test_member3_panels.py
    return Engine(Config(), [instruction for instruction, _, _ in PROGRAM], build)


def main():  # Opens the window with the program loaded at cycle 0
    window = MainWindow()  # Pink main window with every panel slot
    window.title("Tomasulo Simulator: Member 3 demo (loads, stores, address clash, memory)")
    window.set_engine(make_engine())  # Real engine, cycle 0
    window.mainloop()  # Use Next / Previous / Run to end / Reset / Memory


if __name__ == "__main__":
    main()
