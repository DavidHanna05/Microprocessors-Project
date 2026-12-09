# Main window: top bar (Load, Config, Prev/Next/Run/Reset, cycle counter, mode) and the panel grid.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission

import tkinter as tk  # Python's built-in GUI library
from tkinter import filedialog, messagebox  # File picker and pop-up messages

from core.config import Config  # Settings used before any program is loaded
from core.engine import Engine  # Rebuilds a fresh Tomasulo run when switching back
from core.pipeline import make_pipeline_engine  # Member 5: regular pipeline engine
from gui.config_dialog import ask_config  # Member 5: the Config button's dialog
from gui.panel import ACCENT, BACKGROUND, TEXT, TITLE_FONT, PlaceholderPanel, apply_theme  # Shared pink theme
from gui.panels.program_panel import ProgramPanel  # Member 1
from gui.panels.cache_panel import CachePanel  # Member 4
from gui.panels.registers_panel import RegistersPanel  # Member 4
from gui.panels.predictor_panel import PredictorPanel  # Member 4
from gui.panels.stations_panel import StationsPanel  # Member 2
from gui.panels.buffers_panel import BuffersPanel  # Member 3
from gui.panels.memory_window import MemoryWindow  # Member 3 (separate window, opened with the Memory button)
from gui.panels.pipeline_window import PipelineWindow  # Member 5 (regular mode view)

# The fixed panel grid: (row, column, title, owner). All panels are visible at once.
SLOTS = [(0, 0, "Program & instruction status", "Member 1"),
         (0, 1, "Reservation stations & CDB", "Member 2"),
         (1, 0, "Load / store buffers", "Member 3"),
         (1, 1, "Register files", "Member 4"),
         (2, 0, "Cache", "Member 4"),
         (2, 1, "Branch predictor", "Member 5")]


