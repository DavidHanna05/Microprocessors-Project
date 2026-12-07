// SHARED: one parsed program line. It never changes after it is made
// (a loop issues the same Instruction many times), so all fields are private and final with getters only.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list for getSources()

public class Instruction {
    private final int index; // Position in the program (0, 1, 2, ...), used as the PC and for branch targets
    private final String opcode; // Normalized opcode, e.g. "L.D"
    private final String dest; // Register written (F2 in MUL.D F2,F0,F4); null for stores and branches
    private final String src1; // First source: Fs/Rs, base register of a load/store, or first compared register
    private final String src2; // Second source: Ft, the value register of a store, or second compared register (null for BEQZ/BNEZ)
    private final int immediate; // ADDI/SUBI immediate, or the offset of a load/store (0 if none)
    private final String targetLabel; // Branch target as written, e.g. "LOOP" (null if not a branch)
    private final int targetIndex; // Branch target resolved by the parser to an instruction index (-1 = not resolved yet)
    private final String label; // Label placed on this instruction, e.g. "LOOP" (null if none)
    private final String raw; // Original line text, shown in the front end

    public Instruction(int index, String opcode, String dest, String src1, String src2, int immediate,
                       String targetLabel, int targetIndex, String label, String raw) {
        this.index = index; // Copy every argument into its field
        this.opcode = opcode;
        this.dest = dest;
        this.src1 = src1;
        this.src2 = src2;
        this.immediate = immediate;
        this.targetLabel = targetLabel;
        this.targetIndex = targetIndex;
        this.label = label;
        this.raw = raw;
    }

    // Getters: the only way to read the fields
    public int getIndex() { return index; }
    public String getOpcode() { return opcode; }
    public String getDest() { return dest; }
    public String getSrc1() { return src1; }
    public String getSrc2() { return src2; }
    public int getImmediate() { return immediate; }
    public String getTargetLabel() { return targetLabel; }
    public int getTargetIndex() { return targetIndex; }
    public String getLabel() { return label; }
    public String getRaw() { return raw; }

    public OpType getOpType() { // Category of this instruction, e.g. OpType.LOAD
        return Opcodes.opTypeOf(opcode);
    }

    public StationKind getStationKind() { // Station kind it must wait in, e.g. StationKind.LOAD
        return Opcodes.stationFor(getOpType());
    }

    public int getAccessSize() { // Bytes accessed in memory (0 for non-memory instructions)
        return Opcodes.accessSize(opcode);
    }

    public ArrayList<String> getSources() { // Registers this instruction reads (for RAW checks and renaming)
        ArrayList<String> result = new ArrayList<>(); // Starts empty
        if (src1 != null) result.add(src1); // First source, if any
        if (src2 != null) result.add(src2); // Second source, if any
        return result;
    }

    public Instruction withTargetIndex(int newTargetIndex) { // Copy with the branch target filled in (used by the parser)
        return new Instruction(index, opcode, dest, src1, src2, immediate, targetLabel, newTargetIndex, label, raw);
    }

    @Override
    public String toString() { // Printable form, used in tables
        if (raw == null || raw.isEmpty()) {
            return opcode; // No original text: show the opcode
        }
        return raw; // The original line
    }
}
