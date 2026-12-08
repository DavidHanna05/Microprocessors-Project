# Load and store buffer tables. Only copies values from the snapshot into tables; computes nothing.
# Owner: Member 3

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # ttk.Treeview = a table widget

# Columns of each table: (key in the snapshot row, heading shown to the user)
LOAD_COLUMNS = [("tag", "Tag"), ("busy", "Busy"), ("op", "Op"), ("address", "Address"),
                ("remaining", "Cycles left"), ("cache", "Cache"), ("result", "Value read"),
                ("instruction", "Instruction")]
STORE_COLUMNS = [("tag", "Tag"), ("busy", "Busy"), ("op", "Op"), ("address", "Address"),
                 ("v", "V"), ("q", "Q"), ("remaining", "Cycles left"), ("cache", "Cache"),
                 ("instruction", "Instruction")]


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


class BuffersPanel(tk.Frame):  # Switch the parent to Panel once Member 4 pushes gui/panel.py (Panel is a tk.Frame)
    def __init__(self, master):
        super().__init__(master)  # Create the frame inside its parent window
        self.load_table = self._make_table("Load buffers", LOAD_COLUMNS)  # Top table
        self.store_table = self._make_table("Store buffers", STORE_COLUMNS)  # Bottom table

    def _make_table(self, title, columns):  # A title label plus an empty table with the given columns
        tk.Label(self, text=title, font=("TkDefaultFont", 10, "bold")).pack(anchor="w")  # Title on the left
        table = ttk.Treeview(self, columns=[key for key, _ in columns], show="headings", height=3)  # No tree column
        for key, heading in columns:
            table.heading(key, text=heading)  # Column title
            table.column(key, width=170 if key == "instruction" else 85, anchor="center")  # Wider for the code line
        table.tag_configure("busy", background="#fff3c4")  # Busy rows are highlighted in yellow
        table.pack(fill="x", pady=(0, 8))  # Stretch across, small gap below
        return table

    def render(self, snapshot):  # Called after every Next/Previous/Reset with the snapshot to show
        data = snapshot["components"].get("load_store", {"loads": [], "stores": []})  # This component's part
        self._fill(self.load_table, LOAD_COLUMNS, data["loads"])
        self._fill(self.store_table, STORE_COLUMNS, data["stores"])

    def _fill(self, table, columns, rows):  # Replaces the table's rows with the snapshot rows
        table.delete(*table.get_children())  # Remove the old rows (* passes each row id separately)
        for row in rows:  # One snapshot row = one table row
            values = [cell_text(row[key]) for key, _ in columns]  # Cells in column order
            table.insert("", "end", values=values, tags=("busy",) if row["busy"] else ())  # Yellow if busy
        table.configure(height=max(len(rows), 1))  # Show every row without scrolling
