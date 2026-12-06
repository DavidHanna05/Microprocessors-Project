// SHARED: one finished result waiting for the CDB (what readyResults(cycle) returns).
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

public record ReadyResult( // record: constructor and getters record(), tag(), value() are written by Java
        IssuedInstruction record, // Which issue produced it (the CDB picks the smallest issueNo)
        String tag, // Station/buffer holding it, e.g. "M1"
        Number value) { // The result: Long for integer results, Double for FP results
}
