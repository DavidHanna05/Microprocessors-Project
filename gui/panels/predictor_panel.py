# Branch predictor states and flush log.
# Owner: Member 4 (moved from Member 5, 7 Dec team plan)
# Preview without the rest of the program: python -m gui.panels.predictor_panel

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview: the table widget

from gui.panel import ACCENT, ROW_BUSY, Panel, apply_theme  # Shared base class and pink theme

# B station table: (key in each snapshot row, heading, width in pixels)
STATION_COLUMNS = [("tag", "Tag", 45), ("busy", "Busy", 45), ("op", "Op", 55), ("vj", "Vj", 55),
                   ("vk", "Vk", 55), ("qj", "Qj", 45), ("qk", "Qk", 45), ("remaining", "Remaining", 75),
                   ("predicted", "Predicted", 80), ("outcome", "Outcome", 80)]

# Resolved branches table: (column id, heading, width in pixels)
LOG_COLUMNS = [("cycle", "Cycle", 50), ("instruction", "Instruction", 160), ("predicted", "Predicted", 80),
               ("actual", "Actual", 80), ("result", "Result", 170)]


class PredictorPanel(Panel):  # Shows core/branch.py: the 2-bit counter, B stations and resolved branches
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        self.state_label = tk.Label(self, text="No branch unit", anchor="w", fg=ACCENT,
                                    font=("Segoe UI", 12, "bold"))  # Counter line in big bold text
        self.state_label.pack(fill="x", padx=4, pady=(2, 4))
        self.station_table = self._make_table("Integer (branch) stations", STATION_COLUMNS, 2)  # Clarification 4 label
        self.log_table = self._make_table("Resolved branches", LOG_COLUMNS, 4)  # One row per resolved branch
        self.log_table.tag_configure("miss", background=ROW_BUSY)  # Mispredicted rows in pink

    def _make_table(self, title, columns, height):  # One titled table with a vertical scrollbar
        frame = tk.LabelFrame(self, text=title)  # Title above the table
        frame.pack(fill="both", expand=True, padx=4, pady=2)  # Tables stacked top to bottom
        keys = [key for key, heading, width in columns]  # Column ids for the Treeview
        table = ttk.Treeview(frame, columns=keys, show="headings", height=height)  # "headings": no tree column
        for key, heading, width in columns:  # Title and width of each column
            table.heading(key, text=heading)
            table.column(key, width=width, anchor="center")
        table.tag_configure("busy", background=ROW_BUSY)  # Busy stations in pink
        scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)  # Long logs
        table.configure(yscrollcommand=scroll.set)  # Table and scrollbar move together
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        for table in (self.station_table, self.log_table):  # Remove last cycle's rows
            for item in table.get_children():
                table.delete(item)
        branch = snapshot.get("components", {}).get("branch")  # This panel's part of the snapshot
        if branch is None or "bits" not in branch:  # No branch unit (pipeline mode) or a demo stand-in without one
            self.state_label.config(text="No branch unit")
            return
        self.state_label.config(text="2-bit counter: " + branch["bits"] + " (" + branch["state_name"] + ")"
                                + "   Next prediction: " + branch["next_prediction"])
        for row in branch["stations"]:  # One line per B station
            values = [self._cell(row[key]) for key, heading, width in STATION_COLUMNS]  # Copy each field
            tags = ["busy"] if row["busy"] else []  # Pink while it holds a branch
            self.station_table.insert("", "end", values=values, tags=tags)
        for entry in branch["log"]:  # One line per resolved branch, oldest first
            result = "correct" if entry["correct"] else "MISPREDICTED - flushed"  # Words for the Result column
            values = (entry["cycle"], entry["instruction"], entry["predicted"], entry["actual"], result)
            tags = [] if entry["correct"] else ["miss"]  # Pink row on a misprediction
            self.log_table.insert("", "end", values=values, tags=tags)
        children = self.log_table.get_children()  # Show the newest entry
        if children:
            self.log_table.see(children[-1])

    def _cell(self, value):  # Text shown in one cell (same style as the stations panel)
        if value is None:  # Empty field
            return ""
        if value is True:
            return "Yes"
        if value is False:
            return "No"
        return str(value)


def preview_snapshot():  # Fake snapshot: the loop exit was mispredicted and flushed
    return {"cycle": 30, "components": {"branch": {
        "bits": "10", "state_name": "weakly taken", "next_prediction": "taken",
        "stations": [{"tag": "B1", "busy": False, "op": None, "vj": None, "vk": None, "qj": None, "qk": None,
                      "remaining": None, "predicted": None, "outcome": None, "instruction": ""}],
        "log": [{"cycle": 9, "issue_no": 5, "instruction": "BNE R1, R2, LOOP", "predicted": "taken",
                 "actual": "taken", "correct": True, "flushed": False},
                {"cycle": 29, "issue_no": 15, "instruction": "BNE R1, R2, LOOP", "predicted": "taken",
                 "actual": "not taken", "correct": False, "flushed": True}]}}}


if __name__ == "__main__":  # Only runs when this file is started directly (the preview), not on import
    root = tk.Tk()  # The preview window
    apply_theme(root)  # Same pink look as the main window
    root.title("Predictor panel preview (fake snapshot)")
    panel = PredictorPanel(root)
    panel.pack(fill="both", expand=True, padx=6, pady=6)
    panel.render(preview_snapshot())  # Draw the fake cycle
    root.mainloop()  # Keep the window open until it is closed
