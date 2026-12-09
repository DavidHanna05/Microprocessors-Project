# Base Panel class: every panel subclasses it and implements render(snapshot).
# Also holds the shared theme, so every window and panel looks the same.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission

import tkinter as tk  # Python's built-in GUI library
from tkinter import font as tkfont  # To measure how wide a heading's text is
from tkinter import ttk  # Themed widgets (Treeview tables)

# Theme colours (one place, so the whole program can be restyled here)
BACKGROUND = "#eef1f6"  # Window background: light grey-blue
PANEL = "#ffffff"  # Panel background: white cards
BORDER = "#d5dce6"  # Thin border around each section
ACCENT = "#2563eb"  # Main colour: primary buttons, cycle counter, CDB line
ACCENT_ACTIVE = "#1d4ed8"  # Accent colour while pressed / under the mouse
HEADING = "#e7ecf4"  # Table heading row and normal buttons
HEADING_ACTIVE = "#d3dcea"  # Normal button / heading under the mouse
ROW_BUSY = "#dbeafe"  # Table rows of busy stations, buffers, registers waiting for a tag
TEXT = "#1f2937"  # Dark grey text, easy to read on white
MUTED = "#4b5563"  # Sub-titles such as "FP Add/Sub (A)"
TITLE_FONT = ("Segoe UI", 9, "bold")  # Table titles and buttons
SECTION_FONT = ("Segoe UI", 11, "bold")  # Section titles in the main window
TABLE_FONT = ("Consolas", 9)  # Fixed-width font: numbers line up in tables


def apply_theme(root):  # Call once on the main window BEFORE creating any widget
    root.configure(bg=BACKGROUND)  # The window itself
    root.option_add("*Background", PANEL)  # Default background of every Tk widget created afterwards
    root.option_add("*Foreground", TEXT)  # Default text colour
    root.option_add("*Font", ("Segoe UI", 9))  # Default font
    root.option_add("*Button.Background", HEADING)  # Normal buttons: light grey with dark text
    root.option_add("*Button.Foreground", TEXT)
    root.option_add("*Button.activeBackground", HEADING_ACTIVE)  # Darker while pressed
    root.option_add("*Button.activeForeground", TEXT)
    root.option_add("*Button.relief", "flat")  # Flat, modern buttons
    root.option_add("*Labelframe.Font", TITLE_FONT)  # Bold titles on framed boxes (Tk's class name is "Labelframe")
    root.option_add("*Labelframe.Foreground", MUTED)  # Grey sub-titles
    root.option_add("*Labelframe.relief", "flat")  # No 3D border: the title alone separates the tables
    root.option_add("*Listbox.Font", TABLE_FONT)  # Instruction queue
    root.option_add("*Listbox.selectBackground", ACCENT)
    _style_tables()  # ttk widgets (tables, scrollbars) are styled separately


def _style_tables():  # Clean look for every ttk.Treeview table
    style = ttk.Style()  # Global style object of Tkinter
    style.theme_use("clam")  # "clam" lets us change heading and row colours (the Windows theme does not)
    style.configure("Treeview", background="white", fieldbackground="white", foreground=TEXT,
                    font=TABLE_FONT, rowheight=20, borderwidth=0)  # Table body
    style.configure("Treeview.Heading", background=HEADING, foreground=TEXT, font=TITLE_FONT,
                    relief="flat", padding=(2, 3))  # Header row: light grey, dark bold text
    style.map("Treeview.Heading", background=[("active", HEADING_ACTIVE)])  # Header under the mouse
    style.map("Treeview", background=[("selected", "#bfdbfe")], foreground=[("selected", TEXT)])  # Clicked row
    style.configure("TScrollbar", background=HEADING, troughcolor=BACKGROUND, bordercolor=BACKGROUND,
                    arrowcolor=MUTED)  # Light scrollbars


def fit_columns(table):  # Keeps a table's columns inside its box: no column is cut off on small screens
    heading_font = tkfont.Font(font=TITLE_FONT)  # To measure heading text in pixels
    shares = {}  # Width each column asked for when the panel was built: its share of any extra space
    needs = {}  # Width the heading text needs, so "Remaining" never shows as "Remainin"
    for column in table["columns"]:
        shares[column] = table.column(column, "width")
        needs[column] = heading_font.measure(table.heading(column, "text")) + 14  # Text + a little margin
    table.fit_needs = needs  # Kept on the table so shrink_columns can use it later
    shrink_columns(table)  # Ask for little space at first: neighbouring tables then share the width fairly

    def fill_width(available):  # Sets the column widths so they add up to the table's width
        if available < 50:  # Not drawn yet
            return
        extra = available - sum(needs.values())  # Space left after every heading fits
        total_share = sum(shares.values())
        for column in shares:
            if extra >= 0:  # Room for all headings: share the rest like the panel's original widths
                width = needs[column] + extra * shares[column] // total_share
            else:  # Very narrow: shrink every column by the same factor
                width = needs[column] * available // sum(needs.values())
            table.column(column, width=max(24, width))

    def on_resize(event):  # Runs whenever the table gets a new size (window opened, resized, maximised)
        fill_width(event.width)

    table.fit_width = fill_width  # Kept on the table so the main window can call it again after sharing
    table.bind("<Configure>", on_resize, add="+")  # add="+": keep any binding the panel made itself


def shrink_columns(table):  # Every column back to the width its heading needs (before the window shares space)
    for column, width in table.fit_needs.items():
        table.column(column, width=width, stretch=False)
    table.configure(displaycolumns=table["displaycolumns"])  # Makes Tk recompute how wide the table asks to be


class Panel(tk.Frame):  # Every panel is a frame placed in the main window's grid
    def __init__(self, master):
        super().__init__(master, bg=PANEL)  # White background

    def render(self, snapshot):  # Called after every Next/Previous/Run/Reset; each panel overrides it
        pass  # A panel only COPIES values from the snapshot into its widgets (no computing)


class PlaceholderPanel(Panel):  # Fills a slot until the member who owns it delivers the real panel
    def __init__(self, master, text):
        super().__init__(master)  # White frame
        label = tk.Label(self, text=text, font=("Segoe UI", 10, "italic"), pady=20)  # e.g. "Coming soon"
        label.pack(fill="both", expand=True)  # Centred in the slot
