# Demo of Member 2's part before integration: python demo_p2.py
# Opens the real main window and runs the REAL stations and CDB on Lecture 11-12 Example 1.
# Loads, the branch unit and the issue unit are the small fakes from tests/test_cdb.py
# (register values are given by hand), so only the stations and CDB panel shows real data.
# Owner: Member 2

from core.config import Config  # Default latencies: ADD/SUB 2, MUL 10, DIV 40
from core.engine import Engine  # Real cycle loop
from gui.main_window import MainWindow  # The real GUI
from tests.test_cdb import build, ins  # Registers real stations/CDB + fake loads/branch/issue

# Lecture 11-12 Example 1: {issue cycle: what is issued}. Loads end in cycles 3 and 4 (fake).
LECTURE_EXAMPLE = {
    1: ("load", ins("L.D", "F6", "R2", immediate=34, index=0, raw="L.D F6, 34(R2)"), 8.0, 3),  # F6 = 8.0
    2: ("load", ins("L.D", "F2", "R3", immediate=45, index=1, raw="L.D F2, 45(R3)"), 2.0, 4),  # F2 = 2.0
    3: ("rs", ins("MUL.D", "F0", "F2", "F4", index=2, raw="MUL.D F0, F2, F4"), None, 3.0, "L2", None),
    4: ("rs", ins("SUB.D", "F8", "F6", "F2", index=3, raw="SUB.D F8, F6, F2"), 8.0, None, None, "L2"),
    5: ("rs", ins("DIV.D", "F10", "F0", "F6", index=4, raw="DIV.D F10, F0, F6"), None, 8.0, "M1", None),
    6: ("rs", ins("ADD.D", "F6", "F8", "F2", index=5, raw="ADD.D F6, F8, F2"), None, 2.0, "A1", None),
}


def demo_build(engine):  # Called by the engine at start AND on every Reset
    build(engine)  # Same components as the CDB tests
    engine.get("issue").plan = dict(LECTURE_EXAMPLE)  # A fresh copy: the fake issue unit empties its plan


def main():  # Opens the window with the example loaded at cycle 0
    window = MainWindow()  # Pink main window with every panel slot
    window.title("Tomasulo Simulator: Member 2 demo (Lecture 11-12 Example 1)")
    window.set_engine(Engine(Config(), [], demo_build))  # Real engine, cycle 0
    window.mainloop()  # Use Next / Previous / Run to end / Reset


if __name__ == "__main__":
    main()
