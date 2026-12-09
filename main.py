# Entry point: run `python main.py` to open the simulator window.
# Owner: Member 4 (Phase 0), written by Member 2 with Member 4's permission
# "Load program" calls window.on_load(text): core/simulator.py parses the text and builds the
# Tomasulo engine with every member's component (see gui/main_window.py, load_program).

from core.simulator import make_engine  # Member 1: parser + all components -> Tomasulo engine
from gui.main_window import MainWindow  # The whole GUI


def main():  # Opens the window and waits for the user
    window = MainWindow()  # Empty until a program is loaded
    window.on_load = lambda text: make_engine(window.settings, text)  # Load program: uses the Config dialog's values
    window.mainloop()  # Tkinter's event loop: runs until the window is closed


if __name__ == "__main__":  # Only when started directly, not when imported by a test
    main()
