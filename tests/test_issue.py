# Tests for the issue unit (Member 1, steps 3-4), using small fake components so it runs alone.
# Run: python -m unittest discover -s tests -t .

import unittest

from core.config import Config  # Default configuration
from core.engine import Component, Engine  # Real engine: new_issue gives the status table records
from core.issue import IssueUnit  # Class under test
from core.parser import parse_program  # Builds the programs


class FakeRegisters(Component):  # Register file: value + Qi per register
    def __init__(self, engine):
        super().__init__(engine)
        self.regs = {}  # name -> [value, qi]
        self.checkpoints = 0  # How many checkpoints were taken

    def read(self, reg):
        if reg == "R0":  # R0 is always 0 and ready
            return 0, None
        value, qi = self.regs.get(reg, [0, None])
        return value, qi

    def set_qi(self, reg, tag):
        if reg != "R0":
            self.regs.setdefault(reg, [0, None])[1] = tag

    def checkpoint(self):
        self.checkpoints += 1
        return self.checkpoints


class FakeStations(Component):  # A/M/I stations with a fixed number of entries per kind
    def __init__(self, engine, size=2):
        super().__init__(engine)
        self.size = size  # Entries per kind
        self.used = {}  # kind letter -> entries taken
        self.accepted = []  # (tag, vj, vk, qj, qk) for every accept

    def has_free(self, kind, cycle):
        return self.used.get(kind.value, 0) < self.size

    def accept(self, record, vj, vk, qj, qk, cycle):
        letter = record.instruction.station_kind.value
        self.used[letter] = self.used.get(letter, 0) + 1
        tag = f"{letter}{self.used[letter]}"
        self.accepted.append((tag, vj, vk, qj, qk))
        return tag


class FakeLoadStore(Component):  # Load/store buffers: free unless `full`, clash on addresses in `clash`
    def __init__(self, engine):
        super().__init__(engine)
        self.full = False
        self.clash = set()
        self.accepted = []  # (tag, address, v, q)

    def has_free(self, instruction, cycle):
        return not self.full

    def can_issue(self, instruction, address, cycle):
        return not self.full and address not in self.clash

    def accept(self, record, address, v, q, cycle):
        tag = f"{record.instruction.station_kind.value}{len(self.accepted) + 1}"
        self.accepted.append((tag, address, v, q))
        return tag


class FakeBranch(Component):  # Branch unit that always predicts `taken`
    def __init__(self, engine):
        super().__init__(engine)
        self.taken = True
        self.accepted = []  # (tag, vj, vk, qj, qk, predicted, checkpoint)

    def has_free(self, cycle):
        return True

    def predict(self, index):
        return self.taken

    def accept(self, record, vj, vk, qj, qk, predicted_taken, checkpoint_id, cycle):
        self.accepted.append(("B1", vj, vk, qj, qk, predicted_taken, checkpoint_id))
        return "B1"


def build(engine):  # Registers the fakes and the real issue unit
    engine.add_component("registers", FakeRegisters(engine))
    engine.add_component("stations", FakeStations(engine))
    engine.add_component("load_store", FakeLoadStore(engine))
    engine.add_component("branch", FakeBranch(engine))
    engine.add_component("issue", IssueUnit(engine))


class IssueTestCase(unittest.TestCase):
    def make(self, text):  # Engine with the fakes for this program
        self.engine = Engine(Config(), parse_program(text), build)
        self.issue = self.engine.get("issue")
        self.regs = self.engine.get("registers")

    def cycle(self, n):  # Runs only the issue phase of cycle n
        self.engine.cycle = n
        self.issue.issue(n)


