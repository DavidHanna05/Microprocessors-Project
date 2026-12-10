# Regular pipeline view: Tutorial 2 style stage table, plus registers, cache and memory of the shown cycle.
# Only copies values from the snapshot into tables; computes nothing (the stages come from core/pipeline.py).
# Owner: Member 5

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview = a table widget

from gui.panel import ACCENT, Panel  # Shared base class and pink theme
from gui.panels.buffers_panel import cell_text  # Same cell format as Member 3's tables (4.00, "block 0 miss")
from gui.panels.cache_panel import CachePanel  # Member 4: cache slots and hit/miss counters
from gui.panels.memory_window import VIEWS, fill_memory_table  # Member 3: same memory rows as the Memory window
from gui.panels.program_panel import FLUSHED  # Member 1's grey for flushed instructions (same look in both modes)
from gui.panels.registers_panel import RegistersPanel  # Member 4: R0-R31 and F0-F31

CYCLE_WIDTH = 42  # Pixels per cycle column: room for "MEM"
FIXED_COLUMNS = [("instruction", "Instruction", 170), ("cache", "Cache", 110)]  # Columns before the cycles


class PipelineWindow(Panel):  # Shown by the main window instead of the Tomasulo panels in regular mode
    def __init__(self, master):
        super().__init__(master)  # White Panel frame
        self.title = tk.Label(self, text="Regular pipeline", anchor="w", fg=ACCENT,
                              font=("Segoe UI", 12, "bold"))  # Cycle and stall count line
        self.title.pack(fill="x", padx=4, pady=(4, 2))
        self.totals = tk.Label(self, text="", anchor="w", font=("Consolas", 11, "bold"))  # Tomasulo vs pipeline
        self.totals.pack(fill="x", padx=4, pady=(0, 2))
        self.stage_table = self._make_stage_table()  # Top: instruction rows, cycle columns
        bottom = tk.Frame(self)  # Bottom: registers, cache and memory side by side
        bottom.pack(fill="both", expand=True)
        self.registers = self._boxed(bottom, "Register files", RegistersPanel)  # Same panel as Tomasulo mode
        self.last_memory = None  # Memory of the shown cycle, so the "Show as" drop-down can redraw it
        self.memory_table = self._make_table(bottom, "Memory", [("addresses", "Addresses", 70),
                                                                ("binary", "Bytes (binary)", 520),
                                                                ("value", "As double", 90)])  # Packed before
        self.cache = self._boxed(bottom, "Cache", CachePanel)  # the cache: on a small screen the cache (which
        # scrolls sideways) gets narrower instead of pushing the memory table off the window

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
        table.tag_configure("flushed", foreground=FLUSHED)  # Wrong-path rows after a mispredicted branch: greyed
        return table

    def _boxed(self, parent, title, panel_class):  # One of Member 4's panels inside a titled box
        frame = tk.LabelFrame(parent, text=title)
        frame.pack(side="left", fill="both", expand=True, padx=4, pady=2)  # Side by side
        panel = panel_class(frame)  # The panel draws itself from the snapshot
        panel.pack(fill="both", expand=True)
        return panel

    def _make_table(self, parent, title, columns):  # A titled table with a vertical scrollbar
        frame = tk.LabelFrame(parent, text=title)
        frame.pack(side="right", fill="both", expand=True, padx=4, pady=2)  # On the right, next to the cache
        top = tk.Frame(frame)  # "Show as" drop-down above the table (Member 3's views: double / integer / word)
        top.pack(side="top", fill="x")
        tk.Label(top, text="Show as").pack(side="left")
        self.memory_view = ttk.Combobox(top, values=list(VIEWS), state="readonly", width=16)
        self.memory_view.current(0)  # "Double (8 bytes)" by default
        self.memory_view.pack(side="left", padx=4, pady=2)
        self.memory_view.bind("<<ComboboxSelected>>", lambda event: self._fill_memory(self.last_memory))  # Redraw
        table = ttk.Treeview(frame, columns=[key for key, _, _ in columns], show="headings", height=10)
        for key, heading, width in columns:
            table.heading(key, text=heading)  # Column title
            table.column(key, width=width, anchor="center")
        down = ttk.Scrollbar(frame, orient="vertical", command=table.yview)
        table.configure(yscrollcommand=down.set)
        down.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        return table

    def show_totals(self, tomasulo, pipeline):  # Total cycles of the last finished run of each mode (None = not run)
        def text(cycles):
            return "not run yet" if cycles is None else f"{cycles} cycles"
        self.totals.config(text=f"Total cycles   Tomasulo: {text(tomasulo)}   |   Regular pipeline: {text(pipeline)}")

    # ---------- drawing one snapshot ----------
    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        components = snapshot["components"]
        pipeline = components.get("pipeline", {"rows": [], "stalls": 0})  # Empty if not in regular mode
        text = f"Regular pipeline   Cycle {snapshot['cycle']}   Stalls so far: {pipeline['stalls']}"
        if pipeline.get("branches"):  # Only programs with branches: 2-bit counter and the last resolved branch
            text += f"   Predictor: {pipeline['predictor']}   Last branch: {pipeline['branches'][-1]}"
        if snapshot["finished"]:
            text += "   (finished)"
        self.title.config(text=text)
        self._fill_stages(pipeline["rows"], pipeline.get("program", []), snapshot["cycle"])
        self.registers.render(snapshot)  # Member 4's panel copies the register files
        self.cache.render(snapshot)  # Member 4's panel copies the cache
        self._fill_memory(components.get("memory"))

    def _fill_stages(self, rows, program, last_cycle):  # One row per instruction, one column per cycle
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
            table.insert("", "end", values=[row["instruction"], cell_text(row["cache"])] + stages,
                         tags=["flushed"] if row.get("flushed") else [])  # Greyed if flushed
        for text in program[len(rows):]:  # Not fetched yet (e.g. everything at cycle 0): name only, empty cells
            table.insert("", "end", values=[text, ""] + [""] * len(cycles))

    def _fill_memory(self, memory):  # Same rows as Member 3's memory window: binary bytes, 8 or 4 per row
        self.last_memory = memory  # Kept so the "Show as" drop-down can redraw this cycle
        fill_memory_table(self.memory_table, memory, self.memory_view.get())  # Member 3's shared function
