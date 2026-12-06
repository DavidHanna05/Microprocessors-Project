// Byte-addressable main memory (one byte per address).
// Owner: Member 3

package core; // All simulator logic lives in the package "core"

import java.nio.ByteBuffer; // Turns numbers into bytes and back (IEEE 754 floats, two's complement ints); big-endian by default
import java.util.ArrayList; // Growable list for the snapshot
import java.util.Arrays; // copyOfRange: copy part of an array
import java.util.LinkedHashMap; // Map that keeps insertion order
import java.util.List; // List type
import java.util.Map; // Map type

public class Memory extends Component { // Main memory: a row of boxes, one byte per address

    private record Format(int size, boolean isFloat) { // How one memory opcode is stored: 4 or 8 bytes, float or integer
    }

    private static final Map<String, Format> VALUE_FORMAT = Map.of(
            "LW", new Format(4, false), "SW", new Format(4, false), // Word: 4-byte signed integer
            "LD", new Format(8, false), "SD", new Format(8, false), // Double word: 8-byte signed integer
            "L.S", new Format(4, true), "S.S", new Format(4, true), // Single: 4-byte IEEE 754 float
            "L.D", new Format(8, true), "S.D", new Format(8, true)); // Double: 8-byte IEEE 754 float

    private static Format formatOf(String opcode) { // Looks up the format of an opcode, with a clear error for non-memory opcodes
        Format format = VALUE_FORMAT.get(opcode); // null if not a load/store
        if (format == null) {
            throw new IllegalArgumentException(opcode + " is not a load or store");
        }
        return format;
    }

    private final byte[] data; // The boxes. Java bytes are signed (-128..127); we show them as 0..255 with & 0xFF

    public Memory(Engine engine) {
        super(engine); // Component stores this.engine for us
        Config config = engine.getConfig(); // The user's settings
        data = new byte[config.memorySize]; // How many bytes the user asked for (default 1024), all starting at 0
        for (Map.Entry<Integer, Integer> entry : config.memoryPreload.entrySet()) { // Bytes the user preloaded, address -> byte
            checkRange(entry.getKey(), 1); // Clear error if the address does not exist
            data[entry.getKey()] = (byte) (int) entry.getValue(); // (byte) keeps the low 8 bits: 200 is stored as -56, read back as 200
        }
    }

    public int size() { // Number of addresses (0 .. size-1)
        return data.length;
    }

    private void checkRange(int addr, int n) { // Stops with a clear error if bytes addr .. addr+n-1 do not all exist
        if (addr < 0 || n < 0 || (long) addr + n > size()) { // Below 0, or the last byte is past the end (long: no overflow)
            throw new IllegalArgumentException(
                    "Address " + addr + ".." + (addr + n - 1) + " is outside memory (0.." + (size() - 1) + ")");
        }
    }

    public byte[] readBytes(int addr, int n) { // Returns the n bytes starting at addr, e.g. readBytes(4, 4) -> boxes 4,5,6,7
        checkRange(addr, n); // Refuse addresses that do not exist
        return Arrays.copyOfRange(data, addr, addr + n); // A copy, so the caller cannot change memory by accident
    }

    public void writeBytes(int addr, byte[] bytes) { // Puts the given bytes into the boxes starting at addr (storeValue takes a number instead)
        checkRange(addr, bytes.length); // Every box written must exist
        System.arraycopy(bytes, 0, data, addr, bytes.length); // Copy them into memory
    }

    public byte[] valueToBytes(Number value, String opcode) { // Number -> bytes, e.g. (10000, "SW") -> 00 00 27 10
        Format format = formatOf(opcode); // 4 or 8 bytes, float or integer
        ByteBuffer buffer = ByteBuffer.allocate(format.size()); // Empty buffer of the right size; big-endian by default
        if (format.isFloat() && format.size() == 4) {
            buffer.putFloat(value.floatValue()); // IEEE 754 single; a value too big for a float becomes +/-Infinity (no crash)
        } else if (format.isFloat()) {
            buffer.putDouble(value.doubleValue()); // IEEE 754 double; an integer typed by the user (e.g. 3) is stored as 3.0
        } else if (format.size() == 4) {
            buffer.putInt(value.intValue()); // intValue() keeps only the low 32 bits, like real MIPS (SW stores the low word)
        } else {
            buffer.putLong(value.longValue()); // 64-bit two's complement
        }
        return buffer.array(); // The bytes, most significant first
    }

    public Number bytesToValue(byte[] bytes, String opcode) { // Bytes -> number, e.g. (FF FF FF FF, "LW") -> -1
        Format format = formatOf(opcode); // 4 or 8 bytes, float or integer
        if (bytes.length != format.size()) { // The caller must give exactly 4 or 8 bytes
            throw new IllegalArgumentException(opcode + " needs " + format.size() + " bytes, got " + bytes.length);
        }
        ByteBuffer buffer = ByteBuffer.wrap(bytes); // Read the bytes big-endian
        if (format.isFloat() && format.size() == 4) {
            return (double) buffer.getFloat(); // Single -> Double, because FP registers hold Doubles
        } else if (format.isFloat()) {
            return buffer.getDouble(); // Double
        } else if (format.size() == 4) {
            return (long) buffer.getInt(); // getInt is signed, and int -> long copies the sign: LW is sign-extended to 64 bits
        } else {
            return buffer.getLong(); // 64-bit signed
        }
    }

    public void storeValue(int addr, Number value, String opcode) { // Used by the memory window: put a typed number at addr
        writeBytes(addr, valueToBytes(value, opcode)); // Translate to bytes, then write them
    }

    public Number readValue(int addr, String opcode) { // Used by the memory window: the number stored at addr
        int size = formatOf(opcode).size(); // 4 or 8 bytes
        return bytesToValue(readBytes(addr, size), opcode); // Read the bytes, then translate
    }

    @Override
    public Map<String, Object> snapshot() { // What the memory window draws: every byte as a number 0..255
        List<Integer> bytes = new ArrayList<>(data.length); // New list each time (snapshot rule)
        for (byte b : data) {
            bytes.add(b & 0xFF); // & 0xFF turns the signed byte -56 back into 200
        }
        Map<String, Object> snap = new LinkedHashMap<>(); // Keeps key order
        snap.put("size", size()); // Number of addresses
        snap.put("bytes", bytes); // Every byte
        return snap;
    }
}