class TestAluIssue(IssueTestCase):  # Step 3
    def test_tags_q_fields_and_renaming(self):
        self.make("MUL.D F2, F0, F4\nADD.D F6, F2, F8\nADD.D F2, F6, F6\n")
        self.regs.regs["F4"] = [2.5, None]  # Ready value
        for n in (1, 2, 3):
            self.cycle(n)
        stations = self.engine.get("stations").accepted
        self.assertEqual(stations[0], ("M1", 0, 2.5, None, None))  # Both sources ready: values in V
        self.assertEqual(stations[1], ("A1", None, 0, "M1", None))  # RAW on F2: waits for tag M1
        self.assertEqual(stations[2], ("A2", None, None, "A1", "A1"))  # Both sources wait for A1
        self.assertEqual(self.regs.regs["F2"][1], "A2")  # WAW: F2 now waits for the newest writer
        self.assertEqual([r.tag for r in self.engine.issued], ["M1", "A1", "A2"])
        self.assertEqual([r.issue_cycle for r in self.engine.issued], [1, 2, 3])

    def test_addi_reads_old_value_before_renaming(self):
        self.make("ADDI R1, R0, #0\nADDI R1, R1, #8\n")
        self.cycle(1)
        self.cycle(2)
        stations = self.engine.get("stations").accepted
        self.assertEqual(stations[0], ("I1", 0, None, None, None))  # R0 = 0, ready
        self.assertEqual(stations[1], ("I2", None, None, "I1", None))  # Reads R1 = I1 (the OLD producer)
        self.assertEqual(self.regs.regs["R1"][1], "I2")  # Then R1 is renamed to I2

    def test_in_order_stall_when_full(self):
        self.make("ADD.D F0, F1, F2\nADD.D F3, F1, F2\nADD.D F4, F1, F2\nMUL.D F5, F1, F2\n")
        for n in (1, 2, 3):
            self.cycle(n)
        self.assertEqual(len(self.engine.issued), 2)  # Only 2 A stations: third ADD.D stalls
        self.assertEqual(self.issue.stall_reason, "no free A station")
        self.assertEqual(self.issue.pc, 2)  # MUL.D behind it does NOT issue (FIFO), even though M is free
        self.engine.get("stations").used["A"] = 1  # A station freed
        self.cycle(4)
        self.assertEqual(self.engine.issued[-1].instruction.opcode, "ADD.D")
        self.assertIsNone(self.issue.stall_reason)


class TestMemoryAndBranches(IssueTestCase):  # Step 4 and branches
    def test_load_waits_for_base_then_computes_address(self):
        self.make("L.D F0, 8(R1)\n")
        self.regs.regs["R1"] = [0, "I1"]  # R1 still being computed
        self.cycle(1)
        self.assertEqual(self.engine.issued, [])  # Stalled
        self.assertIn("base register R1 not ready", self.issue.stall_reason)
        self.regs.regs["R1"] = [16, None]  # I1 broadcast R1 = 16
        self.cycle(2)
        self.assertEqual(self.engine.get("load_store").accepted, [("L1", 24, None, None)])  # 8 + 16
        self.assertEqual(self.regs.regs["F0"][1], "L1")  # Load renames its destination

    def test_store_value_tag_and_clash(self):
        self.make("S.D F2, 0(R1)\n")
        self.regs.regs["F2"] = [0.0, "M1"]  # Value not ready: store carries the tag
        load_store = self.engine.get("load_store")
        load_store.clash.add(0)  # An older access uses address 0
        self.cycle(1)
        self.assertEqual(self.issue.stall_reason, "address clash at 0")
        load_store.clash.clear()
        self.cycle(2)
        self.assertEqual(load_store.accepted, [("S1", 0, None, "M1")])
        self.assertNotIn("F2", [r for r, (v, q) in self.regs.regs.items() if q == "S1"])  # Stores rename nothing

    def test_full_buffer_message(self):
        self.make("L.D F0, 0(R1)\n")
        self.engine.get("load_store").full = True
        self.cycle(1)
        self.assertEqual(self.issue.stall_reason, "no free L buffer")

    def test_branch_follows_prediction_and_redirect(self):
        self.make("LOOP: ADDI R1, R1, #8\nBNE R1, R2, LOOP\nADD.D F0, F1, F2\n")
        self.cycle(1)  # ADDI
        self.cycle(2)  # BNE predicted taken
        branch = self.engine.get("branch").accepted[0]
        self.assertEqual(branch, ("B1", None, 0, "I1", None, True, 1))  # Waits for R1, R2 ready, checkpoint 1
        self.assertEqual(self.issue.pc, 0)  # Jumped back to LOOP
        self.cycle(3)
        self.assertEqual(self.engine.issued[-1].iteration, 2)  # Second iteration of ADDI
        self.issue.redirect(2)  # Branch unit found a misprediction
        self.cycle(4)
        self.assertEqual(self.engine.issued[-1].instruction.opcode, "ADD.D")
        self.assertTrue(self.issue.is_idle())

    def test_branch_predicted_not_taken(self):
        self.make("BEQZ R1, END\nADDI R1, R1, #1\nEND:\n")
        self.engine.get("branch").taken = False
        self.cycle(1)
        self.assertEqual(self.issue.pc, 1)  # Falls through
        self.assertIsNone(self.engine.get("branch").accepted[0][2])  # BEQZ: no second operand

    def test_snapshot(self):
        self.make("LOOP: L.D F0, 0(R1)\nADDI R1, R1, #8\n")
        self.cycle(1)
        snap = self.issue.snapshot()
        self.assertEqual(snap["pc"], 1)
        self.assertEqual(snap["program"][0], {"index": 0, "label": "LOOP", "text": "L.D F0, 0(R1)"})
        self.assertEqual(snap["queue"], ["ADDI R1, R1, #8"])
        self.assertEqual(snap["last_issued"], "L.D F0, 0(R1)")


if __name__ == "__main__":
    unittest.main()
