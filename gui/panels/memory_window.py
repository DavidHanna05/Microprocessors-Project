# Separate memory window: every 8-byte group as hex bytes and as a double, plus a form to preload values.
# Owner: Member 3

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview (table) and Combobox (drop-down list)

from gui.panels.buffers_panel import cell_text  # Same cell formatting as the buffer tables (4.00, blanks, ...)

# What the user can preload: shown name -> store opcode that has the right byte format
PRELOAD_TYPES = {"Double (8 bytes)": "S.D", "Integer (8 bytes)": "SD", "Word (4 bytes)": "SW"}


class MemoryWindow(tk.Toplevel):  # Toplevel = a second window next to the main one
    def __init__(self, master, engine, on_change):
        super().__init__(master)  # Create the window
        self.title("Memory")  # Window title
        self.engine = engine  # To reach the config and memory when preloading
        self.on_change = on_change  # Called after a preload so the main window redraws everything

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
        tk.Button(form, text="Preload", command=self._preload).pack(side="left")  # Runs _preload when clicked
        self.message = tk.Label(self, fg="red", anchor="w")  # Error messages appear here
        self.message.pack(fill="x", padx=8)

        table_frame = tk.Frame(self)  # The table with a scrollbar on its right
        table_frame.pack(fill="both", expand=True, padx=8, pady=6)
        columns = [("addresses", "Addresses", 90), ("bytes", "Bytes (hex)", 220), ("double", "As double", 100)]
        self.table = ttk.Treeview(table_frame, columns=[key for key, _, _ in columns], show="headings", height=20)
        for key, heading, width in columns:
            self.table.heading(key, text=heading)  # Column title
            self.table.column(key, width=width, anchor="center")
        scrollbar = ttk.Scrollbar(table_frame, orient="vertical", command=self.table.yview)  # Scrolls the table
        self.table.configure(yscrollcommand=scrollbar.set)  # Table tells the scrollbar where it is
        self.table.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")

    def render(self, snapshot):  # Called after every Next/Previous/Reset with the snapshot to show
        memory = snapshot["components"].get("memory")  # This component's part
        if memory is None:  # No memory registered (should not happen in the real program)
            return
        self.table.delete(*self.table.get_children())  # Remove the old rows
        data = memory["bytes"]  # Every byte
        for i, value in enumerate(memory["doubles"]):  # One row per 8-byte group, value already computed by memory
            start = 8 * i  # First address of this group
            hex_bytes = " ".join(f"{byte:02X}" for byte in data[start:start + 8])  # e.g. "40 10 00 00 00 00 00 00"
            self.table.insert("", "end", values=(f"{start}-{start + 7}", hex_bytes, cell_text(value)))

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
