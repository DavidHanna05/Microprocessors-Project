# Configuration dialog: latencies, station sizes and cache settings, entered before a run.
# Owner: Member 5
#
# The dialog only collects text. make_config() turns the text into a new Config and returns every error
# (not a number, or Config.validate() refusing it). Errors are shown and the dialog stays open.

import copy  # deepcopy: the new Config must not share dicts (preloads) with the old one
import tkinter as tk  # Python's built-in GUI library

from core.config import Config  # The settings object every part of the simulator reads
from gui.panel import ACCENT, BACKGROUND  # Shared pink theme

# Opcodes whose latency the user sets. Single precision (.S) is not required (clarification 9), so it is
# not shown. Loads and stores are not shown either: in both modes they take only the cache time (TA's ruling),
# so their latencies are never used. Hidden latencies stay as they are in the config.
LATENCY_GROUPS = [
    ("Floating point", ["ADD.D", "SUB.D", "MUL.D", "DIV.D"]),
    ("Integer", ["ADDI", "SUBI", "DADDI", "DSUBI", "DSUB"]),
    ("Branches", ["BEQ", "BNE", "BEQZ", "BNEZ"]),
]

# Station kinds: (tag letter in Config.station_sizes, label shown)
STATIONS = [("A", "FP add/sub (A)"), ("M", "FP mul/div (M)"), ("I", "Integer (I)"),
            ("L", "Load buffers (L)"), ("S", "Store buffers (S)"), ("B", "Integer (branch) (B)")]

# Cache settings: (Config attribute, label shown)
CACHE_FIELDS = [("cache_size", "Cache size (bytes)"), ("block_size", "Block size (bytes)"),
                ("cache_hit_latency", "Hit latency (cycles)"), ("cache_miss_penalty", "Miss penalty (cycles)")]


def make_config(base, latencies, stations, cache):  # Text from the form -> (new Config, list of errors)
    config = copy.deepcopy(base)  # Keeps everything the form does not show (preloads, .S latencies, memory size)
    errors = []  # Every problem, so the user can fix them all at once

    def whole_number(text, label):  # "12" -> 12; anything else adds an error and gives None
        try:
            return int(text.strip())
        except ValueError:
            errors.append(f"{label} must be a whole number, not '{text}'")
            return None

    for opcode, text in latencies.items():  # Latency of each opcode
        value = whole_number(text, f"Latency of {opcode}")
        if value is not None:
            config.latencies[opcode] = value
    for letter, text in stations.items():  # Number of stations of each kind
        value = whole_number(text, f"Size of {letter} stations")
        if value is not None:
            config.station_sizes[letter] = value
    for name, text in cache.items():  # Cache size, block size, hit latency, miss penalty
        value = whole_number(text, dict(CACHE_FIELDS)[name])
        if value is not None:
            setattr(config, name, value)  # e.g. config.block_size = 16
    if not errors:  # Only numbers can be checked for sense (e.g. cache size a multiple of block size)
        errors = config.validate()
    return config, errors


class ConfigDialog(tk.Toplevel):  # Separate window; result is the new Config, or None after Cancel
    def __init__(self, master, base):
        super().__init__(master)  # Create the window
        self.title("Configuration")
        self.configure(bg=BACKGROUND)
        self.base = base  # The config shown when the dialog opens
        self.result = None  # Set by ok() when the input is valid
        self.latency_entries = {}  # opcode -> Entry
        self.station_entries = {}  # tag letter -> Entry
        self.cache_entries = {}  # Config attribute -> Entry

        latency_box = tk.LabelFrame(self, text="Latencies (cycles)")  # Left: one column per group
        latency_box.grid(row=0, column=0, rowspan=2, sticky="nsew", padx=8, pady=6)
        for column, (title, opcodes) in enumerate(LATENCY_GROUPS):
            tk.Label(latency_box, text=title, fg=ACCENT).grid(row=0, column=2 * column, columnspan=2, pady=(2, 4))
            for row, opcode in enumerate(opcodes, start=1):
                tk.Label(latency_box, text=opcode).grid(row=row, column=2 * column, sticky="e", padx=(6, 2))
                self.latency_entries[opcode] = self._entry(latency_box, base.latencies[opcode], row, 2 * column + 1)

        station_box = tk.LabelFrame(self, text="Reservation stations and buffers")  # Right, top
        station_box.grid(row=0, column=1, sticky="nsew", padx=8, pady=6)
        for row, (letter, label) in enumerate(STATIONS):
            tk.Label(station_box, text=label).grid(row=row, column=0, sticky="e", padx=(6, 2))
            self.station_entries[letter] = self._entry(station_box, base.station_sizes[letter], row, 1)

        cache_box = tk.LabelFrame(self, text="Cache")  # Right, bottom
        cache_box.grid(row=1, column=1, sticky="nsew", padx=8, pady=6)
        for row, (name, label) in enumerate(CACHE_FIELDS):
            tk.Label(cache_box, text=label).grid(row=row, column=0, sticky="e", padx=(6, 2))
            self.cache_entries[name] = self._entry(cache_box, getattr(base, name), row, 1)

        self.errors = tk.Label(self, text="", fg="red", justify="left", anchor="w", bg=BACKGROUND)  # Error list
        self.errors.grid(row=2, column=0, columnspan=2, sticky="w", padx=8)
        buttons = tk.Frame(self, bg=BACKGROUND)
        buttons.grid(row=3, column=0, columnspan=2, sticky="e", padx=8, pady=8)
        tk.Button(buttons, text="Defaults", command=self.fill_defaults).pack(side="left", padx=3)
        tk.Button(buttons, text="Cancel", command=self.destroy).pack(side="left", padx=3)
        tk.Button(buttons, text="OK", command=self.ok).pack(side="left", padx=3)

    def _entry(self, parent, value, row, column):  # A small text box filled with the current value
        entry = tk.Entry(parent, width=6, justify="center")
        entry.insert(0, str(value))
        entry.grid(row=row, column=column, padx=(0, 6), pady=1)
        return entry

    def _set(self, entry, value):  # Replaces the text of one box
        entry.delete(0, "end")
        entry.insert(0, str(value))

    def fill_defaults(self):  # "Defaults" button: the values of a fresh Config()
        default = Config()
        for opcode, entry in self.latency_entries.items():
            self._set(entry, default.latencies[opcode])
        for letter, entry in self.station_entries.items():
            self._set(entry, default.station_sizes[letter])
        for name, entry in self.cache_entries.items():
            self._set(entry, getattr(default, name))

    def ok(self):  # "OK" button: keep the new config if it is valid, otherwise show why not
        config, errors = make_config(
            self.base,
            {opcode: entry.get() for opcode, entry in self.latency_entries.items()},
            {letter: entry.get() for letter, entry in self.station_entries.items()},
            {name: entry.get() for name, entry in self.cache_entries.items()})
        if errors:
            self.errors.config(text="\n".join(errors))  # Stay open so the user can fix them
            return
        self.result = config
        self.destroy()


def ask_config(master, base):  # Opens the dialog, waits until it closes; returns the new Config or None
    dialog = ConfigDialog(master, base)
    dialog.transient(master)  # Stays on top of the main window
    dialog.grab_set()  # Main window ignores clicks until the dialog closes
    master.wait_window(dialog)
    return dialog.result
