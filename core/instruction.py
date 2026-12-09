# Instruction model shared by every part of the simulator.
# Owner: Member 2 (Phase 0)

from dataclasses import dataclass  # dataclass writes __init__ and __repr__ for us
from enum import Enum  # Enum gives named constants instead of loose strings


class OpType(Enum):  # The category of an instruction decides which unit runs it
    FP_ADD = "FP add/sub"  # ADD.D, SUB.D, ADD.S, SUB.S
    FP_MUL = "FP multiply"  # MUL.D, MUL.S
    FP_DIV = "FP divide"  # DIV.D, DIV.S
    INT_ALU = "Integer ALU"  # ADDI, SUBI (32-bit), DADDI, DSUBI (64-bit), DSUB (64-bit, two registers)
    LOAD = "Load"  # LW, LD, L.S, L.D
    STORE = "Store"  # SW, SD, S.S, S.D
    BRANCH = "Branch"  # BEQ, BNE (two registers), BEQZ, BNEZ (one register vs 0)


class StationKind(Enum):  # The kind of reservation station or buffer an instruction waits in
    FP_ADD = "A"  # Tags A1, A2, ... (FP add/sub stations)
    FP_MUL = "M"  # Tags M1, M2, ... (FP multiply/divide stations)
    INT = "I"  # Tags I1, I2, ... (integer stations)
    LOAD = "L"  # Tags L1, L2, ... (load buffers)
    STORE = "S"  # Tags S1, S2, ... (store buffers)
    BRANCH = "B"  # Tags B1, B2, ... (branch stations)


# Every opcode we support, mapped to its category
OPCODES = {
    "ADD.D": OpType.FP_ADD, "SUB.D": OpType.FP_ADD,  # Double precision add/sub
    "ADD.S": OpType.FP_ADD, "SUB.S": OpType.FP_ADD,  # Single precision add/sub
    "MUL.D": OpType.FP_MUL, "MUL.S": OpType.FP_MUL,  # Multiply
    "DIV.D": OpType.FP_DIV, "DIV.S": OpType.FP_DIV,  # Divide
    "ADDI": OpType.INT_ALU, "SUBI": OpType.INT_ALU,  # 32-bit add/sub immediate
    "DADDI": OpType.INT_ALU, "DSUBI": OpType.INT_ALU,  # 64-bit (double word) add/sub immediate
    "DSUB": OpType.INT_ALU,  # 64-bit subtract of two registers: DSUB Rd, Rs, Rt (Tutorial 2, Exercise 1)
    "LW": OpType.LOAD, "LD": OpType.LOAD,  # Integer loads (word, double word)
    "L.S": OpType.LOAD, "L.D": OpType.LOAD,  # FP loads (single, double)
    "SW": OpType.STORE, "SD": OpType.STORE,  # Integer stores
    "S.S": OpType.STORE, "S.D": OpType.STORE,  # FP stores
    "BEQ": OpType.BRANCH, "BNE": OpType.BRANCH,  # Branch if src1 == / != src2
    "BEQZ": OpType.BRANCH, "BNEZ": OpType.BRANCH,  # Branch if src1 == / != 0 (src2 stays None), as in Lecture 13
}

# Result width of integer ALU ops: ADDI/SUBI compute on 32 bits and sign-extend to 64 (MIPS64)
INT_RESULT_BITS = {"ADDI": 32, "SUBI": 32, "DADDI": 64, "DSUBI": 64, "DSUB": 64}

# Integer ALU ops whose second operand is a register (src2), not an immediate
INT_REGISTER_OPS = ("DSUB",)

# Which station kind each category issues to
STATION_FOR = {
    OpType.FP_ADD: StationKind.FP_ADD,  # Add/sub go to A stations
    OpType.FP_MUL: StationKind.FP_MUL,  # Multiply goes to M stations
    OpType.FP_DIV: StationKind.FP_MUL,  # Divide shares the M stations (as in the lectures)
    OpType.INT_ALU: StationKind.INT,  # ADDI/SUBI go to I stations
    OpType.LOAD: StationKind.LOAD,  # Loads go to load buffers
    OpType.STORE: StationKind.STORE,  # Stores go to store buffers
    OpType.BRANCH: StationKind.BRANCH,  # Branches go to B stations
}

# Bytes read or written by each memory instruction (memory is byte-addressable)
ACCESS_SIZE = {"LW": 4, "SW": 4, "L.S": 4, "S.S": 4, "LD": 8, "SD": 8, "L.D": 8, "S.D": 8}