class MainWindow(tk.Tk):  # The one window of the simulator
    def __init__(self):
        super().__init__()  # Creates the Tk window
        apply_theme(self)  # Pink colours, before any widget is created
        self.title("Tomasulo Simulator")  # Window title bar
        self.geometry("1500x900")  # Big enough for every panel
        self.engine = None  # Set by set_engine; None until a program is loaded
        self.on_load = None  # Function(text) -> Engine, given by main.py once the parser exists
        self.mode = tk.StringVar(value="tomasulo")  # Which simulator is shown (clarification 6)
        self.memory_window = None  # Member 3's memory window, created by the Memory button
        self.settings = Config()  # Config chosen with the Config button before a program is loaded
        self.totals = {"tomasulo": None, "pipeline": None}  # Cycles of the last finished run in each mode
        self._make_top_bar()  # Buttons, cycle counter, mode switch
        self.panels = self._make_grid()  # Every panel, in its fixed slot
        self.pipeline_panel = PipelineWindow(self)  # Shown instead of the grid in regular mode
        self.pipeline_panel.registers.on_edit = self.preload_register  # Register preload works in regular mode too

    # ---------- building the window ----------

    def _make_top_bar(self):  # The row of buttons at the top
        bar = tk.Frame(self, bg=BACKGROUND, pady=6)  # Same colour as the window
        bar.pack(fill="x", padx=8)  # Across the whole width
        self._button(bar, "Load program", self.load_program)  # Each button calls one method
        self._button(bar, "Config", self.open_config)
        self._button(bar, "◀ Previous", self.previous)
        self._button(bar, "Next ▶", self.next)
        self._button(bar, "Run to end ⏭", self.run_to_end)
        self._button(bar, "Reset ⟲", self.reset)
        self._button(bar, "Memory", self.open_memory)  # Member 3: bytes and values of memory, preload
        self.cycle_label = tk.Label(bar, text="No program loaded", bg=BACKGROUND, fg=ACCENT,
                                    font=("Segoe UI", 14, "bold"))  # The cycle counter
        self.cycle_label.pack(side="left", padx=20)
        self._mode_switch(bar)  # Tomasulo / regular pipeline, on the right

    def _button(self, bar, text, command):  # One pink button in the top bar
        button = tk.Button(bar, text=text, command=command, font=TITLE_FONT, relief="flat",
                           padx=10, pady=4, cursor="hand2")  # Flat modern look, hand cursor
        button.pack(side="left", padx=3)  # Buttons from left to right

    def _mode_switch(self, bar):  # Two radio buttons; changing mode resets the run
        for text, value in [("Regular pipeline", "pipeline"), ("Tomasulo", "tomasulo")]:  # Right to left
            radio = tk.Radiobutton(bar, text=text, value=value, variable=self.mode, command=self.change_mode,
                                   bg=BACKGROUND, fg=TEXT, selectcolor="white", font=TITLE_FONT)
            radio.pack(side="right", padx=4)  # Packed from the right edge

    def _make_grid(self):  # Places one panel per slot; returns the list of panels to render
        grid = self.grid_frame = tk.Frame(self, bg=BACKGROUND)  # Holds all panels (kept to hide it in regular mode)
        grid.pack(fill="both", expand=True, padx=8, pady=(0, 8))  # Takes the rest of the window
        for column in range(2):  # Both columns share the extra width equally
            grid.columnconfigure(column, weight=1)
        panels = []  # Every panel, so refresh() can call render on all of them
        for row, column, title, owner in SLOTS:
            box = tk.LabelFrame(grid, text=title, fg=ACCENT, padx=4, pady=4)  # Pink title above the slot
            box.grid(row=row, column=column, sticky="nsew", padx=4, pady=4)  # Fill the cell
            panel = self._make_panel(box, owner, title)  # The real panel, or a placeholder
            panel.pack(fill="both", expand=True)
            panels.append(panel)
        return panels

    def _make_panel(self, box, owner, title):  # Real panels as members deliver them
        if owner == "Member 1":
            return ProgramPanel(box)  # Code listing, instruction queue and status table
        if owner == "Member 2":
            return StationsPanel(box)  # Reservation stations and the CDB line
        if owner == "Member 3":
            return BuffersPanel(box)  # Load and store buffers
        if title == "Register files":  # Member 4 owns two slots, so the title picks the panel
            panel = RegistersPanel(box)  # R0-R31 and F0-F31
            panel.on_edit = self.preload_register  # Edits before the run go to the config
            return panel
        if title == "Cache":  # Cache slots and hit/miss counters
            return CachePanel(box)
        if title == "Branch predictor":  # 2-bit counter, B stations and resolved branches
            return PredictorPanel(box)
        return PlaceholderPanel(box, "Coming soon (" + owner + ")")  # Not delivered yet

    # ---------- what the buttons do ----------

    def set_engine(self, engine):  # Shows a new run (after Load program, or from a demo script)
        self.engine = engine
        if self._memory_window_open():  # The memory window must show (and preload into) the new run
            self.memory_window.engine = engine
        self.refresh()  # Draw cycle 0

    def refresh(self):  # Redraws the counter and every panel from the engine's current snapshot
        snapshot = self.engine.current()  # The cycle the user is looking at
        text = "Cycle " + str(snapshot["cycle"])  # e.g. "Cycle 16"
        if snapshot["finished"]:  # Every component is idle
            text = text + "  (finished)"
        self.cycle_label.config(text=text)
        in_pipeline = "pipeline" in snapshot["components"]  # Regular pipeline engine (Member 5)
        self._show_view(in_pipeline)  # Pipeline view or the Tomasulo grid
        if snapshot["finished"]:  # Remember this mode's total cycles for the comparison
            self.totals["pipeline" if in_pipeline else "tomasulo"] = snapshot["cycle"]
        self.pipeline_panel.show_totals(self.totals["tomasulo"], self.totals["pipeline"])
        for panel in [self.pipeline_panel] if in_pipeline else self.panels:  # Only the visible panels draw
            panel.render(snapshot)
        if self._memory_window_open():  # The separate memory window follows the same cycle
            self.memory_window.render(snapshot)

    def _show_view(self, in_pipeline):  # Regular mode shows the pipeline panel in place of the grid
        if in_pipeline:
            self.grid_frame.pack_forget()  # Hide the Tomasulo panels
            self.pipeline_panel.pack(fill="both", expand=True, padx=8, pady=(0, 8))
        else:
            self.pipeline_panel.pack_forget()  # Hide the pipeline view
            self.grid_frame.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def _memory_window_open(self):  # True if the Memory window exists and was not closed by the user
        return self.memory_window is not None and self.memory_window.winfo_exists()

    def open_memory(self):  # Memory button: opens Member 3's memory window (or brings it to the front)
        if not self._has_engine():  # Memory belongs to a run, so a program must be loaded
            return
        if self._memory_window_open():
            self.memory_window.lift()  # Already open: just bring it in front
        else:
            self.memory_window = MemoryWindow(self, self.engine, self.refresh)  # After a preload: redraw all
        self.refresh()  # Fill it with the current cycle

    def _has_engine(self):  # Buttons do nothing (with a message) until a program is loaded
        if self.engine is None:
            messagebox.showinfo("No program", "Load a program first.")
            return False
        return True

    def previous(self):  # Shows the previous saved cycle (nothing is recomputed)
        if self._has_engine():
            self.engine.previous()
            self.refresh()

    def next(self):  # Shows the next cycle, simulating it if it is new
        if self._has_engine():
            self.engine.next()
            self.refresh()

    def run_to_end(self):  # Simulates until every component is idle
        if self._has_engine():
            try:
                self.engine.run()
            except RuntimeError as error:  # Engine's safety stop (program never finishes)
                messagebox.showerror("Run stopped", str(error))
            self.refresh()

    def reset(self):  # Back to cycle 0 with a fresh state
        if self._has_engine():
            self.engine.reset()
            self.refresh()

    def load_program(self):  # Asks for a .txt file and builds a new engine from it
        if self.on_load is None:  # main.py sets this when Member 1's parser and simulator exist
            messagebox.showinfo("Not ready yet", "Loading programs needs the parser and simulator (Member 1).")
            return
        path = filedialog.askopenfilename(filetypes=[("MIPS program", "*.txt"), ("All files", "*.*")])
        if path == "":  # The user pressed Cancel
            return
        with open(path, encoding="utf-8") as file:  # Read the whole program text
            text = file.read()
        try:
            engine = self.on_load(text)  # Parse + build
            self._clear_totals()  # A new program: old totals do not apply
            self.set_engine(engine)  # Shows cycle 0
        except ValueError as error:  # Parser errors, e.g. "Line 5: unknown opcode FOO"
            messagebox.showerror("Program error", str(error))

    def preload_register(self, name, text):  # Clarification 11: the user preloads a register before the run
        if self.engine is None:  # Nothing to preload into yet
            return
        if self.engine.cycle != 0:  # Only before the run (Reset first to change a preload)
            messagebox.showinfo("Run already started", "Press Reset, then edit the register.")
            return
        if name.startswith("R"):  # Integer register: int value
            self.engine.config.int_registers[name] = int(text)
        else:  # FP register: float value
            self.engine.config.fp_registers[name] = float(text)
        self._clear_totals()  # Other values can change the run (e.g. loop counts)
        self.engine.reset()  # Rebuilds the register file with the new preload
        self.refresh()  # Show the new value

    def open_config(self):  # Config button: latencies, station sizes and cache settings (Member 5)
        base = self.engine.config if self.engine is not None else self.settings  # Settings in use now
        config = ask_config(self, base)  # None if the user pressed Cancel
        if config is None:
            return
        self.settings = config  # Also kept for the next program loaded
        self._clear_totals()  # Old totals were measured with other settings
        if self.engine is not None:  # Restart the loaded program with the new settings, at cycle 0
            self.set_engine(Engine(config, self.engine.program, self.engine.build_components))

    def _clear_totals(self):  # Forget both modes' totals (program, settings or preload changed)
        self.totals = {"tomasulo": None, "pipeline": None}

    def change_mode(self):  # Clarification 6: switching mode resets the run; only one simulator runs
        if self.engine is None:  # A mode needs a loaded program
            messagebox.showinfo("No program", "Load a program first.")
            self.mode.set("tomasulo")  # Back to the default mode
            return
        config, program = self.engine.config, self.engine.program  # Same program and settings in both modes
        try:
            if self.mode.get() == "pipeline":  # Regular pipeline is Member 5's core/pipeline.py
                self.tomasulo_build = self.engine.build_components  # Remember how to rebuild Tomasulo later
                self.set_engine(make_pipeline_engine(config, program))  # New engine = fresh run at cycle 0
            elif getattr(self, "tomasulo_build", None) is None:  # Started in regular mode: no Tomasulo run known
                messagebox.showinfo("No Tomasulo run", "Load the program in Tomasulo mode first.")
                self.mode.set("pipeline")  # Stay in regular mode
            else:
                self.set_engine(Engine(config, program, self.tomasulo_build))  # Fresh Tomasulo run at cycle 0
        except (ValueError, ImportError) as error:  # e.g. DADDI/BNE are refused in regular mode
            messagebox.showerror("Cannot switch mode", str(error))
            self.mode.set("tomasulo")  # Stay in Tomasulo mode with the old run
