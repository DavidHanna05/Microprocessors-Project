# Cache slots table plus hit/miss counters.
# Owner: Member 4
# Preview without the rest of the program: python -m gui.panels.cache_panel

import struct  # Only used by the preview to make example bytes
import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Treeview: the table widget

from gui.panel import ACCENT, ROW_BUSY, Panel, apply_theme  # Shared base class and pink theme

# Table columns: (column id, heading, width in pixels)
COLUMNS = [("slot", "Slot", 45), ("valid", "Valid", 62), ("block", "Block", 55),
           ("addresses", "Addresses", 85), ("data", "Data (binary)", 580), ("last_used", "Last used", 75)]
GROUP = 8  # Bytes shown per row: one double (8 bytes x 8 bits), like the memory window


class CachePanel(Panel):  # Shows core/cache.py: counters and every slot
    def __init__(self, master):
        super().__init__(master)  # Pink Panel frame inside the main window
        self.summary = tk.Label(self, text="No cache", anchor="w", fg=ACCENT, font=("Consolas", 11, "bold"))  # Counters line
        self.summary.pack(fill="x", padx=4, pady=(2, 0))
        self.last_access = tk.Label(self, text="", anchor="w", font=("Consolas", 10))  # Last access line
        self.last_access.pack(fill="x", padx=4, pady=(0, 2))
        frame = tk.Frame(self)  # Holds the table and its scrollbars
        frame.pack(fill="both", expand=True, padx=4, pady=2)
        keys = [key for key, heading, width in COLUMNS]  # Column ids for the Treeview
        self.table = ttk.Treeview(frame, columns=keys, show="headings", height=6)  # "headings": no tree column
        for key, heading, width in COLUMNS:  # Title and width of each column
            anchor = "w" if key == "data" else "center"  # Bits read best from the left
            self.table.heading(key, text=heading)
            self.table.column(key, width=width, minwidth=width, anchor=anchor, stretch=(key == "data"))
        self.table.tag_configure("valid", background=ROW_BUSY)  # Slots holding a block get a highlighted row
        self.table.tag_configure("filling", foreground="#6b7280", font=("Consolas", 9, "italic"))  # Miss in progress
        xscroll = ttk.Scrollbar(frame, orient="horizontal", command=self.table.xview)  # Long binary rows
        yscroll = ttk.Scrollbar(frame, orient="vertical", command=self.table.yview)  # Many slots
        self.table.configure(xscrollcommand=xscroll.set, yscrollcommand=yscroll.set)  # Table and bars move together
        self.table.grid(row=0, column=0, sticky="nsew")  # Table fills the frame
        yscroll.grid(row=0, column=1, sticky="ns")  # Vertical bar on the right
        xscroll.grid(row=1, column=0, sticky="ew")  # Horizontal bar underneath
        frame.rowconfigure(0, weight=1)  # The table takes the extra space
        frame.columnconfigure(0, weight=1)

    def render(self, snapshot):  # Called by the main window after every Next/Previous/Run/Reset
        for item in self.table.get_children():  # Remove last cycle's rows
            self.table.delete(item)
        cache = snapshot.get("components", {}).get("cache")  # This panel's part of the snapshot
        if cache is None:  # No cache in this snapshot (e.g. a mode not ready yet)
            self.summary.config(text="No cache")
            self.last_access.config(text="")
            return
        self.summary.config(text="Hits: " + str(cache["hits"]) + "   Misses: " + str(cache["misses"])
                            + "   Blocks: " + str(cache["num_slots"]) + " x " + str(cache["block_size"]) + " bytes")
        parts = ["block " + str(block) + " " + kind for block, kind in cache["last_results"]]  # e.g. "block 1 miss"
        self.last_access.config(text="Last access: " + ", ".join(parts) if parts else "")  # Empty if none yet
        for slot in cache["slots"]:  # One row per slot, in slot order
            if slot.get("filling"):  # Miss in progress: slot reserved, data not arrived yet
                values = (slot["slot"], "Filling", slot["block"], str(slot["start"]) + "-" + str(slot["end"]),
                          "waiting for memory (miss)", slot["last_used"])
                tags = ["filling"]  # Grey italic row
            elif slot["valid"]:  # Slot holds a block: one row per 8 bytes, in binary (same as memory)
                data = slot["bytes"]
                for offset in range(0, len(data), GROUP):  # e.g. block 0-15 -> rows 0-7 and 8-15
                    first = offset == 0  # Slot, valid, block and last used only on the block's first row
                    start = slot["start"] + offset
                    end = min(start + GROUP, slot["start"] + len(data)) - 1
                    values = (slot["slot"] if first else "", "Yes" if first else "", slot["block"] if first else "",
                              str(start) + "-" + str(end), self._binary(data[offset:offset + GROUP]),
                              slot["last_used"] if first else "")
                    self.table.insert("", "end", values=values, tags=["valid"])  # Pink rows
                continue  # Rows already added
            else:  # Empty slot
                values = (slot["slot"], "No", "-", "-", "-", slot["last_used"])
                tags = []
            self.table.insert("", "end", values=values, tags=tags)  # Add the line at the bottom

    @staticmethod
    def _binary(data):  # Each byte as 8 bits, e.g. 4.0 -> "00000000 ... 00010000 01000000"
        return " ".join(f"{b:08b}" for b in data)


def preview_snapshot():  # Fake snapshot: block 0 (4.0, 2.0) cached, second slot empty
    data = list(struct.pack("<d", 4.0) + struct.pack("<d", 2.0))  # Addresses 0-15 at startup (little-endian)
    return {"cycle": 3, "components": {"cache": {
        "block_size": 16, "num_slots": 2, "hits": 1, "misses": 1, "last_results": [[0, "hit"]],
        "slots": [{"slot": 0, "valid": True, "block": 0, "start": 0, "end": 15, "bytes": data, "last_used": 2},
                  {"slot": 1, "valid": False, "block": None, "start": None, "end": None,
                   "bytes": [0] * 16, "last_used": 0}]}}}


if __name__ == "__main__":  # Only runs when this file is started directly (the preview), not on import
    root = tk.Tk()  # The preview window
    apply_theme(root)  # Same pink look as the main window
    root.title("Cache panel preview (fake snapshot)")
    panel = CachePanel(root)
    panel.pack(fill="both", expand=True, padx=6, pady=6)
    panel.render(preview_snapshot())  # Draw the fake cycle
    root.mainloop()  # Keep the window open until it is closed
