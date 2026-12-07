// Tests for the shared code: Opcodes, Instruction, Config and Engine.

package core; // Same package as the code under test

import java.util.ArrayList; // Growable list
import java.util.HashMap; // key -> value table

import testing.TestCase; // Gives us assertEquals, assertTrue, ...

public class SharedCodeTest extends TestCase {

    public static void runAll() { // Runs every test below; a fresh SharedCodeTest for each one
        new SharedCodeTest().testWrapInt();
        new SharedCodeTest().testOpcodeHelpers();
        new SharedCodeTest().testInstructionGetters();
        new SharedCodeTest().testDefaultConfigIsValid();
        new SharedCodeTest().testConfigErrors();
        new SharedCodeTest().testPhaseOrderAndRun();
        new SharedCodeTest().testHistoryNavigation();
        new SharedCodeTest().testNewIssueBroadcastAndFlush();
    }

    // Opcodes and Instruction

    void testWrapInt() {
        assertEquals(-2147483648L, Opcodes.wrapInt(2147483648L, 32)); // 2^31 overflows a 32-bit register
        assertEquals(-1L, Opcodes.wrapInt(0xFFFFFFFFL, 32)); // All 32 bits set = -1
        assertEquals(5L, Opcodes.wrapInt(5L, 32)); // Small values stay the same
        assertEquals(Long.MIN_VALUE, Opcodes.wrapInt(Long.MAX_VALUE + 1, 64)); // 64 bits: Java wraps by itself
    }

    void testOpcodeHelpers() {
        assertEquals("L.D", Opcodes.normalizeOpcode(" l.d ")); // Case and spaces ignored
        assertNull(Opcodes.normalizeOpcode("FOO")); // Unknown opcode
        assertEquals("A2", Opcodes.makeTag(StationKind.FP_ADD, 2));
        assertEquals('F', Opcodes.registerFileOf("f4"));
        assertEquals(24, Opcodes.ALL_OPCODES.length); // Every opcode is listed
        assertEquals(OpType.FP_DIV, Opcodes.opTypeOf("DIV.S"));
        assertEquals(StationKind.FP_MUL, Opcodes.stationFor(OpType.FP_DIV)); // Divide shares the M stations
        assertEquals(32, Opcodes.intResultBits("ADDI"));
        assertEquals(64, Opcodes.intResultBits("DADDI"));
        for (String op : Opcodes.ALL_OPCODES) { // Every listed opcode has a category
            assertTrue(Opcodes.opTypeOf(op) != null);
        }
    }

    void testInstructionGetters() {
        Instruction load = new Instruction(2, "L.D", "F0", "R1", null, 0, null, -1, "LOOP", "L.D F0, 0(R1)");
        assertEquals(OpType.LOAD, load.getOpType());
        assertEquals(StationKind.LOAD, load.getStationKind());
        assertEquals(8, load.getAccessSize());
        assertEquals(1, load.getSources().size()); // Only the base register is read
        assertEquals("R1", load.getSources().get(0));
        assertEquals("L.D F0, 0(R1)", load.toString());
        Instruction div = new Instruction(0, "DIV.D", "F0", "F2", "F4", 0, null, -1, null, "");
        assertEquals(StationKind.FP_MUL, div.getStationKind()); // Divide shares the M stations
        assertEquals(0, div.getAccessSize()); // Not a memory instruction
        assertEquals("DIV.D", div.toString()); // No raw text: the opcode
        Instruction branch = new Instruction(7, "BNE", null, "R1", "R2", 0, "LOOP", -1, null, "BNE R1, R2, LOOP");
        assertEquals(2, branch.withTargetIndex(2).getTargetIndex()); // Copy with the target filled in
        assertEquals(-1, branch.getTargetIndex()); // The original does not change
    }

    // Config

    void testDefaultConfigIsValid() {
        Config config = new Config();
        assertEquals(0, config.validate().size()); // No errors
        assertEquals(16, config.numCacheBlocks()); // 256 / 16
        assertEquals(10, config.latencyOf("MUL.D"));
        assertEquals(12, config.memoryCycles("L.D", false)); // 1 + 1 + 10
        assertEquals(2, config.memoryCycles("L.D", true)); // 1 + 1
        assertEquals(3, config.sizeOf(StationKind.LOAD));
    }

    void testConfigErrors() {
        Config config = new Config();
        config.cacheSize = 100; // Not a multiple of 16
        config.latencies.put("ADD.D", 0); // Too small
        config.intRegisters.put("R0", 5L); // R0 is always 0
        config.memoryPreload.put(5000, 1); // Outside memory
        ArrayList<String> errors = config.validate();
        assertTrue(errors.contains("Cache size must be a whole number of blocks"));
        assertTrue(errors.contains("Latency of ADD.D must be at least 1"));
        assertTrue(errors.contains("R0 is always 0 and cannot be preloaded"));
        assertTrue(errors.contains("Preload address 5000 is outside memory"));
        assertEquals(2, new Config().latencyOf("ADD.D")); // Another Config is not affected
    }

