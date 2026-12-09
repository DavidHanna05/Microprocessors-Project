# Demo of Member 5's part before integration: python demo_p5.py [program.txt]
# Opens the real main window in REGULAR PIPELINE mode with the real pipeline, registers, cache and memory.
# Default program: tests/programs/pipeline_demo.txt. "Load program" also works here, for any .txt the
# regular pipeline runs (see SUPPORTED in core/pipeline.py). "Config" changes latencies and cache settings
# (restarts at cycle 0). Programs are read with Member 1's parser.
# Owner: Member 5

import sys  # Command-line argument: the program file to open

from core.engine import Engine  # Real cycle loop
from core.parser import parse_program  # Member 1: program text -> list of Instruction
from core.pipeline import build_pipeline  # Member 5: the regular pipeline
from gui.main_window import MainWindow  # The real GUI

DEFAULT_PROGRAM = "tests/programs/pipeline_demo.txt"


def read_program(text):  # Member 1's parser; the pipeline itself refuses opcodes regular mode does not run
    return parse_program(text)


def main():
    window = MainWindow()
    window.title("Tomasulo Simulator: Member 5 demo (regular pipeline)")
    window.mode.set("pipeline")  # The mode switch shows regular mode
    window.on_load = lambda text: Engine(window.settings, read_program(text), build_pipeline)  # Load button
    path = sys.argv[1] if len(sys.argv) > 1 else DEFAULT_PROGRAM
    with open(path, encoding="utf-8") as file:
        window.set_engine(window.on_load(file.read()))  # Cycle 0 of the program
    window.mainloop()  # Next / Previous / Run to end / Reset / Config / Memory


if __name__ == "__main__":
    main()
