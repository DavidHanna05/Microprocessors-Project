// SHARED: what registers.read(reg) returns: either a ready value or the tag that will produce it.
// Owner: Member 4 (Phase 0)

package core; // All simulator logic lives in the package "core"

public class Operand {
    private final Number value; // The value if ready (Long for R registers, Double for F registers), else null
    private final String tag; // Qi: tag of the station that will write it (e.g. "M1"), or null if ready

    public Operand(Number value, String tag) { // new Operand(5L, null) = ready; new Operand(null, "L1") = waiting
        this.value = value;
        this.tag = tag;
    }

    public Number getValue() { return value; } // The value (null while waiting)
    public String getTag() { return tag; } // The tag it waits for (null if ready)

    public boolean isReady() { // True when there is nothing to wait for
        return tag == null;
    }
}
