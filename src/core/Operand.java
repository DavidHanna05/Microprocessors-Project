// SHARED: what registers.read(reg) returns: either a ready value or the tag that will produce it.
// (Python returned the pair (value, qi); Java has no pairs, so this small record holds both.)
// Owner: Member 4 (Phase 0)

package core; // All simulator logic lives in the package "core"

public record Operand( // record: constructor and getters value(), tag() are written by Java
        Number value, // The value if ready (Long for R registers, Double for F registers), else null
        String tag) { // Qi: tag of the station that will write it (e.g. "M1"), or null if ready

    public boolean isReady() { // True when there is nothing to wait for
        return tag == null;
    }

    public static Operand ready(Number value) { // Operand.ready(5L): value is known now
        return new Operand(value, null);
    }

    public static Operand waitingFor(String tag) { // Operand.waitingFor("L1"): value comes later on the CDB
        return new Operand(null, tag);
    }
}
