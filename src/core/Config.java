// SHARED: every value the user can enter before a run, with defaults.
// A plain data holder, so the fields are public: config.cacheSize = 512;
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list for the error messages
import java.util.Collections; // unmodifiableMap for the default tables
import java.util.HashMap; // Plain map for the preloaded values
import java.util.LinkedHashMap; // Map that keeps the order keys were added
import java.util.List; // List type
import java.util.Map; // Map type

public class Config {
    // Default execution latency in cycles for each opcode the user can set
    public static final Map<String, Integer> DEFAULT_LATENCIES; // Filled in the static block below

    // Default number of entries for each station/buffer kind (key = tag letter)
    public static final Map<String, Integer> DEFAULT_STATION_SIZES; // Filled in the static block below

    static { // Runs once, when the class is first used
        Map<String, Integer> lat = new LinkedHashMap<>(); // Keeps the order below
        lat.put("ADD.D", 2); lat.put("SUB.D", 2); lat.put("ADD.S", 2); lat.put("SUB.S", 2); // FP add/sub
        lat.put("MUL.D", 10); lat.put("MUL.S", 10); // FP multiply
        lat.put("DIV.D", 40); lat.put("DIV.S", 40); // FP divide
        lat.put("ADDI", 1); lat.put("SUBI", 1); // 32-bit integer ALU
        lat.put("DADDI", 1); lat.put("DSUBI", 1); // 64-bit integer ALU
        lat.put("BEQ", 1); lat.put("BNE", 1); lat.put("BEQZ", 1); lat.put("BNEZ", 1); // Branch compare
        lat.put("LW", 1); lat.put("LD", 1); lat.put("L.S", 1); lat.put("L.D", 1); // Loads: address calculation (cache time is added on top)
        lat.put("SW", 1); lat.put("SD", 1); lat.put("S.S", 1); lat.put("S.D", 1); // Stores: address calculation (cache time is added on top)
        DEFAULT_LATENCIES = Collections.unmodifiableMap(lat); // Defaults never change; each Config copies them

        Map<String, Integer> sizes = new LinkedHashMap<>(); // Keeps the order below
        sizes.put(StationKind.FP_ADD.letter, 3); // A1..A3
        sizes.put(StationKind.FP_MUL.letter, 2); // M1..M2
        sizes.put(StationKind.INT.letter, 3); // I1..I3
        sizes.put(StationKind.LOAD.letter, 3); // L1..L3
        sizes.put(StationKind.STORE.letter, 3); // S1..S3
        sizes.put(StationKind.BRANCH.letter, 1); // B1
        DEFAULT_STATION_SIZES = Collections.unmodifiableMap(sizes); // Defaults never change
    }

    public Map<String, Integer> latencies = new LinkedHashMap<>(DEFAULT_LATENCIES); // opcode -> cycles (own copy per Config)
    public Map<String, Integer> stationSizes = new LinkedHashMap<>(DEFAULT_STATION_SIZES); // tag letter -> count
    public int cacheSize = 256; // Total cache size in bytes
    public int blockSize = 16; // Bytes per cache block
    public int cacheHitLatency = 1; // Cycles for a load/store that hits
    public int cacheMissPenalty = 10; // Extra cycles added on a miss
    public int memorySize = 1024; // Bytes of main memory (addresses 0 .. memorySize-1)
    public Map<String, Long> intRegisters = new HashMap<>(); // Preloaded values, e.g. {"R2": 32}
    public Map<String, Double> fpRegisters = new HashMap<>(); // Preloaded values, e.g. {"F4": 2.5}
    public Map<Integer, Integer> memoryPreload = new HashMap<>(); // Preloaded memory, address -> byte value (0-255)

    public int numCacheBlocks() { // How many blocks fit in the cache
        return cacheSize / blockSize; // Integer division, like // in Python
    }

    public int latencyOf(String opcode) { // Latency for one opcode, e.g. latencyOf("MUL.D") -> 10
        Integer cycles = latencies.get(opcode); // null if the opcode is missing
        if (cycles == null) { // Clear error instead of a NullPointerException
            throw new IllegalArgumentException("No latency set for " + opcode);
        }
        return cycles;
    }

    public int memoryCycles(String opcode, boolean hit) { // Total cycles of a load/store: its latency + cache time
        int cacheTime = hit ? cacheHitLatency : cacheHitLatency + cacheMissPenalty; // Miss pays the penalty too
        return latencyOf(opcode) + cacheTime; // e.g. L.D, latency 1, miss: 1 + 1 + 10 = 12
    }

    public int sizeOf(StationKind kind) { // Entries for a StationKind, e.g. sizeOf(StationKind.LOAD) -> 3
        return stationSizes.getOrDefault(kind.letter, 0); // 0 if missing (validate() reports it)
    }

    public List<String> validate() { // Returns a list of error messages; an empty list means the config is valid
        List<String> errors = new ArrayList<>(); // Starts empty
        for (String op : Opcodes.LATENCY_OPCODES) { // Every opcode needs a latency of at least 1 cycle
            if (latencies.getOrDefault(op, 0) < 1) {
                errors.add("Latency of " + op + " must be at least 1");
            }
        }
        for (StationKind kind : StationKind.values()) { // Every station kind needs at least one entry
            if (sizeOf(kind) < 1) {
                errors.add("Size of " + kind.name() + " stations must be at least 1");
            }
        }
        if (blockSize < 1) { // A block holds at least one byte
            errors.add("Block size must be at least 1 byte");
        }
        if (cacheSize < blockSize || cacheSize % Math.max(blockSize, 1) != 0) { // Cache = N full blocks
            errors.add("Cache size must be a whole number of blocks");
        }
        if (cacheHitLatency < 1) { // A hit still takes at least one cycle
            errors.add("Cache hit latency must be at least 1");
        }
        if (cacheMissPenalty < 0) { // A penalty can be 0 but never negative
            errors.add("Cache miss penalty cannot be negative");
        }
        if (memorySize < blockSize) { // Memory must hold at least one block
            errors.add("Memory must be at least one block");
        }
        for (Map.Entry<Integer, Integer> entry : memoryPreload.entrySet()) { // Preloaded bytes must be valid
            int addr = entry.getKey(); // Address of the byte
            int value = entry.getValue(); // Byte value
            if (addr < 0 || addr >= memorySize) {
                errors.add("Preload address " + addr + " is outside memory");
            }
            if (value < 0 || value > 255) {
                errors.add("Preload value at " + addr + " must be a byte (0-255)");
            }
        }
        if (intRegisters.getOrDefault("R0", 0L) != 0L) { // R0 is always 0 (Lecture 1)
            errors.add("R0 is always 0 and cannot be preloaded");
        }
        return errors;
    }
}
