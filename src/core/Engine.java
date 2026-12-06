// SHARED: cycle loop. Runs every component once per cycle in the agreed order and keeps a snapshot of every cycle.
// Owner: Member 3 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable lists
import java.util.Collections; // unmodifiable views, so callers cannot change our lists
import java.util.HashMap; // Plain map
import java.util.LinkedHashMap; // Map that keeps insertion order (= run order of the components)
import java.util.List; // List type
import java.util.Map; // Map type
import java.util.function.Consumer; // A function that takes the engine and returns nothing (the build function)

public class Engine {
    public static final int MAX_CYCLES = 10_000; // Safety stop in case a bug makes the program never finish

    private final Config config; // The Config the user entered
    private final List<Instruction> program; // Instructions from the parser
    private final Consumer<Engine> buildComponents; // Creates and registers all components (used again by reset)

    private int cycle; // Current clock cycle
    private Map<String, Component> components; // name -> Component, in the order they run inside each phase
    private List<IssuedInstruction> issued; // Every IssuedInstruction so far, in issue order (the status table rows)
    private int nextIssueNo; // issueNo given to the next issued instruction
    private Map<Integer, Integer> iterations; // instruction index -> times issued so far
    private List<Map<String, Object>> cdbLog; // {tag, value} broadcasts during the current cycle
    private List<Map<String, Object>> history; // history.get(n) = state at the end of cycle n (index 0 = start)
    private int view; // Index of the snapshot the front end is showing (differs from cycle after Previous)

    public Engine(Config config, List<Instruction> program, Consumer<Engine> buildComponents) {
        this.config = config; // Remember the settings
        this.program = List.copyOf(program); // Our own unchangeable copy of the program
        this.buildComponents = buildComponents; // Remember how to build the components
        reset(); // Start at cycle 0
    }

    public void reset() { // Back to the state before cycle 1
        cycle = 0; // Clock starts at 0
        components = new LinkedHashMap<>(); // No components yet
        issued = new ArrayList<>(); // Nothing issued yet
        nextIssueNo = 1; // First issue gets number 1
        iterations = new HashMap<>(); // No line issued yet
        cdbLog = new ArrayList<>(); // Nothing on the bus
        buildComponents.accept(this); // Each member's component registers itself with addComponent
        history = new ArrayList<>(); // Forget old snapshots
        history.add(takeSnapshot()); // history.get(0) = start state
        view = 0; // Show the start state
    }

    public void addComponent(String name, Component component) { // Registration order = run order in each phase
        components.put(name, component);
    }

    @SuppressWarnings("unchecked") // The cast below is checked by the caller's variable type
    public <T extends Component> T get(String name) { // e.g. RegisterFiles regs = engine.get("registers");
        Component component = components.get(name); // null if nobody registered that name
        if (component == null) { // Clear error instead of a NullPointerException later
            throw new IllegalArgumentException("No component named \"" + name + "\"");
        }
        return (T) component; // Give it back as the type the caller asked for
    }

    public IssuedInstruction newIssue(Instruction instruction) { // Called by the issue stage: makes the record for one issue
        int n = iterations.getOrDefault(instruction.index(), 0) + 1; // This line's iteration number
        iterations.put(instruction.index(), n); // Remember it for the next time the line is issued
        IssuedInstruction record = new IssuedInstruction(nextIssueNo, instruction, n, cycle); // Issued in the current cycle
        nextIssueNo++; // Next issue gets the next number
        issued.add(record); // Add a row to the status table
        return record; // The issue stage stores this in the station it issues to
    }

    public void broadcast(String tag, Number value) { // Puts one result on the CDB: every component gets it
        Map<String, Object> event = new LinkedHashMap<>(); // One bus event
        event.put("tag", tag); // Who produced it
        event.put("value", value); // The value
        cdbLog.add(event); // Recorded so the front end can show what was on the bus this cycle
        for (Component component : components.values()) {
            component.onCdb(tag, value); // Only components waiting for this tag will keep the value
        }
    }

