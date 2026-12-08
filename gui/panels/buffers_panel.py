# Load and store buffer tables. Only copies values from the snapshot into tables; computes nothing.
# Owner: Member 3

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # ttk.Treeview = a table widget

from gui.panel import ROW_BUSY, Panel  # Shared base class and pink theme (Member 4 / Member 2)

# Columns of each table: (key in the snapshot row, heading shown to the user, width in pixels)
LOAD_COLUMNS = [("tag", "Tag", 45), ("busy", "Busy", 45), ("op", "Op", 50), ("address", "Address", 65),
                ("remaining", "Cycles left", 80), ("cache", "Cache", 110), ("result", "Value read", 80),
                ("instruction", "Instruction", 220)]
STORE_COLUMNS = [("tag", "Tag", 45), ("busy", "Busy", 45), ("op", "Op", 50), ("address", "Address", 65),
                 ("v", "V", 60), ("q", "Q", 45), ("remaining", "Cycles left", 80), ("cache", "Cache", 110),
                 ("instruction", "Instruction", 220)]


def cell_text(value):  # How one value is written in a table cell
    if value is None:  # Empty field: blank cell
        return ""
    if isinstance(value, bool):  # Busy column (checked before numbers: in Python True is also an int)
        return "Yes" if value else "No"
    if isinstance(value, float):  # FP values with 2 decimals, like the TA's "4.00"
        return f"{value:.2f}"
    if isinstance(value, list):  # Cache results [(0, "miss")] -> "block 0 miss"
        return ", ".join(f"block {block} {kind}" for block, kind in value)
    return str(value)  # Integers and text as they are


class BuffersPanel(Panel):  # Shows the load and store buffers of core/load_store.py
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        self.load_table = self._make_table("Load buffers (L)", LOAD_COLUMNS)  # Top table
        self.store_table = self._make_table("Store buffers (S)", STORE_COLUMNS)  # Bottom table

    def _make_table(self, title, columns):  # A titled frame with an empty table inside
        frame = tk.LabelFrame(self, text=title)  # Title such as "Load buffers (L)"
        frame.pack(fill="x", padx=4, pady=2)  # Tables stacked from top to bottom
        table = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings", height=1)  # No tree column
        for key, heading, width in columns:
            table.heading(key, text=heading)  # Column title
            table.column(key, width=width, anchor="center")  # Width and centred text
        table.tag_configure("busy", background=ROW_BUSY)  # Busy buffers get a pink row (same as stations)
        table.pack(fill="x")  # Fill the frame's width
        return table

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        data = snapshot["components"].get("load_store", {})  # Empty if not registered
        self._fill(self.load_table, LOAD_COLUMNS, data.get("loads", []))  # Empty tables if a stand-in has no rows
        self._fill(self.store_table, STORE_COLUMNS, data.get("stores", []))  # (e.g. the fake loads in demo_p2)

    def _fill(self, table, columns, rows):  # Replaces the table's rows with the snapshot rows
        table.delete(*table.get_children())  # Remove the old rows (* passes each row id separately)
        for row in rows:  # One snapshot row = one table row
            values = [cell_text(row[key]) for key, _, _ in columns]  # Cells in column order
            table.insert("", "end", values=values, tags=("busy",) if row["busy"] else ())  # Pink if busy
        table.configure(height=max(len(rows), 1))  # One visible line per buffer (the user chooses how many)
