// SHARED: one parsed program line. A record never changes after it is made
// (a loop issues the same Instruction many times).
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list for sources()
import java.util.List; // List type

public record Instruction( // record: Java writes the constructor, getters (index(), opcode(), ...), equals and hashCode
        int index, // Position in the program (0, 1, 2, ...), used as the PC and for branch targets
        String opcode, // Normalized opcode, e.g. "L.D"
        String dest, // Register written (F2 in MUL.D F2,F0,F4); null for stores and branches
        String src1, // First source: Fs/Rs, base register of a load/store, or first compared register
        String src2, // Second source: Ft, the value register of a store, or second compared register (null for BEQZ/BNEZ)
        Integer immediate, // ADDI/SUBI immediate, or the offset of a load/store; null if none
        String targetLabel, // Branch target as written, e.g. "LOOP"
        Integer targetIndex, // Branch target resolved by the parser to an instruction index
        String label, // Label placed on this instruction, e.g. "LOOP"
        String raw) { // Original line text, shown in the GUI

    public OpType opType() { // Category of this instruction, e.g. OpType.LOAD
        return Opcodes.OPCODES.get(opcode);
    }

    public StationKind stationKind() { // Station kind it must wait in, e.g. StationKind.LOAD
        return Opcodes.STATION_FOR.get(opType());
    }

    public Integer accessSize() { // Bytes accessed in memory (null for non-memory instructions)
        return Opcodes.ACCESS_SIZE.get(opcode);
    }

    public List<String> sources() { // Registers this instruction reads (for RAW checks and renaming)
        List<String> result = new ArrayList<>(); // Starts empty
        if (src1 != null) result.add(src1); // First source, if any
        if (src2 != null) result.add(src2); // Second source, if any
        return result;
    }

    public Instruction withTargetIndex(int newTargetIndex) { // Copy with the branch target filled in (used by the parser)
        return new Instruction(index, opcode, dest, src1, src2, immediate, targetLabel, newTargetIndex, label, raw);
    }

    @Override
    public String toString() { // Printable form, used in tables
        return (raw == null || raw.isEmpty()) ? opcode : raw; // The original line if we have it
    }
}
