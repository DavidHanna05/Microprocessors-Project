// SHARED: cycle loop. Runs every component once per cycle in the agreed order and keeps a snapshot of every cycle.
// How to use it: Engine engine = new Engine(config, program); engine.addComponent("registers", new RegisterFiles(engine)); ...
// then engine.next() / engine.run(). To start over, make a new Engine (Simulator.createEngine does all of this).
// Owner: Member 3 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list
import java.util.HashMap; // key -> value table
import java.util.LinkedHashMap; // A HashMap that also remembers the order entries were added (= the run order)

public class Engine {
    public static final int MAX_CYCLES = 10000; // Safety stop in case a bug makes the program never finish

    private Config config; // The Config the user entered
    private ArrayList<Instruction> program; // Instructions from the parser
    private int cycle = 0; // Current clock cycle (0 = before the first cycle)
    private LinkedHashMap<String, Component> components = new LinkedHashMap<>(); // name -> Component, in run order
    private ArrayList<IssuedInstruction> issued = new ArrayList<>(); // Every issue so far, in order (the status table rows)
    private int nextIssueNo = 1; // issueNo given to the next issued instruction
    private HashMap<Integer, Integer> iterations = new HashMap<>(); // instruction index -> times issued so far
    private ArrayList<HashMap<String, Object>> cdbLog = new ArrayList<>(); // {tag, value} broadcasts during the current cycle
    private ArrayList<HashMap<String, Object>> history = new ArrayList<>(); // history.get(n) = state at the end of cycle n
    private int view = 0; // Index of the snapshot the front end is showing (differs from cycle after Previous)

    public Engine(Config config, ArrayList<Instruction> program) {
        this.config = config; // Remember the settings
        this.program = program; // Remember the program
    }

    public void addComponent(String name, Component component) { // Registration order = run order in each phase
        components.put(name, component);
    }

    public Component get(String name) { // Find another component; cast it: RegisterFiles regs = (RegisterFiles) engine.get("registers");
        if (!components.containsKey(name)) { // Clear error instead of a NullPointerException later
            throw new IllegalArgumentException("No component named \"" + name + "\"");
        }
        return components.get(name);
    }

    public IssuedInstruction newIssue(Instruction instruction) { // Called by the issue stage: makes the record for one issue
        int n = iterations.getOrDefault(instruction.getIndex(), 0) + 1; // This line's iteration number
        iterations.put(instruction.getIndex(), n); // Remember it for the next time the line is issued
        IssuedInstruction record = new IssuedInstruction(nextIssueNo, instruction, n, cycle); // Issued in the current cycle
        nextIssueNo++; // Next issue gets the next number
        issued.add(record); // Add a row to the status table
        return record; // The issue stage stores this in the station it issues to
    }

    public void broadcast(String tag, Number value) { // Puts one result on the CDB: every component gets it
        HashMap<String, Object> event = new HashMap<>(); // One bus event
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
            if (!component.isIdle()) {
                return false; // Someone still has work
            }
        }
        return true;
    }

    public boolean step() { // Runs exactly one cycle; returns false if the program had already finished
        saveStartIfNeeded(); // Make sure the cycle-0 picture exists
        if (isFinished()) {
            return false;
        }
        if (cycle >= MAX_CYCLES) { // Protects the front end from an endless loop caused by a bug
            throw new IllegalStateException("Stopped after " + MAX_CYCLES + " cycles: the program never finished");
        }
        cycle++; // Move the clock forward
        cdbLog = new ArrayList<>(); // Nothing on the bus yet this cycle
        for (Component c : components.values()) {
            c.writeResult(cycle); // Phase 1 for everyone, in run order
        }
        for (Component c : components.values()) {
            c.execute(cycle); // Phase 2
        }
        for (Component c : components.values()) {
            c.issue(cycle); // Phase 3
        }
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
    public HashMap<String, Object> next() { // "Next cycle" button
        if (view < cycle) { // We went back with Previous: just show the next saved snapshot
            view++;
        } else {
            step(); // Already at the newest cycle: simulate a new one
        }
        return current();
    }

    public HashMap<String, Object> previous() { // "Previous cycle" button
        if (view > 0) {
            view--;
        }
        return current();
    }

    public HashMap<String, Object> current() { // Snapshot the front end should draw now
        saveStartIfNeeded(); // Make sure the cycle-0 picture exists
        return history.get(view);
    }

    // Getters: read access for components, tests and the front end
    public Config getConfig() { return config; } // The settings
    public ArrayList<Instruction> getProgram() { return program; } // The parsed program
    public int getCycle() { return cycle; } // Current clock cycle
    public int getView() { return view; } // Cycle being shown
    public ArrayList<IssuedInstruction> getIssued() { return issued; } // Status table rows (the real objects)
    public ArrayList<HashMap<String, Object>> getCdbLog() { return cdbLog; } // This cycle's broadcasts

    public ArrayList<HashMap<String, Object>> getHistory() { // Every saved snapshot
        saveStartIfNeeded(); // Make sure the cycle-0 picture exists
        return history;
    }

    private void saveStartIfNeeded() { // The first time anyone needs the history, save the picture before cycle 1
        if (history.isEmpty()) { // Components are all added by now
            history.add(takeSnapshot()); // history.get(0) = start state
        }
    }

    private HashMap<String, Object> takeSnapshot() { // Copies the whole state at this moment
        ArrayList<HashMap<String, Object>> rows = new ArrayList<>(); // Status table rows
        for (IssuedInstruction record : issued) {
            rows.add(record.toMap()); // A copy, so later cycles cannot change it
        }
        HashMap<String, Object> parts = new HashMap<>(); // name -> that component's snapshot
        for (String name : components.keySet()) {
            parts.put(name, components.get(name).snapshot()); // Each panel reads its own entry
        }
        HashMap<String, Object> snap = new HashMap<>(); // The whole snapshot
        snap.put("cycle", cycle); // Clock cycle of this snapshot
        snap.put("issued", rows); // Status table rows
        snap.put("cdb", new ArrayList<>(cdbLog)); // What was broadcast this cycle (copied)
        snap.put("finished", isFinished()); // Lets the front end disable Next/Run at the end
        snap.put("components", parts); // One entry per component
        return snap;
    }
}
