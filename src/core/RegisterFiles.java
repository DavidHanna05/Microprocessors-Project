// Register files R0-R31 and F0-F31: value and Qi of every register, checkpoints for branches.
// Owner: Member 4

package core; // All simulator logic lives in the package "core"

public class RegisterFiles extends Component { // TODO (Member 4): see CLAUDE.md for the methods to implement
    public RegisterFiles(Engine engine) {
        super(engine); // Component stores this.engine for us
    }
}