# Opcodes whose latency the user sets: all of them (loads/stores also add cache time on top)
LATENCY_OPCODES = list(OPCODES)


def normalize_opcode(text):  # Turns "l.d" into "L.D"; returns None if unknown
    op = text.strip().upper()  # Case-insensitive input
    return op if op in OPCODES else None  # None tells the parser the opcode is invalid


# Python ints never overflow, but a register has a fixed number of bits: a result that is too big
# wraps around like an odometer (999 -> 000), and the upper half of the range means negative numbers.
def wrap_int(value, bits):  # Keeps an integer result inside a signed register of `bits` bits
    value &= (1 << bits) - 1  # Roll over: keep only the lowest `bits` bits (0 .. 2^bits - 1)
    if value >= 1 << (bits - 1):  # Upper half (top bit is 1) = a negative number
        value -= 1 << bits  # Shift it down into the negatives (two's complement), e.g. 4 bits: 15 -> -1
    return value  # e.g. wrap_int(2**31 - 1 + 1, 32) -> -2147483648; small values come back unchanged


def make_tag(kind, number):  # make_tag(StationKind.FP_ADD, 2) -> "A2"
    return f"{kind.value}{number}"  # Letter of the station kind followed by its 1-based number


def register_file_of(reg):  # "F4" -> "F", "R1" -> "R"
    return reg[0].upper()  # First letter says which register file a register belongs to


@dataclass(frozen=True)  # frozen: an instruction never changes after parsing (a loop issues the same one many times)
class Instruction:
    index: int  # Position in the program (0, 1, 2, ...), used as the PC and for branch targets
    opcode: str  # Normalized opcode, e.g. "L.D"
    dest: str | None = None  # Register written (F2 in MUL.D F2,F0,F4); None for stores and branches
    src1: str | None = None  # First source: Fs/Rs, base register of a load/store, or first compared register
    src2: str | None = None  # Second source: Ft, the value register of a store, or second compared register (None for BEQZ/BNEZ)
    immediate: int | None = None  # ADDI/SUBI immediate, or the offset of a load/store
    target_label: str | None = None  # Branch target as written, e.g. "LOOP"
    target_index: int | None = None  # Branch target resolved by the parser to an instruction index
    label: str | None = None  # Label placed on this instruction, e.g. "LOOP"
    raw: str = ""  # Original line text, shown in the GUI

    @property
    def op_type(self):  # Category of this instruction, e.g. OpType.LOAD
        return OPCODES[self.opcode]

    @property
    def station_kind(self):  # Station kind it must wait in, e.g. StationKind.LOAD
        return STATION_FOR[self.op_type]

    @property
    def access_size(self):  # Bytes accessed in memory (None for non-memory instructions)
        return ACCESS_SIZE.get(self.opcode)

    @property
    def sources(self):  # Registers this instruction reads (for RAW checks and renaming)
        return [r for r in (self.src1, self.src2) if r is not None]

    def __str__(self):  # Printable form, used in tables
        return self.raw or self.opcode


@dataclass  # Not frozen: the cycle fields are filled in while the instruction runs
class IssuedInstruction:  # One issue of an Instruction (a loop issues the same Instruction many times)
    issue_no: int  # 1, 2, 3, ... counts every issue in the whole run; smaller = older
    instruction: Instruction  # The parsed program line this issue comes from
    iteration: int  # How many times this line has been issued so far (1 = first time), shown like Lecture 13
    tag: str | None = None  # Station/buffer it was issued to, e.g. "L1"
    issue_cycle: int | None = None  # Cycle it was issued
    exec_start: int | None = None  # First cycle of execution
    exec_end: int | None = None  # Last cycle of execution ("Execution Complete" in the lectures)
    write_cycle: int | None = None  # Cycle it wrote its result (CDB, or memory for a store)
    flushed: bool = False  # True if removed after a wrong branch prediction

    @property
    def finished(self):  # True once it has written its result
        return self.write_cycle is not None

    def is_older_than(self, other):  # Program order between two issues (used by CDB, clashes, flush)
        return self.issue_no < other.issue_no  # Issued earlier means older

    def __str__(self):  # e.g. "#9 L.D F0, 0(R1) (iteration 2)"
        return f"#{self.issue_no} {self.instruction} (iteration {self.iteration})"

