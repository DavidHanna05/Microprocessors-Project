// Tests for the shared code: Opcodes, Instruction, Config and Engine.

package core; // Same package as the code under test

import static testing.Assert.*; // assertEquals, assertThrows, ...

import java.util.ArrayList; // Growable list
import java.util.List; // List type
import java.util.Map; // Map type

public class SharedCodeTest {

    // Opcodes and Instruction

    public void testWrapInt() {
        assertEquals(-2147483648L, Opcodes.wrapInt(2147483648L, 32)); // 2^31 overflows a 32-bit register
        assertEquals(-1L, Opcodes.wrapInt(0xFFFFFFFFL, 32)); // All 32 bits set = -1
        assertEquals(5L, Opcodes.wrapInt(5L, 32)); // Small values stay the same
        assertEquals(Long.MIN_VALUE, Opcodes.wrapInt(Long.MAX_VALUE + 1, 64)); // 64 bits: Java wraps by itself
    }

    public void testNormalizeAndTags() {
        assertEquals("L.D", Opcodes.normalizeOpcode(" l.d ")); // Case and spaces ignored
        assertNull(Opcodes.normalizeOpcode("FOO")); // Unknown opcode
        assertEquals("A2", Opcodes.makeTag(StationKind.FP_ADD, 2));
        assertEquals('F', Opcodes.registerFileOf("f4"));
        assertEquals(24, Opcodes.LATENCY_OPCODES.size()); // Every opcode has a latency
        assertEquals("ADD.D", Opcodes.LATENCY_OPCODES.get(0)); // In the fixed order
    }

    public void testInstructionProperties() {
        Instruction load = new Instruction(2, "L.D", "F0", "R1", null, 0, null, null, "LOOP", "L.D F0, 0(R1)");
        assertEquals(OpType.LOAD, load.opType());
        assertEquals(StationKind.LOAD, load.stationKind());
        assertEquals(8, load.accessSize());
        assertEquals(List.of("R1"), load.sources()); // Only the base register is read
        assertEquals("L.D F0, 0(R1)", load.toString());
        Instruction div = new Instruction(0, "DIV.D", "F0", "F2", "F4", null, null, null, null, "");
        assertEquals(StationKind.FP_MUL, div.stationKind()); // Divide shares the M stations
        assertNull(div.accessSize());
        assertEquals("DIV.D", div.toString()); // No raw text: the opcode
        Instruction branch = new Instruction(7, "BNE", null, "R1", "R2", null, "LOOP", null, null, "BNE R1, R2, LOOP");
        assertEquals(2, branch.withTargetIndex(2).targetIndex()); // Copy with the target filled in
        assertNull(branch.targetIndex()); // The original does not change
    }

    // Config

    public void testDefaultConfigIsValid() {
        Config config = new Config();
        assertEquals(List.of(), config.validate());
        assertEquals(16, config.numCacheBlocks()); // 256 / 16
        assertEquals(10, config.latencyOf("MUL.D"));
        assertEquals(12, config.memoryCycles("L.D", false)); // 1 + 1 + 10
        assertEquals(2, config.memoryCycles("L.D", true)); // 1 + 1
        assertEquals(3, config.sizeOf(StationKind.LOAD));
    }

    public void testConfigErrors() {
        Config config = new Config();
        config.cacheSize = 100; // Not a multiple of 16
        config.latencies.put("ADD.D", 0); // Too small
        config.intRegisters.put("R0", 5L); // R0 is always 0
        config.memoryPreload.put(5000, 1); // Outside memory
        List<String> errors = config.validate();
        assertTrue(errors.contains("Cache size must be a whole number of blocks"));
        assertTrue(errors.contains("Latency of ADD.D must be at least 1"));
        assertTrue(errors.contains("R0 is always 0 and cannot be preloaded"));
        assertTrue(errors.contains("Preload address 5000 is outside memory"));
        assertEquals(2, new Config().latencyOf("ADD.D")); // Each Config has its own copy of the defaults
    }

    // Engine

