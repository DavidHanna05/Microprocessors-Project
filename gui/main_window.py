# Main window: top bar (Load, Config, Prev/Next/Run/Reset, cycle counter, mode) and the panel grid.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission

import os  # To show the loaded file's name
import tkinter as tk  # Python's built-in GUI library
from tkinter import filedialog, messagebox, ttk  # File picker, pop-up messages, scrollbar

from core.config import Config  # Settings used before any program is loaded
from core.engine import Engine  # Rebuilds a fresh Tomasulo run when switching back
from core.pipeline import make_pipeline_engine  # Member 5: regular pipeline engine
from gui.config_dialog import ask_config  # Member 5: the Config button's dialog
from gui.panel import (ACCENT, ACCENT_ACTIVE, BACKGROUND, BORDER, MUTED, PANEL, SECTION_FONT, TEXT, TITLE_FONT,
                       PlaceholderPanel, apply_theme, fit_columns, shrink_columns)  # Shared theme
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
        apply_theme(self)  # Colours and fonts, before any widget is created
        self.title("Tomasulo Simulator")  # Window title bar
        self._fill_screen()  # Never bigger than the screen (the old fixed 1500x900 was cut off on laptops)
        self.engine = None  # Set by set_engine; None until a program is loaded
        self.on_load = None  # Function(text) -> Engine, given by main.py once the parser exists
        self.mode = tk.StringVar(value="tomasulo")  # Which simulator is shown (clarification 6)
        self.memory_window = None  # Member 3's memory window, created by the Memory button
        self.settings = Config()  # Config chosen with the Config button before a program is loaded
        self.totals = {"tomasulo": None, "pipeline": None}  # Cycles of the last finished run in each mode
        self.file_name = ""  # Name of the loaded program, shown next to the cycle counter
        self._make_top_bar()  # Buttons, cycle counter, mode switch
        self.content = self._make_scroll_area()  # Everything below the top bar scrolls on small screens
        self.panels = self._make_grid()  # Every panel, in its fixed slot
        self.pipeline_panel = PipelineWindow(self.content)  # Shown instead of the grid in regular mode
        self.pipeline_panel.registers.on_edit = self.preload_register  # Register preload works in regular mode too
        self.fitted_tables = []  # Every table whose columns follow the window size
        self._fit_tables(self.grid_frame)  # Columns shrink to fit their box instead of being cut off
        self._fit_tables(self.pipeline_panel)
        self.share_job = None  # Pending "share the width again" call after a resize
        self.bind("<Configure>", self._on_window_resize)  # Window opened, maximised or resized


    # ---------- building the window ----------

    def _fill_screen(self):  # Window as big as the screen, maximised where the system allows it
        width = self.winfo_screenwidth()  # Screen size in pixels
        height = self.winfo_screenheight()
        self.geometry(str(width) + "x" + str(height) + "+0+0")  # Whole screen, top-left corner
        try:
            self.state("zoomed")  # Windows: a real maximised window (title bar and taskbar stay visible)
        except tk.TclError:  # Other systems have no "zoomed" state: the line above already fills the screen
            pass

    def _make_top_bar(self):  # The row of buttons at the top
        bar = tk.Frame(self, bg=PANEL, pady=8, padx=8)  # White bar across the top
        bar.pack(fill="x")
        tk.Frame(self, bg=BORDER, height=1).pack(fill="x")  # Thin line under the bar
        self._button(bar, "Load program", self.load_program)  # Each button calls one method
        self._button(bar, "Config", self.open_config)
        self._button(bar, "Memory", self.open_memory)  # Member 3: bytes and values of memory, preload
        self._separator(bar)  # Gap between the file buttons and the run buttons
        self._button(bar, "Reset", self.reset)
        self._button(bar, "◀ Previous", self.previous)
        self._button(bar, "Next ▶", self.next, primary=True)  # The button used most: highlighted
        self._button(bar, "Run to end", self.run_to_end, primary=True)
        self.cycle_label = tk.Label(bar, text="No program loaded", bg=PANEL, fg=ACCENT,
                                    font=("Segoe UI", 14, "bold"))  # The cycle counter
        self.cycle_label.pack(side="left", padx=(18, 6))
        self.file_label = tk.Label(bar, text="", bg=PANEL, fg=MUTED, font=("Segoe UI", 9))  # Loaded file name
        self.file_label.pack(side="left")
        self._mode_switch(bar)  # Tomasulo / regular pipeline, on the right

    def _button(self, bar, text, command, primary=False):  # One flat button in the top bar
        button = tk.Button(bar, text=text, command=command, font=TITLE_FONT, padx=12, pady=4,
                           cursor="hand2", borderwidth=0)  # Flat look, hand cursor
        if primary:  # Blue with white text; the others keep the light grey of the theme
            button.configure(bg=ACCENT, fg="white", activebackground=ACCENT_ACTIVE, activeforeground="white")
        button.pack(side="left", padx=3)  # Small gap between buttons

    def _separator(self, bar):  # A thin vertical line between groups of buttons
        tk.Frame(bar, bg=BORDER, width=1, height=24).pack(side="left", padx=8)

    def _mode_switch(self, bar):  # Two radio buttons; changing mode resets the run
        for text, value in [("Regular pipeline", "pipeline"), ("Tomasulo", "tomasulo")]:  # Right to left
            radio = tk.Radiobutton(bar, text=text, value=value, variable=self.mode, command=self.change_mode,
                                   bg=PANEL, fg=TEXT, activebackground=PANEL, selectcolor="white", font=TITLE_FONT)
            radio.pack(side="right", padx=6)  # Packed from the right edge
        tk.Label(bar, text="Mode:", bg=PANEL, fg=MUTED, font=TITLE_FONT).pack(side="right")

    def _make_scroll_area(self):  # A scrollable area below the top bar, so every panel can be reached
        holder = tk.Frame(self, bg=BACKGROUND)
        holder.pack(fill="both", expand=True)
        self.canvas = tk.Canvas(holder, bg=BACKGROUND, highlightthickness=0)  # The part that moves
        scrollbar = ttk.Scrollbar(holder, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(yscrollcommand=scrollbar.set)  # Canvas and scrollbar move together
        scrollbar.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        content = tk.Frame(self.canvas, bg=BACKGROUND)  # All panels go inside this frame
        self.content_item = self.canvas.create_window(0, 0, window=content, anchor="nw")
        content.bind("<Configure>", self._update_scroll_range)  # Content grew or shrank
        self.canvas.bind("<Configure>", self._match_window_width)  # Window resized
        self.bind_all("<MouseWheel>", self._on_mouse_wheel)  # Mouse wheel scrolls the page (Windows)
        return content

    def _update_scroll_range(self, event):  # The scrollbar covers exactly the height of the panels
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _match_window_width(self, event):  # Panels are always as wide as the window (never cut on the right)
        self.canvas.itemconfigure(self.content_item, width=event.width)

    def _on_mouse_wheel(self, event):  # Scroll the page, except over a table that scrolls by itself
        if isinstance(event.widget, (ttk.Treeview, tk.Listbox)):  # The table's own scrolling handles it
            return
        self.canvas.yview_scroll(-event.delta // 120, "units")  # One notch = 120 on Windows

    def _fit_tables(self, widget):  # Calls fit_columns on every table inside widget (and inside its children)
        for child in widget.winfo_children():
            if isinstance(child, ttk.Treeview) and child.cget("xscrollcommand") == "":  # Tables that scroll
                fit_columns(child)  # sideways (cache, stage table) keep their widths and their scrollbar
                self.fitted_tables.append(child)
            self._fit_tables(child)

    def _on_window_resize(self, event):  # After a resize, let side-by-side tables share the width equally
        if event.widget is not self:  # Every widget reports its own resizes here too: only the window counts
            return
        if self.share_job is not None:  # Many resize events arrive while dragging: only act on the last one
            self.after_cancel(self.share_job)
        self.share_job = self.after(150, self._share_width)

    def _share_width(self):  # Shrink every fitted table; each then grows back to its fair share of the space
        self.share_job = None
        for table in self.fitted_tables:  # 1. Every table asks for little space
            shrink_columns(table)
        self.update_idletasks()  # 2. Tkinter shares the window's width between the tables again
        for table in self.fitted_tables:  # 3. Every table fills the width it was given
            table.fit_width(table.winfo_width())

    def _make_grid(self):  # Places one panel per slot; returns the list of panels to render
        grid = self.grid_frame = tk.Frame(self.content, bg=BACKGROUND)  # Holds all panels (hidden in regular mode)
        grid.pack(fill="both", expand=True, padx=8, pady=8)  # Takes the whole scroll area
        for column in range(2):  # Both columns always get exactly half the width ("uniform")
            grid.columnconfigure(column, weight=1, uniform="half")
        panels = []  # Every panel, so refresh() can call render on all of them
        for row, column, title, owner in SLOTS:
            box = tk.Frame(grid, bg=PANEL, highlightthickness=1, highlightbackground=BORDER)  # White card
            box.grid(row=row, column=column, sticky="nsew", padx=5, pady=5)  # Fill the cell
            tk.Label(box, text=title, font=SECTION_FONT, fg=TEXT, bg=PANEL, anchor="w").pack(fill="x", padx=8,
                                                                                              pady=(6, 0))
            panel = self._make_panel(box, owner, title)  # The real panel, or a placeholder
            panel.pack(fill="both", expand=True, padx=4, pady=(0, 6))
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
            self.pipeline_panel.pack(fill="both", expand=True, padx=8, pady=8)
        else:
            self.pipeline_panel.pack_forget()  # Hide the pipeline view
            self.grid_frame.pack(fill="both", expand=True, padx=8, pady=8)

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
            engine = self.on_load(text)  # Parse + build (always a Tomasulo engine)
        except ValueError as error:  # Parser errors, e.g. "Line 5: unknown opcode FOO"
            messagebox.showerror("Program error", str(error))
            return
        self._clear_totals()  # A new program: old totals do not apply
        self.file_label.config(text=os.path.basename(path))  # e.g. "t5_brief_loop.txt"
        self.tomasulo_build = engine.build_components  # So switching to Tomasulo later can rebuild it
        if self.mode.get() == "pipeline":  # The user is in regular mode: stay there
            engine = self._pipeline_engine_for(engine)
        self.set_engine(engine)  # Shows cycle 0

    def _pipeline_engine_for(self, engine):  # Same program and settings in regular mode, if it can run there
        try:
            return make_pipeline_engine(engine.config, engine.program)
        except ValueError as error:  # e.g. ADDI/BNE are refused in regular mode
            messagebox.showerror("Cannot run in regular mode", str(error) + "\n\nShowing it in Tomasulo mode.")
            self.mode.set("tomasulo")  # Fall back to Tomasulo with the same program
            return engine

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
        if self.engine is None:  # No program yet: just remember the mode; Load program will use it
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
