// SHARED: opcode tables and small helpers used by every part of the simulator.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

public class Opcodes { // Only static methods: call them as Opcodes.opTypeOf("L.D"), no object needed

    // Every opcode we support, in the order the config form lists them
    public static final String[] ALL_OPCODES = {
            "ADD.D", "SUB.D", "ADD.S", "SUB.S", // FP add/sub
            "MUL.D", "MUL.S", // FP multiply
            "DIV.D", "DIV.S", // FP divide
            "ADDI", "SUBI", "DADDI", "DSUBI", // Integer ALU: 32-bit, then 64-bit
            "LW", "LD", "L.S", "L.D", // Loads
            "SW", "SD", "S.S", "S.D", // Stores
            "BEQ", "BNE", "BEQZ", "BNEZ"}; // Branches (BEQZ/BNEZ compare one register with 0, as in Lecture 13)

    public static OpType opTypeOf(String opcode) { // Category of an opcode, e.g. "L.D" -> OpType.LOAD; null if unknown
        switch (opcode) {
            case "ADD.D": case "SUB.D": case "ADD.S": case "SUB.S":
                return OpType.FP_ADD; // Add/sub
            case "MUL.D": case "MUL.S":
                return OpType.FP_MUL; // Multiply
            case "DIV.D": case "DIV.S":
                return OpType.FP_DIV; // Divide
            case "ADDI": case "SUBI": case "DADDI": case "DSUBI":
                return OpType.INT_ALU; // Integer add/sub immediate
            case "LW": case "LD": case "L.S": case "L.D":
                return OpType.LOAD; // Loads
            case "SW": case "SD": case "S.S": case "S.D":
                return OpType.STORE; // Stores
            case "BEQ": case "BNE": case "BEQZ": case "BNEZ":
                return OpType.BRANCH; // Branches
            default:
                return null; // Not an opcode we support
        }
    }

    public static StationKind stationFor(OpType type) { // Which station kind a category issues to
        switch (type) {
            case FP_ADD:
                return StationKind.FP_ADD; // Add/sub go to A stations
            case FP_MUL:
            case FP_DIV:
                return StationKind.FP_MUL; // Multiply and divide share the M stations (as in the lectures)
            case INT_ALU:
                return StationKind.INT; // ADDI/SUBI go to I stations
            case LOAD:
                return StationKind.LOAD; // Loads go to load buffers
            case STORE:
                return StationKind.STORE; // Stores go to store buffers
            default:
                return StationKind.BRANCH; // Branches go to B stations
        }
    }

    public static int accessSize(String opcode) { // Bytes a load/store reads or writes; 0 if it is not a load/store
        switch (opcode) {
            case "LW": case "SW": case "L.S": case "S.S":
                return 4; // Words and singles: 4 bytes
            case "LD": case "SD": case "L.D": case "S.D":
                return 8; // Double words and doubles: 8 bytes
            default:
                return 0; // Not a memory instruction
        }
    }

    public static int intResultBits(String opcode) { // Width of an integer result
        if (opcode.equals("ADDI") || opcode.equals("SUBI")) {
            return 32; // ADDI/SUBI compute on 32 bits and sign-extend to 64 (MIPS64)
        }
        return 64; // DADDI, DSUBI and loads use all 64 bits
    }

    public static String normalizeOpcode(String text) { // Turns " l.d " into "L.D"; returns null if unknown
        String op = text.trim().toUpperCase(); // Remove spaces, ignore case
        if (opTypeOf(op) == null) {
            return null; // null tells the parser the opcode is invalid
        }
        return op;
    }

    public static long wrapInt(long value, int bits) { // Keeps an integer result inside a signed register of `bits` bits
        if (bits >= 64) {
            return value; // A long already has 64 bits: Java wraps around on overflow by itself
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