    private static class Recorder extends Component { // Fake component: logs every call and stays busy for `cycles` cycles
        final String name; // Used in the log
        final List<String> log; // Shared log of every call, in order
        final int cycles; // How many cycles until idle
        Recorder(Engine engine, String name, List<String> log, int cycles) {
            super(engine);
            this.name = name;
            this.log = log;
            this.cycles = cycles;
        }
        @Override public void writeResult(int cycle) { log.add(cycle + " write " + name); }
        @Override public void execute(int cycle) { log.add(cycle + " execute " + name); }
        @Override public void issue(int cycle) { log.add(cycle + " issue " + name); }
        @Override public void onCdb(String tag, Number value) { log.add("cdb " + name + " " + tag + "=" + value); }
        @Override public void flush(int afterIssueNo) { log.add("flush " + name + " " + afterIssueNo); }
        @Override public boolean isIdle() { return engine.getCycle() >= cycles; }
        @Override public Map<String, Object> snapshot() { return Map.of("cycle", engine.getCycle()); }
    }

    public void testPhaseOrderAndRun() {
        List<String> log = new ArrayList<>();
        Engine engine = new Engine(new Config(), List.of(), e -> {
            e.addComponent("a", new Recorder(e, "a", log, 2)); // Registered first: runs first in each phase
            e.addComponent("b", new Recorder(e, "b", log, 2));
        });
        assertTrue(engine.step()); // Cycle 1
        assertEquals(List.of("1 write a", "1 write b", "1 execute a", "1 execute b", "1 issue a", "1 issue b"), log);
        engine.run(); // Cycle 2, then both are idle
        assertEquals(2, engine.getCycle());
        assertFalse(engine.step()); // Already finished
        assertEquals(true, engine.current().get("finished"));
        assertEquals(3, engine.getHistory().size()); // Cycles 0, 1, 2
    }

    public void testHistoryNavigation() {
        List<String> log = new ArrayList<>();
        Engine engine = new Engine(new Config(), List.of(), e -> e.addComponent("a", new Recorder(e, "a", log, 5)));
        engine.next(); // Simulates cycle 1
        engine.next(); // Simulates cycle 2
        assertEquals(1, engine.previous().get("cycle")); // Back to the saved cycle 1
        Map<?, ?> parts = (Map<?, ?>) engine.current().get("components");
        assertEquals(Map.of("cycle", 1), parts.get("a")); // Component snapshot from cycle 1
        int logSize = log.size();
        assertEquals(2, engine.next().get("cycle")); // Saved cycle 2: nothing recomputed
        assertEquals(logSize, log.size()); // No component was called
        assertEquals(3, engine.next().get("cycle")); // Newest cycle: simulates cycle 3
        engine.reset();
        assertEquals(0, engine.getCycle());
        assertEquals(1, engine.getHistory().size());
    }

    public void testNewIssueBroadcastAndFlush() {
        List<String> log = new ArrayList<>();
        Instruction add = new Instruction(0, "ADD.D", "F0", "F2", "F4", null, null, null, null, "ADD.D F0, F2, F4");
        Engine engine = new Engine(new Config(), List.of(add), e -> e.addComponent("a", new Recorder(e, "a", log, 9)));
        engine.step(); // Cycle 1
        IssuedInstruction first = engine.newIssue(add);
        IssuedInstruction second = engine.newIssue(add);
        assertEquals(1, first.issueNo);
        assertEquals(2, second.iteration); // Same line issued twice
        assertEquals(1, second.issueCycle); // Issued in the current cycle
        assertTrue(first.isOlderThan(second));
        engine.broadcast("A1", 2.5);
        assertTrue(log.contains("cdb a A1=2.5")); // Every component hears the broadcast
        assertEquals(List.of(Map.of("tag", "A1", "value", 2.5)), engine.getCdbLog());
        first.writeCycle = 1; // First one finished: never flushed
        engine.flush(0);
        assertFalse(first.flushed);
        assertTrue(second.flushed);
        assertTrue(log.contains("flush a 0"));
        assertThrows(IllegalArgumentException.class, () -> engine.get("nobody")); // Clear error for a wrong name
        Recorder a = engine.get("a"); // get() returns the type we ask for
        assertEquals("a", a.name);
    }
}
