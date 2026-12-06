// SHARED: the kind of reservation station or buffer an instruction waits in.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

public enum StationKind { // One constant per kind of station/buffer
    FP_ADD("A"), // Tags A1, A2, ... (FP add/sub stations)
    FP_MUL("M"), // Tags M1, M2, ... (FP multiply/divide stations)
    INT("I"), // Tags I1, I2, ... (integer stations)
    LOAD("L"), // Tags L1, L2, ... (load buffers)
    STORE("S"), // Tags S1, S2, ... (store buffers)
    BRANCH("B"); // Tags B1, B2, ... (branch stations)

    public final String letter; // First letter of every tag of this kind, also the key in Config.stationSizes

    StationKind(String letter) { // Runs once for each constant above
        this.letter = letter; // Remember its tag letter
    }
}
