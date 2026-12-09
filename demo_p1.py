# Demo of Member 1's part before integration: python demo_p1.py
# Opens the real main window with the brief's example loop loaded and runs the REAL parser, issue unit,
# stations, CDB, load/store buffers and memory. The registers and branch unit (Member 4) are small
# stand-ins until their code is merged; the cache stand-in is Member 3's DemoCache.
# "Load program" works too: pick any .txt program (a bad line shows the parser's error message).
# Owner: Member 1

import os  # Path to the example program

from core.cdb import CDB  # Member 2: one broadcast per cycle, oldest first
from core.config import Config  # Latencies, station sizes, register preload
from core.engine import Component, Engine  # Real cycle loop
from core.issue import IssueUnit  # Member 1: the REAL issue unit
from core.load_store import LoadStoreBuffers  # Member 3: buffers and address clashes
from core.memory import Memory  # Member 3: memory with the 10 default doubles
from core.parser import parse_program  # Member 1: the REAL parser
from core.stations import ReservationStations  # Member 2: A, M and I stations
from demo_p3 import DemoCache  # Member 3's cache stand-in (first touch of a block misses)
from gui.main_window import MainWindow  # The real GUI

EXAMPLE = os.path.join(os.path.dirname(__file__), "tests", "programs", "example_loop.txt")  # The brief's loop


class DemoRegisters(Component):  # Stand-in for Member 4's register files (same method names)
    def __init__(self, engine):
        super().__init__(engine)
        self.regs = {}  # name -> {"value", "qi"}
        for i in range(32):
            self.regs[f"R{i}"] = {"value": engine.config.int_registers.get(f"R{i}", 0), "qi": None}
            self.regs[f"F{i}"] = {"value": engine.config.fp_registers.get(f"F{i}", 0.0), "qi": None}
        self.checkpoints = {}  # id -> {register: qi} saved when a branch issues
        self.next_id = 1

    def read(self, reg):  # -> (value, qi)
        if reg == "R0":  # Always 0 and ready
            return 0, None
        return self.regs[reg]["value"], self.regs[reg]["qi"]

    def set_qi(self, reg, tag):  # Renaming at issue
        if reg != "R0":
            self.regs[reg]["qi"] = tag

    def on_cdb(self, tag, value):  # Registers waiting for this tag take the value
        for entry in self.regs.values():
            if entry["qi"] == tag:
                entry["value"], entry["qi"] = value, None
        for saved in self.checkpoints.values():  # A restore must not bring back a finished tag
            for reg, qi in saved.items():
                if qi == tag:
                    saved[reg] = None

    def checkpoint(self):  # Branch issued: save every Qi
        cid = self.next_id
        self.next_id += 1
        self.checkpoints[cid] = {reg: entry["qi"] for reg, entry in self.regs.items()}
        return cid

    def restore(self, cid):  # Misprediction: Qi table back to the branch's issue
        for reg, qi in self.checkpoints.pop(cid).items():
            self.regs[reg]["qi"] = qi

    def drop_checkpoint(self, cid):  # Correct prediction: not needed any more
        self.checkpoints.pop(cid, None)


class DemoBranch(Component):  # Stand-in for Member 4's branch unit: one B station + one 2-bit counter
    def __init__(self, engine):
        super().__init__(engine)
        self.counter = 3  # 2-bit counter, starts at 11 = strongly taken (clarification 7)
        self.entry = None  # The branch in the B station, or None
        self.free_from = 0  # Cycle the station can take a new branch

    def has_free(self, cycle):
        return self.entry is None and cycle >= self.free_from

    def predict(self, index):  # True = taken (states 10 and 11)
        return self.counter >= 2

    def accept(self, record, vj, vk, qj, qk, predicted_taken, checkpoint_id, cycle):
        self.entry = {"record": record, "vj": vj, "vk": vk, "qj": qj, "qk": qk, "arrival": cycle,
                      "predicted": predicted_taken, "checkpoint": checkpoint_id, "remaining": None}
        return "B1"

    def on_cdb(self, tag, value):  # Operands arriving from the CDB
        if self.entry is None:
            return
        if self.entry["qj"] == tag:
            self.entry["vj"], self.entry["qj"], self.entry["arrival"] = value, None, self.engine.cycle
        if self.entry["qk"] == tag:
            self.entry["vk"], self.entry["qk"], self.entry["arrival"] = value, None, self.engine.cycle

    def execute(self, cycle):  # Like an integer station: start when both operands are here
        e = self.entry
        if e is None or e["record"].exec_end is not None:
            return
        if e["remaining"] is None:
            if e["qj"] or e["qk"] or e["arrival"] >= cycle:  # Waiting, or the value arrived this cycle
                return
            e["record"].exec_start = cycle
            e["remaining"] = self.engine.config.latency_of(e["record"].instruction.opcode)
        e["remaining"] -= 1
        if e["remaining"] == 0:
            e["record"].exec_end = cycle

    def write_result(self, cycle):  # Resolve the cycle after execution ends
        e = self.entry
        if e is None or e["record"].exec_end is None or e["record"].exec_end >= cycle:
            return
        record, instruction = e["record"], e["record"].instruction
        other = e["vk"] if instruction.src2 else 0  # BEQZ/BNEZ compare with 0
        taken = (e["vj"] == other) if instruction.opcode in ("BEQ", "BEQZ") else (e["vj"] != other)
        record.write_cycle = cycle
        self.counter = min(3, self.counter + 1) if taken else max(0, self.counter - 1)  # 2-bit update
        registers = self.engine.get("registers")
        if taken == e["predicted"]:
            registers.drop_checkpoint(e["checkpoint"])
        else:  # Wrong guess: flush, restore the Qi table, issue from the right line
            self.engine.flush(record.issue_no)
            registers.restore(e["checkpoint"])
            self.engine.get("issue").redirect(instruction.target_index if taken else instruction.index + 1)
        self.entry, self.free_from = None, cycle + 1

    def can_execute(self, record):  # "May WRITE": not while an older branch is unresolved
        return self.entry is None or self.entry["record"].issue_no >= record.issue_no

    def is_idle(self):
        return self.entry is None


def build(engine):  # Same order as core/simulator.py will use (CLAUDE.md); called again on Reset
    engine.add_component("registers", DemoRegisters(engine))
    engine.add_component("memory", Memory(engine))
    engine.add_component("cache", DemoCache(engine))
    engine.add_component("stations", ReservationStations(engine))
    engine.add_component("load_store", LoadStoreBuffers(engine))
    engine.add_component("branch", DemoBranch(engine))
    engine.add_component("cdb", CDB(engine))
    engine.add_component("issue", IssueUnit(engine))


CONFIG = Config(fp_registers={"F4": 2.0, "F6": 1.0})  # Loop computes x*2 + 1 for each array element


def make_engine(text):  # Program text -> engine at cycle 0 (also used by the Load program button)
    return Engine(CONFIG, parse_program(text), build)


def main():
    window = MainWindow()
    window.title("Tomasulo Simulator: Member 1 demo (parser, issue unit, program panel)")
    window.on_load = make_engine  # "Load program" now works with any .txt file
    with open(EXAMPLE) as f:
        window.set_engine(make_engine(f.read()))  # Start with the brief's loop loaded
    window.mainloop()  # Use Next / Previous / Run to end / Reset


if __name__ == "__main__":
    main()
