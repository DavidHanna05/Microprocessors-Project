# Puts the whole Tomasulo processor together: registers every member's component with the engine.
# Owner: Member 1 (integration)

from core.branch import BranchUnit  # Member 4: B stations + 2-bit predictor, flush on a misprediction
from core.cache import Cache  # Member 4: fully associative data cache
from core.cdb import CDB  # Member 2: one broadcast per cycle, oldest first
from core.engine import Engine  # The cycle loop
from core.issue import IssueUnit  # Member 1: in-order issue, renaming, address computation
from core.load_store import LoadStoreBuffers  # Member 3: load/store buffers and address clashes
from core.memory import Memory  # Member 3: byte-addressable memory
from core.parser import parse_program  # Member 1: text -> list of Instruction
from core.registers import RegisterFiles  # Member 4: R0-R31 and F0-F31 with Qi
from core.stations import ReservationStations  # Member 2: A, M and I stations

# (name, class) in the agreed run order (CLAUDE.md "Component names and run order").
# This is also the order inside each phase: e.g. the branch resolves (write result) before the CDB
# broadcasts, and the issue unit runs last, so it sees this cycle's broadcast.
COMPONENTS = [
    ("registers", RegisterFiles),
    ("memory", Memory),
    ("cache", Cache),
    ("stations", ReservationStations),
    ("load_store", LoadStoreBuffers),
    ("branch", BranchUnit),
    ("cdb", CDB),
    ("issue", IssueUnit),
]


def build(engine):  # Called by Engine at the start and again on every Reset: a fresh state each time
    for name, component_class in COMPONENTS:
        engine.add_component(name, component_class(engine))  # Others find it with engine.get(name)


def make_engine(config, text):  # Program text -> Tomasulo engine at cycle 0 (raises ValueError on a bad program)
    return Engine(config, parse_program(text), build)
