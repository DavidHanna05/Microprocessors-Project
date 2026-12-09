# Demo of Member 5's part before integration: python demo_p5.py [program.txt]
# Opens the real main window in REGULAR PIPELINE mode with the real pipeline, registers, cache and memory.
# Default program: tests/programs/pipeline_demo.txt. "Load program" also works here, for any .txt that
# uses only ADD.D SUB.D MUL.D DIV.D L.D S.D. "Config" changes latencies and cache settings (restarts at cycle 0).
# The text reader below is a DEMO-ONLY stand-in: Member 1's parser replaces it at integration.
# Owner: Member 5

import re  # Regular expressions: checks register names and "offset(base)"
import sys  # Command-line argument: the program file to open

from core.engine import Engine  # Real cycle loop
from core.instruction import Instruction  # One program line
from core.pipeline import SUPPORTED, build_pipeline  # Member 5: the regular pipeline
from gui.main_window import MainWindow  # The real GUI

DEFAULT_PROGRAM = "tests/programs/pipeline_demo.txt"
FP_REGISTER = re.compile(r"F([0-9]|[12][0-9]|3[01])")  # F0..F31
ADDRESS = re.compile(r"#?(-?\d+)\((R([0-9]|[12][0-9]|3[01]))\)")  # e.g. 0(R1), 16(R0)


def read_program(text):  # DEMO ONLY: "MUL.D F0, F4, F6" / "L.D F2, 0(R2)" / "S.D F2, 16(R0)" -> Instructions
    program = []
    for line_no, raw in enumerate(text.splitlines(), start=1):
        line = raw.split(";")[0].split("//")[0].strip().upper()  # Drop comments, case-insensitive
        if ":" in line:  # "LOOP: L.D ..." -> labels are not needed without branches
            line = line.split(":", 1)[1].strip()
        if not line:
            continue  # Blank line or only a comment
        opcode, _, rest = line.partition(" ")
        args = [a.strip() for a in rest.split(",")] if rest.strip() else []
        if opcode not in SUPPORTED:
            raise ValueError(f"Line {line_no}: {opcode} is not supported in regular pipeline mode "
                             f"(only {', '.join(SUPPORTED)})")
        index = len(program)  # Position in the program
        if opcode in ("L.D", "S.D"):
            if len(args) != 2 or not FP_REGISTER.fullmatch(args[0]) or not ADDRESS.fullmatch(args[1]):
                raise ValueError(f"Line {line_no}: expected {opcode} Fn, offset(Rn)")
            offset, base = ADDRESS.fullmatch(args[1]).group(1, 2)
            if opcode == "L.D":
                program.append(Instruction(index, opcode, dest=args[0], src1=base, immediate=int(offset), raw=raw.strip()))
            else:  # S.D value register, offset(base)
                program.append(Instruction(index, opcode, src1=base, src2=args[0], immediate=int(offset), raw=raw.strip()))
        else:  # ADD.D / SUB.D / MUL.D / DIV.D Fd, Fs, Ft
            if len(args) != 3 or not all(FP_REGISTER.fullmatch(a) for a in args):
                raise ValueError(f"Line {line_no}: expected {opcode} Fd, Fs, Ft")
            program.append(Instruction(index, opcode, dest=args[0], src1=args[1], src2=args[2], raw=raw.strip()))
    return program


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
