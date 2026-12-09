# Integer and FP register file tables, editable before the run.
# Owner: Member 4
# Preview without the rest of the program: python -m gui.panels.registers_panel

import tkinter as tk  # Python's built-in GUI library
from tkinter import messagebox, simpledialog, ttk  # Pop-ups, the input box, and the Treeview table

from gui.panel import ROW_BUSY, Panel, apply_theme  # Shared base class and pink theme

# Table columns: (column id, heading, width in pixels)
COLUMNS = [("name", "Register", 80), ("value", "Value", 120), ("qi", "Qi", 60)]


class RegistersPanel(Panel):  # Shows core/registers.py: R0-R31 and F0-F31 with their Qi tags
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        self.on_edit = None  # Function(name, text) set by the main window; None = editing disabled
        self.cycle = None  # Cycle of the snapshot shown (copied in render); editing only at cycle 0
        self.int_table = self._make_table("Integer registers", "left")  # R0-R31 on the left
        self.fp_table = self._make_table("FP registers", "left")  # F0-F31 next to it

    def _make_table(self, title, side):  # One titled table with a scrollbar
        frame = tk.LabelFrame(self, text=title)  # Title above the table
        frame.pack(side=side, fill="both", expand=True, padx=4, pady=2)  # Side by side
        keys = [key for key, heading, width in COLUMNS]  # Column ids for the Treeview
        table = ttk.Treeview(frame, columns=keys, show="headings", height=8)  # "headings": no tree column
        for key, heading, width in COLUMNS:  # Title and width of each column
            table.heading(key, text=heading)
            table.column(key, width=width, anchor="center")
        table.tag_configure("busy", background=ROW_BUSY)  # Registers waiting for a tag get a pink row
        scroll = ttk.Scrollbar(frame, orient="vertical", command=table.yview)  # 32 rows do not fit at once
        table.configure(yscrollcommand=scroll.set)  # Table and scrollbar move together
        scroll.pack(side="right", fill="y")
        table.pack(side="left", fill="both", expand=True)
        table.bind("<Double-1>", self._on_double_click)  # Double-click a Value cell to edit it
        return table

    # ---------- drawing ----------

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        self.cycle = snapshot.get("cycle")  # Remember which cycle is shown (for editing)
        registers = snapshot.get("components", {}).get("registers")  # This panel's part of the snapshot
        if registers is None:  # No register file in this snapshot (e.g. a mode not ready yet)
            self._fill(self.int_table, [], False)  # Show empty tables
            self._fill(self.fp_table, [], True)
            return
        self._fill(self.int_table, registers["int"], False)  # R0..R31
        self._fill(self.fp_table, registers["fp"], True)  # F0..F31

    def _fill(self, table, rows, is_fp):  # Replaces the table's rows with the snapshot's rows
        for item in table.get_children():  # Remove last cycle's rows
            table.delete(item)
        for row in rows:  # One line per register, in register order
            value = f"{row['value']:.2f}" if is_fp else str(row["value"])  # FP as decimals (4.00), ints as they are
            qi = row["qi"] if row["qi"] is not None else ""  # Empty cell when the value is ready
            tags = ["busy"] if row["qi"] is not None else []  # Pink row while waiting for a tag
            table.insert("", "end", iid=row["name"], values=(row["name"], value, qi), tags=tags)  # iid = register name

    # ---------- editing before the run (clarification 11) ----------

    def _on_double_click(self, event):  # Double-click: ask for a new value if it is a Value cell
        table = event.widget  # The table that was clicked
        name = table.identify_row(event.y)  # Row id = register name (set in _fill)
        column = table.identify_column(event.x)  # "#1", "#2", "#3"
        if name == "" or column != "#2":  # Not a Value cell
            return
        if self.on_edit is None or self.cycle != 0:  # Editing only before the run starts
            return
        text = simpledialog.askstring("Preload register", "New value for " + name + ":", parent=self)  # Small input box
        if text is not None:  # None = the user pressed Cancel
            self.apply_edit(name, text)

    def apply_edit(self, name, text):  # Checks the typed text, then hands it to the main window
        if self.on_edit is None or self.cycle != 0:  # Editing disabled, or the run has started
            return False
        if name == "R0":  # R0 is always 0 (Lecture 1)
            self.show_error("R0 is always 0 and cannot be changed.")
            return False
        try:
            int(text) if name.startswith("R") else float(text)  # Only checks the text is a number
        except ValueError:
            kind = "an integer" if name.startswith("R") else "a number"  # What the user should type
            self.show_error(name + " needs " + kind + ", not '" + text + "'.")
            return False
        self.on_edit(name, text.strip())  # The main window stores it in the config and resets
        return True

    def show_error(self, message):  # One place for error pop-ups (tests replace it)
        messagebox.showerror("Invalid value", message, parent=self)


def preview_snapshot():  # Fake snapshot: cycle 0, a few preloaded and waiting registers
    int_rows = [{"name": f"R{i}", "value": 0, "qi": None} for i in range(32)]  # All integer registers 0
    fp_rows = [{"name": f"F{i}", "value": 0.0, "qi": None} for i in range(32)]  # All FP registers 0.0
    int_rows[2]["value"] = 32  # R2 preloaded
    fp_rows[4] = {"name": "F4", "value": 4.0, "qi": "L1"}  # F4 waiting for L1
    fp_rows[6]["value"] = 2.5  # F6 preloaded
    return {"cycle": 0, "components": {"registers": {"int": int_rows, "fp": fp_rows, "checkpoints": 0}}}


if __name__ == "__main__":  # Only runs when this file is started directly (the preview), not on import
    root = tk.Tk()  # The preview window
    apply_theme(root)  # Same pink look as the main window
    root.title("Registers panel preview (fake snapshot)")
    panel = RegistersPanel(root)
    panel.on_edit = lambda name, text: print("edit", name, text)  # Shows edits in the terminal
    panel.pack(fill="both", expand=True, padx=6, pady=6)
    panel.render(preview_snapshot())  # Draw the fake cycle
    root.mainloop()  # Keep the window open until it is closed
