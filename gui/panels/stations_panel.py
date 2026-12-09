# Reservation station tables and what is on the CDB this cycle.
# Owner: Member 2
# Preview without the rest of the program: python -m gui.panels.stations_panel

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview: the table widget

from gui.panel import ACCENT, ROW_BUSY, Panel, apply_theme  # Shared base class and pink theme

# One table per station kind: (key in the snapshot, title shown above the table)
TABLES = [("A", "FP Add/Sub (A)"), ("M", "FP Mul/Div (M)"), ("I", "Integer (I)")]

# Table columns: (key in each snapshot row, column heading, width in pixels)
COLUMNS = [("tag", "Tag", 50), ("busy", "Busy", 50), ("op", "Op", 60),
           ("vj", "Vj", 70), ("vk", "Vk", 70), ("qj", "Qj", 50), ("qk", "Qk", 50),
           ("a", "A", 50), ("remaining", "Remaining", 75), ("instruction", "Instruction", 240)]


class StationsPanel(Panel):  # Shows the stations of core/stations.py and the CDB of core/cdb.py
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        self.tables = {}  # Tag letter -> its Treeview table
        for letter, title in TABLES:  # FP Add/Sub, FP Mul/Div, Integer
            self.tables[letter] = self._make_table(title)  # One labelled table per kind
        self.cdb_label = tk.Label(self, text="CDB: idle", anchor="w", fg=ACCENT, font=("Consolas", 11, "bold"))  # CDB line
        self.cdb_label.pack(fill="x", padx=4, pady=4)  # The CDB line under the tables

    def _make_table(self, title):  # Builds one empty table with a title frame around it
        frame = tk.LabelFrame(self, text=title)  # Title such as "FP Add/Sub (A)"
        frame.pack(fill="x", padx=4, pady=2)  # Tables stacked from top to bottom
        keys = []  # Column ids for the Treeview
        for key, heading, width in COLUMNS:  # Every column of COLUMNS
            keys.append(key)  # e.g. "tag", "busy", ...
        table = ttk.Treeview(frame, columns=keys, show="headings", height=1)  # "headings": no tree column
        for key, heading, width in COLUMNS:  # Set each column's title and width
            table.heading(key, text=heading)  # Title at the top of the column
            table.column(key, width=width, anchor="center")  # Width and centred text
        table.tag_configure("busy", background=ROW_BUSY)  # Busy stations get a pink row
        table.pack(fill="x")  # Fill the frame's width
        return table  # Kept in self.tables so render can fill it

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        stations = snapshot["components"]["stations"]  # {"A": [rows], "M": [rows], "I": [rows]}
        for letter, title in TABLES:  # Refill every table
            self._fill_table(self.tables[letter], stations[letter])  # e.g. table A gets the A1..A3 rows
        self.cdb_label.config(text=self._cdb_text(snapshot["components"]["cdb"]))  # Update the CDB line

    def _fill_table(self, table, rows):  # Replaces the table's rows with the snapshot's rows
        for item in table.get_children():  # Remove last cycle's rows
            table.delete(item)  # The table shows one cycle at a time
        table.configure(height=len(rows))  # One visible line per station (the user chooses how many)
        for row in rows:  # One line per station, in tag order
            values = []  # Cell texts, in column order
            for key, heading, width in COLUMNS:  # Same order as the headings
                values.append(self._cell(row[key]))  # Only copies the value, no computing
            tags = []  # Row style: none for a free station
            if row["busy"]:  # Copied from the snapshot, not computed
                tags.append("busy")  # Pink row
            table.insert("", "end", values=values, tags=tags)  # Add the line at the bottom

    def _cell(self, value):  # Text shown in one cell
        if value is None:  # Empty field (free station, or Q with nothing to wait for)
            return ""  # Shown as an empty cell, not the word None
        if value is True:  # Busy column
            return "Yes"  # Holds an instruction
        if value is False:  # Free station
            return "No"  # Free
        if isinstance(value, float):  # FP values (Vj, Vk, CDB value): 2 decimals like the other panels, e.g. 4.00
            return f"{value:.2f}"  # Display only: the station keeps the full value
        return str(value)  # Integers, tags and opcodes as they are

    def _cdb_text(self, cdb):  # The line under the tables, e.g. "CDB: M1 = 6.00 (#3 MUL.D ...)"
        if cdb["sent"] is None:  # Nothing was broadcast this cycle
            text = "CDB: idle"
        else:  # One result was broadcast
            sent = cdb["sent"]  # {"tag", "value", "instruction"}
            text = "CDB: " + sent["tag"] + " = " + self._cell(sent["value"]) + "   (" + sent["instruction"] + ")"  # Tag = value
        if len(cdb["waiting"]) > 0:  # Results that lost the bus this cycle and retry next cycle
            text = text + "   waiting: " + ", ".join(cdb["waiting"])
        held = cdb.get("held", [])  # Results held back by an unresolved branch (empty list if missing)
        if len(held) > 0:  # They executed but may not write until the branch resolves
            text = text + "   held (branch): " + ", ".join(held)
        return text  # e.g. "CDB: L2 = 2.0   (#2 L.D ...)   waiting: I1"


def preview_snapshot():  # Fake snapshot: Lecture 11-12 Example 1 at the end of cycle 5 (L2 writes F2)
    return {"cycle": 5, "components": {
        "stations": {
            "A": [{"tag": "A1", "busy": True, "op": "SUB.D", "vj": 8.0, "vk": 2.0, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": "#4 SUB.D F8, F6, F2 (iteration 1)"},
                  {"tag": "A2", "busy": False, "op": None, "vj": None, "vk": None, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": ""},
                  {"tag": "A3", "busy": False, "op": None, "vj": None, "vk": None, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": ""}],
            "M": [{"tag": "M1", "busy": True, "op": "MUL.D", "vj": 2.0, "vk": 3.0, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": "#3 MUL.D F0, F2, F4 (iteration 1)"},
                  {"tag": "M2", "busy": True, "op": "DIV.D", "vj": None, "vk": 8.0, "qj": "M1", "qk": None,
                   "a": None, "remaining": None, "instruction": "#5 DIV.D F10, F0, F6 (iteration 1)"}],
            "I": [{"tag": "I1", "busy": True, "op": "ADDI", "vj": 16, "vk": None, "qj": None, "qk": None,
                   "a": 8, "remaining": 0, "instruction": "#6 ADDI R1, R1, #8 (made-up row)"},
                  {"tag": "I2", "busy": False, "op": None, "vj": None, "vk": None, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": ""},
                  {"tag": "I3", "busy": False, "op": None, "vj": None, "vk": None, "qj": None, "qk": None,
                   "a": None, "remaining": None, "instruction": ""}]},
        "cdb": {"sent": {"tag": "L2", "value": 2.0, "instruction": "#2 L.D F2, 45(R3) (iteration 1)"},
                "waiting": ["I1"], "held": []}}}  # I1 is made up, to show what a waiting result looks like


if __name__ == "__main__":  # Only runs when this file is started directly (the preview), not on import
    root = tk.Tk()  # The preview window
    apply_theme(root)  # Same pink look as the main window
    root.title("Stations panel preview (fake snapshot)")  # Window title
    panel = StationsPanel(root)  # The panel exactly as the main window will create it
    panel.pack(fill="both", expand=True, padx=6, pady=6)  # Fill the window
    panel.render(preview_snapshot())  # Draw the fake cycle
    root.mainloop()  # Keep the window open until it is closed