    // Engine

    private static class Recorder extends Component { // Fake component: logs every call and stays busy until cycle `busyUntil`
        String name; // Used in the log
        ArrayList<String> log; // Shared log of every call, in order
        int busyUntil; // Cycle after which it is idle

        Recorder(Engine engine, String name, ArrayList<String> log, int busyUntil) {
            super(engine);
            this.name = name;
            this.log = log;
            this.busyUntil = busyUntil;
        }

        @Override public void writeResult(int cycle) { log.add(cycle + " write " + name); }
        @Override public void execute(int cycle) { log.add(cycle + " execute " + name); }
        @Override public void issue(int cycle) { log.add(cycle + " issue " + name); }
        @Override public void onCdb(String tag, Number value) { log.add("cdb " + name + " " + tag + "=" + value); }
        @Override public void flush(int afterIssueNo) { log.add("flush " + name + " " + afterIssueNo); }
        @Override public boolean isIdle() { return engine.getCycle() >= busyUntil; }

        @Override
        public HashMap<String, Object> snapshot() {
            HashMap<String, Object> snap = new HashMap<>();
            snap.put("cycle", engine.getCycle()); // Lets the test see which cycle a snapshot came from
            return snap;
        }
    }

    void testPhaseOrderAndRun() {
        ArrayList<String> log = new ArrayList<>();
        Engine engine = new Engine(new Config(), new ArrayList<Instruction>());
        engine.addComponent("a", new Recorder(engine, "a", log, 2)); // Added first: runs first in each phase
        engine.addComponent("b", new Recorder(engine, "b", log, 2));
        assertTrue(engine.step()); // Cycle 1
        assertEquals("[1 write a, 1 write b, 1 execute a, 1 execute b, 1 issue a, 1 issue b]", log.toString());
        engine.run(); // Cycle 2, then both are idle
        assertEquals(2, engine.getCycle());
        assertFalse(engine.step()); // Already finished
        assertEquals(true, engine.current().get("finished"));
        assertEquals(3, engine.getHistory().size()); // Cycles 0, 1, 2
    }

    void testHistoryNavigation() {
        ArrayList<String> log = new ArrayList<>();
        Engine engine = new Engine(new Config(), new ArrayList<Instruction>());
        engine.addComponent("a", new Recorder(engine, "a", log, 5));
        assertEquals(0, engine.current().get("cycle")); // Start state is cycle 0
        engine.next(); // Simulates cycle 1
        engine.next(); // Simulates cycle 2
        assertEquals(1, engine.previous().get("cycle")); // Back to the saved cycle 1
        HashMap parts = (HashMap) engine.current().get("components"); // Plain HashMap: we only read from it
        HashMap a = (HashMap) parts.get("a");
        assertEquals(1, a.get("cycle")); // Component snapshot from cycle 1
        int logSize = log.size();
        assertEquals(2, engine.next().get("cycle")); // Saved cycle 2: nothing recomputed
        assertEquals(logSize, log.size()); // No component was called
        assertEquals(3, engine.next().get("cycle")); // Newest cycle: simulates cycle 3
    }

    void testNewIssueBroadcastAndFlush() {
        ArrayList<String> log = new ArrayList<>();
        Instruction add = new Instruction(0, "ADD.D", "F0", "F2", "F4", 0, null, -1, null, "ADD.D F0, F2, F4");
        ArrayList<Instruction> program = new ArrayList<>();
        program.add(add);
        Engine engine = new Engine(new Config(), program);
        engine.addComponent("a", new Recorder(engine, "a", log, 9));
        engine.step(); // Cycle 1
        IssuedInstruction first = engine.newIssue(add);
        IssuedInstruction second = engine.newIssue(add);
        assertEquals(1, first.issueNo);
        assertEquals(2, second.iteration); // Same line issued twice
        assertEquals(1, second.issueCycle); // Issued in the current cycle
        assertTrue(first.isOlderThan(second));
        engine.broadcast("A1", 2.5);
        assertTrue(log.contains("cdb a A1=2.5")); // Every component hears the broadcast
        assertEquals("A1", engine.getCdbLog().get(0).get("tag"));
        first.writeCycle = 1; // First one finished: never flushed
        engine.flush(0);
        assertFalse(first.flushed);
        assertTrue(second.flushed);
        assertTrue(log.contains("flush a 0"));
        try {
            engine.get("nobody"); // Wrong name
            fail("get(\"nobody\") should throw");
        } catch (IllegalArgumentException e) {
            assertEquals("No component named \"nobody\"", e.getMessage());
        }
        Recorder a = (Recorder) engine.get("a"); // Cast to the type we know it is
        assertEquals("a", a.name);
    }
}
