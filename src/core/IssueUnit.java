// Instruction queue and issue stage: sends the next instruction to a free station each cycle.
// Owner: Member 1

package core; // All simulator logic lives in the package "core"

public class IssueUnit extends Component { // TODO (Member 1): see CLAUDE.md for the methods to implement
    public IssueUnit(Engine engine) {
        super(engine); // Component stores this.engine for us
    }
}
