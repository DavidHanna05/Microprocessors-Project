# Demo of Member 1's part: python demo_p1.py
# Opens the full simulator (core/simulator.py, every real component) with the brief's example loop already
# loaded and F4 = 2.0, F6 = 1.0 preloaded, so each array element becomes x*2 + 1.
# "Load program" works too: pick any .txt program (a bad line shows the parser's error message).
# Owner: Member 1

import os  # Path to the example program

from core.simulator import make_engine  # Parser + all components -> Tomasulo engine
from gui.main_window import MainWindow  # The real GUI

EXAMPLE = os.path.join(os.path.dirname(__file__), "tests", "programs", "example_loop.txt")  # The brief's loop


def main():
    window = MainWindow()
    window.title("Tomasulo Simulator: Member 1 demo (brief's example loop)")
    window.settings.fp_registers.update({"F4": 2.0, "F6": 1.0})  # Same as editing F4/F6 in the registers panel
    window.on_load = lambda text: make_engine(window.settings, text)  # Same as main.py
    with open(EXAMPLE) as f:
        window.set_engine(make_engine(window.settings, f.read()))  # Start at cycle 0 with the loop loaded
    window.mainloop()  # Use Next / Previous / Run to end / Reset


if __name__ == "__main__":
    main()
