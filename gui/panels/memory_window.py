# Separate memory window: every 8-byte group in binary and as a double, plus a form to preload values.
# Owner: Member 3

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview (table) and Combobox (drop-down list)

from gui.panels.buffers_panel import cell_text  # Same cell formatting as the buffer tables (4.00, blanks, ...)

# What the user can preload: shown name -> store opcode that has the right byte format
PRELOAD_TYPES = {"Double (8 bytes)": "S.D", "Integer (8 bytes)": "SD", "Word (4 bytes)": "SW"}

# How the table looks for each choice: (bytes per row, list in the memory snapshot, value column title)
VIEWS = {"Double (8 bytes)": (8, "doubles", "As double"),
         "Integer (8 bytes)": (8, "longs", "As integer"),
         "Word (4 bytes)": (4, "words", "As word")}


def fill_memory_table(table, memory, view):  # Fills a table with columns addresses/binary/value (also used by Member 5)
    size, key, title = VIEWS[view]  # e.g. Word: 4-byte rows, the "words" list, "As word"
    table.heading("value", text=title)  # Value column title
    table.delete(*table.get_children())  # Remove the old rows
    if memory is None:  # No memory in this snapshot: leave the table empty
        return
    data = memory["bytes"]  # Every byte
    for i, value in enumerate(memory[key]):  # One row per group, value already computed by core/memory.py
        start = size * i  # First address of this group (0, 8, 16, ... or 0, 4, 8, ...)
        group = data[start:start + size]  # The 8 (or 4) bytes of this row
        binary_bytes = " ".join(f"{byte:08b}" for byte in group)  # Each byte as 8 bits, in address order, e.g. "00000000 ... 00010000 01000000"
        table.insert("", "end", values=(f"{start}-{start + size - 1}", binary_bytes, cell_text(value)))


class MemoryWindow(tk.Toplevel):  # Toplevel = a second window next to the main one
    def __init__(self, master, engine, on_change):
        super().__init__(master)  # Create the window
        self.title("Memory")  # Window title
        self.engine = engine  # To reach the config and memory when preloading
        self.on_change = on_change  # Called after a preload so the main window redraws everything
        self.last_snapshot = None  # The cycle shown now, so changing the drop-down can redraw it

        form = tk.Frame(self)  # Top row: the preload form
        form.pack(fill="x", padx=8, pady=6)
        tk.Label(form, text="Address").pack(side="left")
        self.address_entry = tk.Entry(form, width=6)  # Where to put the value, e.g. 80
        self.address_entry.pack(side="left", padx=(2, 10))
        tk.Label(form, text="Value").pack(side="left")
        self.value_entry = tk.Entry(form, width=10)  # The number, e.g. 2.5
        self.value_entry.pack(side="left", padx=(2, 10))
        self.type_box = ttk.Combobox(form, values=list(PRELOAD_TYPES), state="readonly", width=16)  # Drop-down
        self.type_box.current(0)  # "Double (8 bytes)" selected by default
        self.type_box.pack(side="left", padx=(0, 10))
        self.type_box.bind("<<ComboboxSelected>>", self._on_type_change)  # Picking a type also changes the table view
        tk.Button(form, text="Preload", command=self._preload).pack(side="left")  # Runs _preload when clicked
        self.message = tk.Label(self, fg="red", anchor="w")  # Error messages appear here
        self.message.pack(fill="x", padx=8)

        table_frame = tk.Frame(self)  # The table with a scrollbar on its right
        table_frame.pack(fill="both", expand=True, padx=8, pady=6)
        columns = [("addresses", "Addresses", 80), ("binary", "Bytes (binary)", 580),  # 8 bytes x 8 bits
                   ("value", "As double", 120)]  # Title changes with the drop-down (As double / As word ...)
        self.table = ttk.Treeview(table_frame, columns=[key for key, _, _ in columns], show="headings", height=20)
        for key, heading, width in columns:
            self.table.heading(key, text=heading)  # Column title
            self.table.column(key, width=width, anchor="center")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)  # Scrolls the table
        self.table.configure(yscrollcommand=scrollbar.set)  # Table tells the scrollbar where it is
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def render(self, snapshot):  # Called after every Next/Previous/Reset with the snapshot to show
        self.last_snapshot = snapshot  # Remember it, for when the drop-down changes
        memory = snapshot["components"].get("memory")  # This component's part (None if not registered)
        fill_memory_table(self.table, memory, self.type_box.get())  # Rows of 8 or 4 bytes, by the drop-down

    def _on_type_change(self, event=None):  # Drop-down changed: redraw the same cycle with the new row size
        if self.last_snapshot is not None:  # Nothing to redraw before the first render
            self.render(self.last_snapshot)

    def _preload(self):  # "Preload" button: put a typed value into memory before the run starts
        if self.engine.cycle != 0:  # Only before cycle 1, so the run always starts from the same memory
            self.message.config(text="Preload is only allowed before the run: press Reset first")
            return
        try:
            address = int(self.address_entry.get())  # Text -> whole number; ValueError if not a number
            opcode = PRELOAD_TYPES[self.type_box.get()]  # e.g. "S.D"
            text = self.value_entry.get()
            value = float(text) if opcode == "S.D" else int(text)  # Double accepts 2.5; integers must be whole
            data = self.engine.get("memory").value_to_bytes(value, opcode)  # Number -> bytes (our memory code)
            if address < 0 or address + len(data) > self.engine.config.memory_size:  # Every byte must exist
                raise ValueError(f"address {address}..{address + len(data) - 1} is outside memory")
        except ValueError as error:  # Bad number or bad address: show the reason instead of crashing
            self.message.config(text=f"Error: {error}")
            return
        for i, byte in enumerate(data):  # Save each byte in the config, so Reset keeps the preloaded value
            self.engine.config.memory_preload[address + i] = byte
        self.engine.reset()  # Rebuild memory from the config (starting doubles, then the preloaded bytes)
        self.message.config(text="")  # Clear any old error
        self.on_change()  # Main window redraws every panel
