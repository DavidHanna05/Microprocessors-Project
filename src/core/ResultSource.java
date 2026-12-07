// SHARED: a component whose results go on the CDB ("stations" and "load_store").
// The CDB only talks to this interface, so it treats both the same way.
// Owner: Member 2 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // List type

public interface ResultSource {
    ArrayList<ReadyResult> readyResults(int cycle); // Results with execEnd < cycle that have not been written yet

    void release(String tag, int cycle); // Frees the entry after its result was broadcast (free again from cycle + 1)
}
