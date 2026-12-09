# Code view, instruction queue and instruction status table.
# Owner: Member 1
# Preview without the rest of the program: python -m gui.panels.program_panel

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview: the table widget

from gui.panel import ACCENT, ROW_BUSY, Panel, apply_theme  # Shared base class and pink theme

FLUSHED = "#adb5bd"  # Grey text for instructions removed after a wrong branch prediction

# Code listing columns: (key, heading, width)
CODE_COLUMNS = [("pc", "", 25), ("index", "#", 30), ("label", "Label", 60), ("text", "Instruction", 180)]

# Instruction status table columns, like Lecture 13: (key, heading, width)
STATUS_COLUMNS = [("iteration", "Iter.", 45), ("instruction", "Instruction", 180), ("tag", "Station", 60),
                  ("issue", "Issue", 50), ("execute", "Execute", 80), ("write", "Write", 50)]


class ProgramPanel(Panel):  # Shows the issue unit's snapshot (core/issue.py) and snapshot["issued"]
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        top = tk.Frame(self)  # Code listing on the left, queue on the right
        top.pack(fill="x")
        self.code = self._make_table(top, "Program (▶ = next to issue)", CODE_COLUMNS, 8, side="left")
        self.code.tag_configure("next", background=ROW_BUSY)  # The instruction at the PC
        queue_frame = tk.LabelFrame(top, text="Instruction queue")  # Waiting instructions, head first
        queue_frame.pack(side="left", fill="both", expand=True, padx=4, pady=2)
        self.queue = tk.Listbox(queue_frame, height=6, font=("Consolas", 10), activestyle="none")  # One line each
        self.queue.pack(fill="both", expand=True)
        self.state_label = tk.Label(queue_frame, text="", anchor="w", fg=ACCENT, font=("Consolas", 10, "bold"),
                                    wraplength=260, justify="left")  # "Issued: ..." or "Stalled: ..."
        self.state_label.pack(fill="x")
        self.status = self._make_table(self, "Instruction status", STATUS_COLUMNS, 8)  # Lecture 13 table
        self.status.tag_configure("flushed", foreground=FLUSHED)  # Greyed rows

    def _make_table(self, parent, title, columns, height, side="top"):  # Empty table with a title frame and scrollbar
        frame = tk.LabelFrame(parent, text=title)
        frame.pack(side=side, fill="both", expand=True, padx=4, pady=2)
        keys = [key for key, heading, width in columns]  # Column ids
        table = ttk.Treeview(frame, columns=keys, show="headings", height=height)  # "headings": no tree column
        for key, heading, width in columns:
            table.heading(key, text=heading)  # Title at the top of the column
            table.column(key, width=width, anchor="w" if key in ("text", "instruction") else "center")
        scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)  # Long programs / long runs
        table.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        issue = snapshot["components"].get("issue") or {}  # Missing in pipeline mode, {} from demo stand-ins
        if "program" in issue:  # Only the real issue unit (core/issue.py) provides the code listing
            self._render_code(issue)
            self._render_queue(issue)
        self._render_status(snapshot.get("issued", []))  # Missing in pipeline mode / fake engines: empty table

    def _render_code(self, issue):  # Code listing with the PC row highlighted
        self.code.delete(*self.code.get_children())  # Remove last cycle's rows
        for row in issue["program"]:
            is_next = row["index"] == issue["pc"]  # Copied comparison: which row the PC points to
            values = ["▶" if is_next else "", row["index"], row["label"] or "", row["text"]]
            item = self.code.insert("", "end", values=values, tags=["next"] if is_next else [])
            if is_next:
                self.code.see(item)  # Keep the next instruction visible

    def _render_queue(self, issue):  # Waiting instructions and what happened at issue this cycle
        self.queue.delete(0, "end")
        for text in issue["queue"]:  # Head of the queue first
            self.queue.insert("end", text)
        if issue["last_issued"]:
            text = "Issued: " + issue["last_issued"]
        elif issue["stall_reason"]:
            text = "Stalled: " + issue["stall_reason"]  # e.g. "Stalled: no free M station"
        elif not issue["queue"]:
            text = "Queue empty"
        else:
            text = ""
        self.state_label.config(text=text)

    def _render_status(self, issued):  # One row per issue, like the Lecture 13 table
        self.status.delete(*self.status.get_children())
        last = None
        for record in issued:  # IssuedInstruction copies saved in the snapshot
            values = [record.iteration, record.instruction.raw, record.tag or "",
                      self._cell(record.issue_cycle), self._execute(record), self._cell(record.write_cycle)]
            last = self.status.insert("", "end", values=values, tags=["flushed"] if record.flushed else [])
        if last is not None:
            self.status.see(last)  # Scroll to the newest instruction

    def _execute(self, record):  # "2…9" like the lecture; "2…" while still running; "10" for one cycle
        if record.exec_start is None:
            return ""
        if record.exec_end is None:
            return f"{record.exec_start}…"
        if record.exec_end == record.exec_start:
            return str(record.exec_end)
        return f"{record.exec_start}…{record.exec_end}"

    def _cell(self, value):  # Empty cell instead of the word None
        return "" if value is None else str(value)


def preview_snapshot():  # Fake snapshot: the brief's loop, a few cycles in
    from core.instruction import IssuedInstruction  # Only needed for the preview
    from core.parser import parse_program
    program = parse_program("ADDI R1, R0, #0\nADDI R2, R0, #32\nLOOP:\nL.D F0, 0(R1)\nMUL.D F2, F0, F4\n"
                            "ADD.D F2, F2, F6\nS.D F2, 0(R1)\nADDI R1, R1, #8\nBNE R1, R2, LOOP\n")
    issued = [IssuedInstruction(1, program[0], 1, "I1", 1, 2, 2, 3),
              IssuedInstruction(2, program[1], 1, "I2", 2, 3, 3, 4),
              IssuedInstruction(3, program[2], 1, "L1", 4, 5, 16, None),
              IssuedInstruction(4, program[3], 1, "M1", 5)]
    issued.append(IssuedInstruction(5, program[4], 1, "A1", 6, flushed=True))  # Made-up flushed row
    return {"cycle": 6, "issued": issued, "components": {"issue": {
        "pc": 4, "program": [{"index": i.index, "label": i.label, "text": i.raw} for i in program],
        "queue": [i.raw for i in program[4:]], "stall_reason": "no free A station", "last_issued": None}}}


if __name__ == "__main__":  # Only runs when this file is started directly (the preview), not on import
    root = tk.Tk()
    apply_theme(root)  # Same pink look as the main window
    root.title("Program panel preview (fake snapshot)")
    panel = ProgramPanel(root)
    panel.pack(fill="both", expand=True, padx=6, pady=6)
    panel.render(preview_snapshot())
    root.mainloop()
