// SHARED: one finished result waiting for the CDB (what readyResults(cycle) returns a list of).
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

public class ReadyResult {
    private final IssuedInstruction record; // Which issue produced it (the CDB picks the smallest issueNo)
    private final String tag; // Station/buffer holding it, e.g. "M1"
    private final Number value; // The result: Long for integer results, Double for FP results

    public ReadyResult(IssuedInstruction record, String tag, Number value) {
        this.record = record;
        this.tag = tag;
        this.value = value;
    }

    public IssuedInstruction getRecord() { return record; } // The issue it belongs to
    public String getTag() { return tag; } // Who holds it
    public Number getValue() { return value; } // The value to broadcast
}
