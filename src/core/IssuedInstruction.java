// SHARED: one issue of an Instruction (a loop issues the same Instruction many times).
// The cycle fields are filled in while the instruction runs, so they are plain public fields.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.LinkedHashMap; // Map that keeps the order keys were added
import java.util.Map; // Map type

public class IssuedInstruction {
    public final int issueNo; // 1, 2, 3, ... counts every issue in the whole run; smaller = older
    public final Instruction instruction; // The parsed program line this issue comes from
    public final int iteration; // How many times this line has been issued so far (1 = first time), shown like Lecture 13
    public String tag; // Station/buffer it was issued to, e.g. "L1" (null until accepted)
    public int issueCycle; // Cycle it was issued
    public int execStart; // First cycle of execution (0 = not started yet; cycles start at 1)
    public int execEnd; // Last cycle of execution ("Execution Complete" in the lectures), 0 = not yet
    public int writeCycle; // Cycle it wrote its result (CDB, or memory for a store), 0 = not yet
    public boolean flushed; // True if removed after a wrong branch prediction

    public IssuedInstruction(int issueNo, Instruction instruction, int iteration, int issueCycle) {
        this.issueNo = issueNo; // Its place in program order
        this.instruction = instruction; // Which line it is
        this.iteration = iteration; // Which time this line is issued
        this.issueCycle = issueCycle; // When it was issued
    }

    public boolean isFinished() { // True once it has written its result
        return writeCycle > 0;
    }

    public boolean isOlderThan(IssuedInstruction other) { // Program order between two issues (used by CDB, clashes, flush)
        return issueNo < other.issueNo; // Issued earlier means older
    }

    public Map<String, Object> toMap() { // Plain copy for the snapshot (one row of the status table)
        Map<String, Object> row = new LinkedHashMap<>(); // Keeps the column order
        row.put("issueNo", issueNo); // Program order
        row.put("index", instruction.index()); // Program line (for highlighting in the code listing)
        row.put("instruction", instruction.toString()); // Text of the line
        row.put("iteration", iteration); // Iteration column
        row.put("tag", tag); // Station/buffer
        row.put("issue", issueCycle); // Issue column
        row.put("execStart", execStart); // Execute column, first cycle (0 = empty)
        row.put("execEnd", execEnd); // Execute column, last cycle (0 = empty)
        row.put("write", writeCycle); // Write result column (0 = empty)
        row.put("flushed", flushed); // Flushed rows are greyed out
        return row;
    }

    @Override
    public String toString() { // e.g. "#9 L.D F0, 0(R1) (iteration 2)"
        return "#" + issueNo + " " + instruction + " (iteration " + iteration + ")";
    }
}