    public void flush(int afterIssueNo) { // Removes everything issued after a mispredicted branch
        for (IssuedInstruction record : issued) {
            if (record.issueNo > afterIssueNo && !record.isFinished()) {
                record.flushed = true; // Kept in the status table but marked as flushed
            }
        }
        for (Component component : components.values()) {
            component.flush(afterIssueNo); // Each component clears its own entries
        }
    }

    public boolean isFinished() { // The run is over when every component has no work left
        for (Component component : components.values()) {
            if (!component.isIdle()) return false; // Someone still has work
        }
        return true;
    }

    public boolean step() { // Runs exactly one cycle; returns false if the program had already finished
        if (isFinished()) {
            return false;
        }
        if (cycle >= MAX_CYCLES) { // Protects the front end from an endless loop caused by a bug
            throw new IllegalStateException("Stopped after " + MAX_CYCLES + " cycles: the program never finished");
        }
        cycle++; // Move the clock forward
        cdbLog = new ArrayList<>(); // Nothing on the bus yet this cycle
        for (Component c : components.values()) c.writeResult(cycle); // Phase 1 for everyone, in run order
        for (Component c : components.values()) c.execute(cycle); // Phase 2
        for (Component c : components.values()) c.issue(cycle); // Phase 3
        history.add(takeSnapshot()); // Save the end-of-cycle state
        view = cycle; // The front end now shows the newest cycle
        return true;
    }

    public void run() { // Runs until the program finishes (the "Run to end" button)
        while (step()) { // step() returns false once finished
        }
        view = cycle; // Show the final cycle
    }

    // Front end navigation: Previous/Next only move through saved snapshots, nothing is recomputed
    public Map<String, Object> next() { // "Next cycle" button
        if (view < cycle) { // We went back with Previous: just show the next saved snapshot
            view++;
        } else {
            step(); // Already at the newest cycle: simulate a new one
        }
        return current();
    }

    public Map<String, Object> previous() { // "Previous cycle" button
        if (view > 0) {
            view--;
        }
        return current();
    }

    public Map<String, Object> current() { // Snapshot the front end should draw now
        return history.get(view);
    }

    // Getters: read-only access for components, tests and the front end
    public Config getConfig() { return config; } // The settings
    public List<Instruction> getProgram() { return program; } // The parsed program
    public int getCycle() { return cycle; } // Current clock cycle
    public int getView() { return view; } // Cycle being shown
    public List<IssuedInstruction> getIssued() { return Collections.unmodifiableList(issued); } // Status table rows (live objects)
    public List<Map<String, Object>> getCdbLog() { return Collections.unmodifiableList(cdbLog); } // This cycle's broadcasts
    public List<Map<String, Object>> getHistory() { return Collections.unmodifiableList(history); } // Every saved snapshot

    private Map<String, Object> takeSnapshot() { // Copies the whole state at this moment
        List<Map<String, Object>> rows = new ArrayList<>(); // Status table rows
        for (IssuedInstruction record : issued) {
            rows.add(record.toMap()); // A copy, so later cycles cannot change it
        }
        Map<String, Object> parts = new LinkedHashMap<>(); // name -> that component's snapshot
        for (Map.Entry<String, Component> entry : components.entrySet()) {
            parts.put(entry.getKey(), entry.getValue().snapshot()); // Each panel reads its own entry
        }
        Map<String, Object> snap = new LinkedHashMap<>(); // The whole snapshot
        snap.put("cycle", cycle); // Clock cycle of this snapshot
        snap.put("issued", rows); // Status table rows
        snap.put("cdb", new ArrayList<>(cdbLog)); // What was broadcast this cycle (copied)
        snap.put("finished", isFinished()); // Lets the front end disable Next/Run at the end
        snap.put("components", parts); // One entry per component
        return Collections.unmodifiableMap(snap); // Nobody can change a saved snapshot
    }
}
