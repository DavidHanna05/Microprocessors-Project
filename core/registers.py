# Integer (R0-R31) and FP (F0-F31) register files with Qi tags, preload, checkpoint/restore.
# Owner: Member 4
#
# Each register holds a value and a Qi field (Tomasulo's "register status"):
#   qi = None   -> the value is ready and can be read
#   qi = "M1"   -> station M1 will produce this register's next value (register renaming)

from core.engine import Component  # Every part of the simulator inherits Component
from core.instruction import register_file_of  # "F4" -> "F", "R1" -> "R"

NUM_REGS = 32  # R0-R31 and F0-F31


class RegisterFiles(Component):  # The integer and FP register files together
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        self.int_regs = {f"R{i}": {"value": 0, "qi": None} for i in range(NUM_REGS)}  # R0..R31, all 0
        self.fp_regs = {f"F{i}": {"value": 0.0, "qi": None} for i in range(NUM_REGS)}  # F0..F31, all 0.0
        for reg, value in engine.config.int_registers.items():  # User preload, e.g. {"R2": 32}
            self.write(reg, value)  # write() converts to int and ignores R0
        for reg, value in engine.config.fp_registers.items():  # User preload, e.g. {"F4": 2.5}
            self.write(reg, value)  # write() converts to float
        self.checkpoints = {}  # id -> {"qi": {register: qi}, "arrived": {register: value}} (one per unresolved branch)
        self.next_checkpoint_id = 1  # Id given to the next checkpoint

    def _entry(self, reg):  # The {"value", "qi"} dict of a register; ValueError if it does not exist
        name = str(reg).strip().upper()  # Names are case-insensitive: "f2" -> "F2"
        regs = self.fp_regs if name and register_file_of(name) == "F" else self.int_regs  # Pick the file by first letter
        if name not in regs:  # e.g. "F32", "X1", "R-1"
            raise ValueError(f"Unknown register {reg} (use R0-R31 or F0-F31)")
        return name, regs[name]  # Uppercased name and its entry

    @staticmethod
    def _convert(name, value):  # R registers hold ints, F registers hold floats
        return float(value) if name[0] == "F" else int(value)

    def read(self, reg):  # -> (value, qi); qi is a tag string, or None when the value is ready
        name, entry = self._entry(reg)  # Find the register
        if name == "R0":  # R0 is always 0 and always ready
            return 0, None
        return entry["value"], entry["qi"]

    def set_qi(self, reg, tag):  # Issue: station `tag` will write this register (renaming removes WAR/WAW)
        name, entry = self._entry(reg)  # Find the register
        if name == "R0":  # R0 is never written, so nothing may wait on it
            return
        entry["qi"] = tag  # The newest writer wins; older writers' tags are forgotten

    def write(self, reg, value):  # Sets a value directly (preload, GUI edits); qi is not changed
        name, entry = self._entry(reg)  # Find the register
        if name == "R0":  # Writes to R0 are ignored
            return
        entry["value"] = self._convert(name, value)  # int for R, float for F

    def on_cdb(self, tag, value):  # A result on the CDB: registers waiting for this tag take it
        for regs in (self.int_regs, self.fp_regs):  # Both register files
            for name, entry in regs.items():
                if entry["qi"] == tag:  # Only if THIS tag is still the newest writer (WAW fix)
                    entry["value"] = self._convert(name, value)  # int for R, float for F
                    entry["qi"] = None  # The value is ready now
        for saved in self.checkpoints.values():  # Saved Qi tables must forget finished tags too
            for name, qi in saved["qi"].items():
                if qi == tag:  # This register was waiting for tag when the branch issued
                    saved["qi"][name] = None  # A restore must not bring back a finished tag
                    saved["arrived"][name] = self._convert(name, value)  # Keep the value it was waiting for

    # ---------- branch checkpoints (Qi table only) ----------
    # Wrong-path instructions never write values, so only Qi needs saving and restoring.

    def checkpoint(self):  # A branch issues: save every register's Qi; returns the checkpoint id
        cid = self.next_checkpoint_id  # New unique id
        self.next_checkpoint_id += 1  # Ids only grow, so a bigger id = a newer branch
        qi = {name: e["qi"] for regs in (self.int_regs, self.fp_regs) for name, e in regs.items()}  # Copy of Qi only
        self.checkpoints[cid] = {"qi": qi, "arrived": {}}  # arrived: values that came on the CDB after the save
        return cid

    def restore(self, cid):  # Misprediction: put the saved Qi table back
        if cid not in self.checkpoints:  # Unknown or already dropped: nothing to do
            return
        saved = self.checkpoints[cid]  # The Qi table saved when the branch issued
        for regs in (self.int_regs, self.fp_regs):  # Both register files
            for name, entry in regs.items():
                entry["qi"] = saved["qi"][name]  # Back to the right-path writer (or None)
                if name in saved["arrived"]:  # Its right-path result came while the wrong path had renamed it
                    entry["value"] = saved["arrived"][name]  # So the register gets that result now
        for other in [c for c in self.checkpoints if c >= cid]:  # This one and newer ones (wrong-path branches)
            del self.checkpoints[other]

    def drop_checkpoint(self, cid):  # Branch predicted correctly: the checkpoint is not needed
        self.checkpoints.pop(cid, None)  # pop with a default: unknown id does nothing

    def flush(self, after_issue_no):  # Nothing to do: the branch unit restores a register checkpoint
        pass

    def is_idle(self):  # Registers never hold unfinished work
        return True

    def snapshot(self):  # Plain data for the registers panel, in register-number order
        return {
            "int": [{"name": name, "value": e["value"], "qi": e["qi"]} for name, e in self.int_regs.items()],  # R0..R31
            "fp": [{"name": name, "value": e["value"], "qi": e["qi"]} for name, e in self.fp_regs.items()],  # F0..F31
            "checkpoints": len(self.checkpoints),  # How many branches are still unresolved
        }
