// SHARED: base class of every part of the simulator (stations, buffers, cache, ...).
// Override only the methods you need; the others do nothing.
// Owner: Member 3 (Phase 0)

package core; // All simulator logic lives in the package "core"

import java.util.Map; // Map type for snapshots

public abstract class Component { // abstract: you never create a plain Component, only subclasses
    protected final Engine engine; // Lets a component reach the config, other components, broadcast() and newIssue()

    protected Component(Engine engine) { // Every subclass calls super(engine) first
        this.engine = engine;
    }

    // The three phases of one cycle, called in this order (Lectures 11-13: write result, execute, issue)
    public void writeResult(int cycle) { // Phase 1: put a finished result on the CDB / write a store to memory
    }

    public void execute(int cycle) { // Phase 2: start or continue execution, count down remaining cycles
    }

    public void issue(int cycle) { // Phase 3: accept the next instruction from the queue (only the issue unit uses this)
    }

    public void onCdb(String tag, Number value) { // Called for every CDB broadcast; take the value if waiting for this tag
    }

    public void flush(int afterIssueNo) { // Drop everything issued after a mispredicted branch (issueNo > afterIssueNo)
    }

    // Returns this component's state for the front end. Rules: build NEW maps/lists every time (the engine keeps
    // every cycle's snapshot, so they must never change later) and put only String, Number, Boolean, null,
    // List and Map inside, so the snapshot can be sent to the front end as JSON.
    public Map<String, Object> snapshot() {
        return Map.of(); // Empty by default
    }

    public boolean isIdle() { // True when it holds no unfinished work; the run ends when every component is idle
        return true;
    }
}
