// Common data bus: picks one result per cycle and broadcasts it to stations, buffers and registers.
// Owner: Member 2

package core; // All simulator logic lives in the package "core"

public class CDB extends Component { // TODO (Member 2): see CLAUDE.md for the methods to implement
    public CDB(Engine engine) {
        super(engine); // Component stores this.engine for us
    }
}
