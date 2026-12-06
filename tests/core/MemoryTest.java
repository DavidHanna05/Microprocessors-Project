// Tests for Memory (Member 3, steps 1-2). Run: see "Run the tests" in CLAUDE.md.

package core; // Same package as Memory, so tests can use package-private parts too

import static testing.Assert.*; // assertEquals, assertThrows, bytes(...), ...

import java.util.List; // List type
import java.util.Map; // Map type

public class MemoryTest {
    private Memory memory = makeMemory(new Config()); // Fresh memory with default settings for every test

    private static Memory makeMemory(Config config) { // Memory only needs engine.getConfig(), so an engine with no components is enough
        Engine engine = new Engine(config, List.of(), e -> { }); // Empty program, registers nothing
        return new Memory(engine);
    }

    private static Config configWithSize(int memorySize) { // Default config with another memory size
        Config config = new Config();
        config.memorySize = memorySize;
        return config;
    }

    // Step 1: storing and reading raw bytes

    public void testStartsEmptyWithConfiguredSize() {
        Memory small = makeMemory(configWithSize(64)); // A small 64-byte memory
        assertEquals(64, small.size()); // 64 boxes
        assertArrayEquals(new byte[64], small.readBytes(0, 64)); // All of them 0
    }

    public void testWriteThenRead4Bytes() {
        memory.writeBytes(8, bytes(0x00, 0x00, 0x27, 0x10)); // 4 bytes at addresses 8..11
        assertArrayEquals(bytes(0x00, 0x00, 0x27, 0x10), memory.readBytes(8, 4)); // Same bytes come back
        assertArrayEquals(bytes(0), memory.readBytes(7, 1)); // The box before is untouched
        assertArrayEquals(bytes(0), memory.readBytes(12, 1)); // The box after is untouched
    }

    public void testPreloadFromConfig() {
        Config config = new Config();
        config.memoryPreload.put(3, 7); // Address 3 holds 7
        config.memoryPreload.put(5, 200); // 200 does not fit a signed Java byte, but must come back as 200
        Memory preloaded = makeMemory(config);
        assertArrayEquals(bytes(7), preloaded.readBytes(3, 1)); // Preloaded byte is there
        assertArrayEquals(bytes(200), preloaded.readBytes(5, 1));
    }

    public void testLastBytesAreReachable() {
        Memory m = makeMemory(configWithSize(1024));
        m.writeBytes(1020, bytes(1, 2, 3, 4)); // Exactly the last 4 boxes (1020..1023)
        assertArrayEquals(bytes(1, 2, 3, 4), m.readBytes(1020, 4));
    }

    public void testOutOfRangeThrows() {
        Memory m = makeMemory(configWithSize(1024));
        IllegalArgumentException e = assertThrows(IllegalArgumentException.class, () -> m.readBytes(1022, 4)); // Would need boxes 1022..1025
        assertEquals("Address 1022..1025 is outside memory (0..1023)", e.getMessage()); // Clear message
        assertThrows(IllegalArgumentException.class, () -> m.writeBytes(-1, bytes(1))); // Negative address
        assertThrows(IllegalArgumentException.class, () -> m.readBytes(1024, 1)); // One past the end
    }

    public void testSnapshotListsEveryByte() {
        Config config = configWithSize(16);
        config.memoryPreload.put(0, 9); // One preloaded byte
        config.memoryPreload.put(1, 255); // Shown as 255, not -1
        Map<String, Object> snap = makeMemory(config).snapshot();
        assertEquals(16, snap.get("size"));
        List<?> all = (List<?>) snap.get("bytes"); // Every byte as a number 0..255
        assertEquals(16, all.size());
        assertEquals(9, all.get(0)); // Preloaded byte shows in the snapshot
        assertEquals(255, all.get(1));
    }

    // Step 2: numbers <-> bytes (big-endian)

    public void testLw10000() {
        assertArrayEquals(bytes(0x00, 0x00, 0x27, 0x10), memory.valueToBytes(10000L, "SW")); // 10000 = 0x2710, big end first
    }

    public void testLwMinusOneRoundTrip() {
        byte[] data = memory.valueToBytes(-1L, "SW");
        assertArrayEquals(bytes(0xFF, 0xFF, 0xFF, 0xFF), data); // Two's complement
        assertEquals(-1L, memory.bytesToValue(data, "LW")); // Read back signed (sign-extended to 64 bits): stays -1
    }

    public void testLd64Bit() {
        long big = (1L << 40) + 5; // Needs more than 32 bits
        byte[] data = memory.valueToBytes(big, "SD");
        assertEquals(8, data.length); // LD/SD use 8 bytes
        assertEquals(big, memory.bytesToValue(data, "LD"));
    }

    public void testSwKeepsLow32Bits() {
        byte[] data = memory.valueToBytes((1L << 32) + 7, "SW"); // Too big for a word
        assertArrayEquals(bytes(0, 0, 0, 7), data); // Only the low 32 bits are stored
    }

    public void testDouble2Point5() {
        byte[] data = memory.valueToBytes(2.5, "S.D");
        assertArrayEquals(bytes(0x40, 0x04, 0, 0, 0, 0, 0, 0), data); // IEEE 754 double
        assertEquals(2.5, memory.bytesToValue(data, "L.D")); // Round trip
    }

    public void testSingle2Point5AndRounding() {
        assertArrayEquals(bytes(0x40, 0x20, 0, 0), memory.valueToBytes(2.5, "S.S")); // IEEE 754 single
        double back = memory.bytesToValue(memory.valueToBytes(0.1, "S.S"), "L.S").doubleValue();
        assertNotEquals(0.1, back); // 0.1 cannot be stored exactly in 4 bytes...
        assertClose(0.1, back, 1e-6); // ...but it is very close
    }

    public void testSingleOverflowBecomesInfinity() {
        Number back = memory.bytesToValue(memory.valueToBytes(-1e300, "S.S"), "L.S");
        assertEquals(Double.NEGATIVE_INFINITY, back); // Too big for a float: -Infinity, no crash
    }

    public void testIntegerTypedIntoFloatStore() {
        assertEquals(3.0, memory.bytesToValue(memory.valueToBytes(3L, "S.D"), "L.D")); // 3 is stored as 3.0
    }

    public void testStoreValueAndReadValue() {
        memory.storeValue(16, 2.5, "S.D"); // What the memory window does
        assertArrayEquals(bytes(0x40, 0x04, 0, 0, 0, 0, 0, 0), memory.readBytes(16, 8)); // Bytes at 16..23
        assertEquals(2.5, memory.readValue(16, "L.D"));
    }

    public void testBadOpcodeAndBadLength() {
        assertThrows(IllegalArgumentException.class, () -> memory.valueToBytes(1L, "ADD.D")); // Not a load/store
        assertThrows(IllegalArgumentException.class, () -> memory.bytesToValue(new byte[3], "LW")); // LW needs 4 bytes
    }
}
