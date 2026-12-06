// SHARED: opcode tables and small helpers used by every part of the simulator.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.Collections; // unmodifiableMap: a table nobody can change by mistake
import java.util.LinkedHashMap; // A map that remembers the order entries were added
import java.util.List; // List.copyOf for the list of opcodes
import java.util.Map; // Map.of for small fixed tables

public final class Opcodes { // Only static tables and helpers live here
    private Opcodes() { // Private constructor: nobody needs an Opcodes object
    }

    // Every opcode we support, mapped to its category (LinkedHashMap keeps this order for the config form)
    public static final Map<String, OpType> OPCODES; // Filled in the static block below

    // Result width of integer ALU ops: ADDI/SUBI compute on 32 bits and sign-extend to 64 (MIPS64)
    public static final Map<String, Integer> INT_RESULT_BITS = Map.of(
            "ADDI", 32, "SUBI", 32, // 32-bit add/sub immediate
            "DADDI", 64, "DSUBI", 64); // 64-bit (double word) add/sub immediate

    // Which station kind each category issues to
    public static final Map<OpType, StationKind> STATION_FOR = Map.of(
            OpType.FP_ADD, StationKind.FP_ADD, // Add/sub go to A stations
            OpType.FP_MUL, StationKind.FP_MUL, // Multiply goes to M stations
            OpType.FP_DIV, StationKind.FP_MUL, // Divide shares the M stations (as in the lectures)
            OpType.INT_ALU, StationKind.INT, // ADDI/SUBI go to I stations
            OpType.LOAD, StationKind.LOAD, // Loads go to load buffers
            OpType.STORE, StationKind.STORE, // Stores go to store buffers
            OpType.BRANCH, StationKind.BRANCH); // Branches go to B stations

    // Bytes read or written by each memory instruction (memory is byte-addressable)
    public static final Map<String, Integer> ACCESS_SIZE = Map.of(
            "LW", 4, "SW", 4, "L.S", 4, "S.S", 4, // Words and singles: 4 bytes
            "LD", 8, "SD", 8, "L.D", 8, "S.D", 8); // Double words and doubles: 8 bytes

    // Opcodes whose latency the user sets: all of them (loads/stores also add cache time on top)
    public static final List<String> LATENCY_OPCODES; // Filled in the static block below

    static { // Runs once, when the class is first used
        Map<String, OpType> ops = new LinkedHashMap<>(); // Keeps the order below
        ops.put("ADD.D", OpType.FP_ADD); ops.put("SUB.D", OpType.FP_ADD); // Double precision add/sub
        ops.put("ADD.S", OpType.FP_ADD); ops.put("SUB.S", OpType.FP_ADD); // Single precision add/sub
        ops.put("MUL.D", OpType.FP_MUL); ops.put("MUL.S", OpType.FP_MUL); // Multiply
        ops.put("DIV.D", OpType.FP_DIV); ops.put("DIV.S", OpType.FP_DIV); // Divide
        ops.put("ADDI", OpType.INT_ALU); ops.put("SUBI", OpType.INT_ALU); // 32-bit add/sub immediate
        ops.put("DADDI", OpType.INT_ALU); ops.put("DSUBI", OpType.INT_ALU); // 64-bit add/sub immediate
        ops.put("LW", OpType.LOAD); ops.put("LD", OpType.LOAD); // Integer loads (word, double word)
        ops.put("L.S", OpType.LOAD); ops.put("L.D", OpType.LOAD); // FP loads (single, double)
        ops.put("SW", OpType.STORE); ops.put("SD", OpType.STORE); // Integer stores
        ops.put("S.S", OpType.STORE); ops.put("S.D", OpType.STORE); // FP stores
        ops.put("BEQ", OpType.BRANCH); ops.put("BNE", OpType.BRANCH); // Branch if src1 == / != src2
        ops.put("BEQZ", OpType.BRANCH); ops.put("BNEZ", OpType.BRANCH); // Branch if src1 == / != 0 (src2 stays null), as in Lecture 13
        OPCODES = Collections.unmodifiableMap(ops); // Nobody can add or remove opcodes later
        LATENCY_OPCODES = List.copyOf(OPCODES.keySet()); // Same order as above
    }

    public static String normalizeOpcode(String text) { // Turns "l.d" into "L.D"; returns null if unknown
        String op = text.strip().toUpperCase(); // Case-insensitive input
        return OPCODES.containsKey(op) ? op : null; // null tells the parser the opcode is invalid
    }

    public static long wrapInt(long value, int bits) { // Keeps an integer result inside a signed register of `bits` bits
        if (bits >= 64) { // A long already has exactly 64 bits: Java wraps around on overflow by itself
            return value;
        }
        int shift = 64 - bits; // How many top bits do not belong to the register
        return (value << shift) >> shift; // << drops those bits; >> copies the sign bit back (two's complement)
    } // e.g. wrapInt(2147483648L, 32) -> -2147483648

    public static String makeTag(StationKind kind, int number) { // makeTag(StationKind.FP_ADD, 2) -> "A2"
        return kind.letter + number; // Letter of the station kind followed by its 1-based number
    }

    public static char registerFileOf(String reg) { // "F4" -> 'F', "R1" -> 'R'
        return Character.toUpperCase(reg.charAt(0)); // First letter says which register file a register belongs to
    }
}
