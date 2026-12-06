// SHARED: the category of an instruction; it decides which unit runs it.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

public enum OpType { // Enum gives named constants instead of loose strings
    FP_ADD("FP add/sub"), // ADD.D, SUB.D, ADD.S, SUB.S
    FP_MUL("FP multiply"), // MUL.D, MUL.S
    FP_DIV("FP divide"), // DIV.D, DIV.S
    INT_ALU("Integer ALU"), // ADDI, SUBI (32-bit), DADDI, DSUBI (64-bit)
    LOAD("Load"), // LW, LD, L.S, L.D
    STORE("Store"), // SW, SD, S.S, S.D
    BRANCH("Branch"); // BEQ, BNE (two registers), BEQZ, BNEZ (one register vs 0)

    public final String label; // Readable name, shown in tables

    OpType(String label) { // Runs once for each constant above
        this.label = label; // Remember its readable name
    }
}
