# Base Panel class: every panel subclasses it and implements render(snapshot).
# Also holds the shared pink theme, so every window and panel looks the same.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission

import tkinter as tk  # Python's built-in GUI library
from tkinter import ttk  # Themed widgets (Treeview tables)

# Pink theme colours (one place, so the whole program can be restyled here)
BACKGROUND = "#fff0f6"  # Window background: very light pink
PANEL = "#ffe3ef"  # Panel background: light pink
ACCENT = "#e64980"  # Buttons and table headings: strong pink
ACCENT_ACTIVE = "#c2255c"  # Button colour while pressed / under the mouse
ROW_BUSY = "#fcc2d7"  # Table rows of busy stations
TEXT = "#5c1a33"  # Dark pink-brown text, easy to read on light pink
TITLE_FONT = ("Segoe UI", 10, "bold")  # Panel and table titles
TABLE_FONT = ("Consolas", 10)  # Fixed-width font: numbers line up in tables


def apply_theme(root):  # Call once on the main window BEFORE creating any widget
    root.configure(bg=BACKGROUND)  # The window itself
    root.option_add("*Background", PANEL)  # Default background of every Tk widget created afterwards
    root.option_add("*Foreground", TEXT)  # Default text colour
    root.option_add("*Button.Background", ACCENT)  # Pink buttons with white text
    root.option_add("*Button.Foreground", "white")
    root.option_add("*Button.activeBackground", ACCENT_ACTIVE)  # Darker while pressed
    root.option_add("*Button.activeForeground", "white")
    root.option_add("*LabelFrame.Font", TITLE_FONT)  # Bold titles on framed boxes
    _style_tables()  # ttk widgets (tables) are styled separately


def _style_tables():  # Pink look for every ttk.Treeview table
    style = ttk.Style()  # Global style object of Tkinter
    style.theme_use("clam")  # "clam" lets us change heading and row colours (the Windows theme does not)
    style.configure("Treeview", background="white", fieldbackground="white", foreground=TEXT,
                    font=TABLE_FONT, rowheight=22)  # Table body
    style.configure("Treeview.Heading", background=ACCENT, foreground="white", font=TITLE_FONT)  # Header row
    style.map("Treeview.Heading", background=[("active", ACCENT_ACTIVE)])  # Header under the mouse
    style.map("Treeview", background=[("selected", ACCENT)], foreground=[("selected", "white")])  # Clicked row


class Panel(tk.Frame):  # Every panel is a frame placed in the main window's grid
    def __init__(self, master):
        super().__init__(master, bg=PANEL)  # Light pink background

    def render(self, snapshot):  # Called after every Next/Previous/Run/Reset; each panel overrides it
        pass  # A panel only COPIES values from the snapshot into its widgets (no computing)


class PlaceholderPanel(Panel):  # Fills a slot until the member who owns it delivers the real panel
    def __init__(self, master, text):
        super().__init__(master)  # Pink frame
        label = tk.Label(self, text=text, font=("Segoe UI", 10, "italic"), pady=20)  # e.g. "Coming soon"
        label.pack(fill="both", expand=True)  # Centred in the slot
