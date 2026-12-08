# Regular pipeline view: Tutorial 2 style stage table, plus registers, cache and memory of the shown cycle.
# Only copies values from the snapshot into tables; computes nothing (the stages come from core/pipeline.py).
# Owner: Member 5

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview = a table widget

from gui.panel import ACCENT, Panel  # Shared base class and pink theme
from gui.panels.buffers_panel import cell_text  # Same cell format as Member 3's tables (4.00, "block 0 miss")

CYCLE_WIDTH = 42  # Pixels per cycle column: room for "MEM"
FIXED_COLUMNS = [("instruction", "Instruction", 170), ("cache", "Cache", 110)]  # Columns before the cycles


def value_text(value):  # Text of one register/cache value (Member 4's formats are not known yet)
    if value is None:
        return ""  # Empty field
    if isinstance(value, float):
        return f"{value:.2f}"  # FP values as decimals, e.g. 4.00 (clarification 12)
    return str(value)  # Anything else as it is


class PipelineWindow(Panel):  # Shown by the main window instead of the Tomasulo panels in regular mode
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame
        self.title = tk.Label(self, text="Regular pipeline", anchor="w", fg=ACCENT,
                              font=("Segoe UI", 12, "bold"))  # Cycle and stall count line
        self.title.pack(fill="x", padx=4, pady=(4, 2))
        self.stage_table = self._make_stage_table()  # Top: instruction rows, cycle columns
        bottom = tk.Frame(self)  # Bottom: registers, cache and memory side by side
        bottom.pack(fill="both", expand=True)
        self.register_table = self._make_table(bottom, "Register files", [("name", "Register", 70),
                                                                          ("value", "Value", 90)])
        self.cache_table = self._make_table(bottom, "Cache", [("name", "Field", 70), ("value", "Value", 220)])
        self.memory_table = self._make_table(bottom, "Memory", [("addresses", "Addresses", 80),
                                                                ("bytes", "Bytes (hex)", 200),
                                                                ("double", "As double", 80)])

    def _make_stage_table(self):  # Table with scrollbars: many cycles need horizontal scrolling
        frame = tk.LabelFrame(self, text="Stage table (s = stall)")
        frame.pack(fill="both", expand=True, padx=4, pady=2)
        table = ttk.Treeview(frame, show="headings", height=8)  # Columns are set in render (they grow)
        across = ttk.Scrollbar(frame, orient="horizontal", command=table.xview)
        down = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(xscrollcommand=across.set, yscrollcommand=down.set)  # Table moves the scrollbars
        across.pack(side="bottom", fill="x")
        down.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def _make_table(self, parent, title, columns):  # A titled table with a vertical scrollbar
        frame = tk.LabelFrame(parent, text=title)
        frame.pack(side="left", fill="both", expand=True, padx=4, pady=2)  # Side by side
        table = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings", height=10)
        for key, heading, width in columns:
            table.heading(key, text=heading)  # Column title
            table.column(key, width=width, anchor="center")
        down = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=down.set)
        down.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    # ---------- drawing one snapshot ----------
    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        components = snapshot["components"]
        pipeline = components.get("pipeline", {"rows": [], "stalls": 0})  # Empty if not in regular mode
        text = f"Regular pipeline   Cycle {snapshot['cycle']}   Stalls so far: {pipeline['stalls']}"
        if snapshot["finished"]:
            text += "   (finished)"
        self.title.config(text=text)
        self._fill_stages(pipeline["rows"], snapshot["cycle"])
        self._fill_pairs(self.register_table, components.get("registers", {}))
        self._fill_pairs(self.cache_table, components.get("cache", {}))
        self._fill_memory(components.get("memory"))

    def _fill_stages(self, rows, last_cycle):  # One row per instruction, one column per cycle 1..last_cycle
        table = self.stage_table
        cycles = list(range(1, last_cycle + 1))  # Column numbers of the cycles simulated so far
        table["columns"] = [key for key, _, _ in FIXED_COLUMNS] + [str(c) for c in cycles]
        for key, heading, width in FIXED_COLUMNS:
            table.heading(key, text=heading)
            table.column(key, width=width, minwidth=width, stretch=False, anchor="w")
        for cycle in cycles:
            table.heading(str(cycle), text=str(cycle))  # Cycle number on top
            table.column(str(cycle), width=CYCLE_WIDTH, minwidth=CYCLE_WIDTH, stretch=False, anchor="center")
        table.delete(*table.get_children())  # Remove the old rows
        for row in rows:
            stages = [row["cells"].get(cycle, "") for cycle in cycles]  # "IF", "ID", "s", ... or blank
            table.insert("", "end", values=[row["instruction"], cell_text(row["cache"])] + stages)

    def _fill_pairs(self, table, data):  # Name/value rows from a component snapshot dict
        # TODO(Member 4): show RegistersPanel / CachePanel content here once their snapshot format exists
        table.delete(*table.get_children())
        for name, value in data.items():
            table.insert("", "end", values=(name, value_text(value)))

    def _fill_memory(self, memory):  # Same rows as Member 3's memory window: 8 bytes per row
        table = self.memory_table
        table.delete(*table.get_children())
        if memory is None:
            return
        data = memory["bytes"]
        for i, value in enumerate(memory["doubles"]):  # Doubles already decoded by core/memory.py
            start = 8 * i
            hex_bytes = " ".join(f"{byte:02X}" for byte in data[start:start + 8])  # e.g. "40 10 00 00 ..."
            table.insert("", "end", values=(f"{start}-{start + 7}", hex_bytes, cell_text(value)))
