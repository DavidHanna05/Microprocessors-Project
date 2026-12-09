# Every value the user can enter before a run, with defaults.
# Owner: Member 2 (Phase 0)

from dataclasses import dataclass, field  # field: gives each Config its own fresh dict as a default

from core.instruction import LATENCY_OPCODES, StationKind  # Opcodes with a latency, and the station kinds

# Default execution latency in cycles for each opcode the user can set
DEFAULT_LATENCIES = {
    "ADD.D": 2, "SUB.D": 2, "ADD.S": 2, "SUB.S": 2,  # FP add/sub
    "MUL.D": 10, "MUL.S": 10,  # FP multiply
    "DIV.D": 40, "DIV.S": 40,  # FP divide
    "ADDI": 1, "SUBI": 1,  # 32-bit integer ALU
    "DADDI": 1, "DSUBI": 1, "DSUB": 1,  # 64-bit integer ALU
    "BEQ": 1, "BNE": 1, "BEQZ": 1, "BNEZ": 1,  # Branch compare
    "LW": 1, "LD": 1, "L.S": 1, "L.D": 1,  # Loads: address calculation (cache time is added on top)
    "SW": 1, "SD": 1, "S.S": 1, "S.D": 1,  # Stores: address calculation (cache time is added on top)
}

# Default number of entries for each station/buffer kind (key = tag letter)
DEFAULT_STATION_SIZES = {
    StationKind.FP_ADD.value: 3,  # A1..A3
    StationKind.FP_MUL.value: 2,  # M1..M2
    StationKind.INT.value: 3,  # I1..I3
    StationKind.LOAD.value: 3,  # L1..L3
    StationKind.STORE.value: 3,  # S1..S3
    StationKind.BRANCH.value: 1,  # B1
}


@dataclass
class Config:
    latencies: dict = field(default_factory=lambda: dict(DEFAULT_LATENCIES))  # opcode -> cycles
    station_sizes: dict = field(default_factory=lambda: dict(DEFAULT_STATION_SIZES))  # tag letter -> count
    cache_size: int = 256  # Total cache size in bytes
    block_size: int = 16  # Bytes per cache block
    cache_hit_latency: int = 1  # Cycles for a load/store that hits
    cache_miss_penalty: int = 10  # Extra cycles added on a miss
    memory_size: int = 1024  # Bytes of main memory (addresses 0 .. memory_size-1)
    int_registers: dict = field(default_factory=dict)  # Preloaded values, e.g. {"R2": 32}
    fp_registers: dict = field(default_factory=dict)  # Preloaded values, e.g. {"F4": 2.5}
    memory_preload: dict = field(default_factory=dict)  # Preloaded memory, address -> byte value (0-255)

    @property
    def num_cache_blocks(self):  # How many blocks fit in the cache
        return self.cache_size // self.block_size

    def latency_of(self, opcode):  # Latency for one opcode, e.g. latency_of("MUL.D") -> 10
        return self.latencies[opcode]

    def memory_cycles(self, opcode, hit):  # Total cycles of a load/store: its latency + cache time
        cache_time = self.cache_hit_latency if hit else self.cache_hit_latency + self.cache_miss_penalty  # Miss pays the penalty too
        return self.latencies[opcode] + cache_time  # e.g. L.D, latency 1, miss: 1 + 1 + 10 = 12

    def size_of(self, kind):  # Entries for a StationKind, e.g. size_of(StationKind.LOAD) -> 3
        return self.station_sizes[kind.value]

    def validate(self):  # Returns a list of error messages; an empty list means the config is valid
        errors = []
        for op in LATENCY_OPCODES:  # Every opcode needs a latency of at least 1 cycle
            if self.latencies.get(op, 0) < 1:
                errors.append(f"Latency of {op} must be at least 1")
        for kind in StationKind:  # Every station kind needs at least one entry
            if self.station_sizes.get(kind.value, 0) < 1:
                errors.append(f"Size of {kind.name} stations must be at least 1")
        if self.block_size < 1:  # A block holds at least one byte
            errors.append("Block size must be at least 1 byte")
        if self.cache_size < self.block_size or self.cache_size % max(self.block_size, 1) != 0:
            errors.append("Cache size must be a whole number of blocks")  # Cache = N full blocks
        if self.cache_hit_latency < 1:  # A hit still takes at least one cycle
            errors.append("Cache hit latency must be at least 1")
        if self.cache_miss_penalty < 0:  # A penalty can be 0 but never negative
            errors.append("Cache miss penalty cannot be negative")
        if self.memory_size < self.block_size:  # Memory must hold at least one block
            errors.append("Memory must be at least one block")
        for addr, value in self.memory_preload.items():  # Preloaded bytes must be valid
            if not 0 <= int(addr) < self.memory_size:
                errors.append(f"Preload address {addr} is outside memory")
            if not 0 <= int(value) <= 255:
                errors.append(f"Preload value at {addr} must be a byte (0-255)")
        if self.int_registers.get("R0", 0) != 0:  # R0 is always 0 (Lecture 1)
            errors.append("R0 is always 0 and cannot be preloaded")
        return errors
