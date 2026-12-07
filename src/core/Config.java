// SHARED: every value the user can enter before a run, with defaults.
// A plain data holder, so the fields are public: config.cacheSize = 512;
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list for the error messages
import java.util.HashMap; // key -> value table

public class Config {
    public HashMap<String, Integer> latencies = new HashMap<>(); // opcode -> cycles (defaults filled in the constructor)
    public HashMap<String, Integer> stationSizes = new HashMap<>(); // tag letter -> number of entries
    public int cacheSize = 256; // Total cache size in bytes
    public int blockSize = 16; // Bytes per cache block
    public int cacheHitLatency = 1; // Cycles for a load/store that hits
    public int cacheMissPenalty = 10; // Extra cycles added on a miss
    public int memorySize = 1024; // Bytes of main memory (addresses 0 .. memorySize-1)
    public HashMap<String, Long> intRegisters = new HashMap<>(); // Preloaded values, e.g. "R2" -> 32L
    public HashMap<String, Double> fpRegisters = new HashMap<>(); // Preloaded values, e.g. "F4" -> 2.5
    public HashMap<Integer, Integer> memoryPreload = new HashMap<>(); // Preloaded memory, address -> byte value (0-255)

    public Config() { // Fills in the default latencies and station sizes
        latencies.put("ADD.D", 2); latencies.put("SUB.D", 2); // FP add/sub
        latencies.put("ADD.S", 2); latencies.put("SUB.S", 2);
        latencies.put("MUL.D", 10); latencies.put("MUL.S", 10); // FP multiply
        latencies.put("DIV.D", 40); latencies.put("DIV.S", 40); // FP divide
        latencies.put("ADDI", 1); latencies.put("SUBI", 1); // 32-bit integer ALU
        latencies.put("DADDI", 1); latencies.put("DSUBI", 1); // 64-bit integer ALU
        latencies.put("BEQ", 1); latencies.put("BNE", 1); // Branch compare
        latencies.put("BEQZ", 1); latencies.put("BNEZ", 1);
        latencies.put("LW", 1); latencies.put("LD", 1); // Loads: address calculation (cache time is added on top)
        latencies.put("L.S", 1); latencies.put("L.D", 1);
        latencies.put("SW", 1); latencies.put("SD", 1); // Stores: address calculation (cache time is added on top)
        latencies.put("S.S", 1); latencies.put("S.D", 1);

        stationSizes.put("A", 3); // A1..A3 (FP add/sub)
        stationSizes.put("M", 2); // M1..M2 (FP multiply/divide)
        stationSizes.put("I", 3); // I1..I3 (integer)
        stationSizes.put("L", 3); // L1..L3 (load buffers)
        stationSizes.put("S", 3); // S1..S3 (store buffers)
        stationSizes.put("B", 1); // B1 (branch)
    }

    public int numCacheBlocks() { // How many blocks fit in the cache
        return cacheSize / blockSize; // Integer division
    }

    public int latencyOf(String opcode) { // Latency for one opcode, e.g. latencyOf("MUL.D") -> 10
        if (!latencies.containsKey(opcode)) { // Clear error instead of a NullPointerException
            throw new IllegalArgumentException("No latency set for " + opcode);
        }
        return latencies.get(opcode);
    }

    public int memoryCycles(String opcode, boolean hit) { // Total cycles of a load/store: its latency + cache time
        int cacheTime = cacheHitLatency; // A hit costs the hit latency...
        if (!hit) {
            cacheTime = cacheTime + cacheMissPenalty; // ...and a miss pays the penalty too
        }
        return latencyOf(opcode) + cacheTime; // e.g. L.D, latency 1, miss: 1 + 1 + 10 = 12
    }

    public int sizeOf(StationKind kind) { // Entries for a StationKind, e.g. sizeOf(StationKind.LOAD) -> 3
        return stationSizes.getOrDefault(kind.letter, 0); // 0 if missing (validate() reports it)
    }

    public ArrayList<String> validate() { // Returns a list of error messages; an empty list means the config is valid
        ArrayList<String> errors = new ArrayList<>(); // Starts empty
        for (String op : Opcodes.ALL_OPCODES) { // Every opcode needs a latency of at least 1 cycle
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
        } else if (cacheSize < blockSize || cacheSize % blockSize != 0) { // Cache = N full blocks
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
        for (int addr : memoryPreload.keySet()) { // Preloaded bytes must be valid
            int value = memoryPreload.get(addr); // Byte value at that address
            if (addr < 0 || addr >= memorySize) {
                errors.add("Preload address " + addr + " is outside memory");
            }
            if (value < 0 || value > 255) {
                errors.add("Preload value at " + addr + " must be a byte (0-255)");
            }
        }
        if (intRegisters.containsKey("R0") && intRegisters.get("R0") != 0) { // R0 is always 0 (Lecture 1)
            errors.add("R0 is always 0 and cannot be preloaded");
        }
        return errors;
    }
}
