// Byte-addressable main memory (one byte per address), big-endian.
// Owner: Member 3

package core; // All simulator logic lives in the package "core"

import java.util.ArrayList; // Growable list for the snapshot
import java.util.HashMap; // key -> value table for the snapshot

public class Memory extends Component { // Main memory: a row of boxes, one byte per address
    private byte[] data; // The boxes. Java bytes are signed (-128..127); we show them as 0..255 with & 0xFF

    public Memory(Engine engine) {
        super(engine); // Component stores this.engine for us
        Config config = engine.getConfig(); // The user's settings
        data = new byte[config.memorySize]; // How many bytes the user asked for (default 1024), all starting at 0
        for (int addr : config.memoryPreload.keySet()) { // Bytes the user preloaded, address -> byte
            checkRange(addr, 1); // Clear error if the address does not exist
            int value = config.memoryPreload.get(addr); // 0..255
            data[addr] = (byte) value; // (byte) keeps the low 8 bits: 200 is stored as -56, read back as 200
        }
    }

    public int size() { // Number of addresses (0 .. size-1)
        return data.length;
    }

    private void checkRange(int addr, int n) { // Stops with a clear error if bytes addr .. addr+n-1 do not all exist
        if (addr < 0 || n < 0 || addr + n > size()) { // Below 0, or the last byte is past the end
            throw new IllegalArgumentException(
                    "Address " + addr + ".." + (addr + n - 1) + " is outside memory (0.." + (size() - 1) + ")");
        }
    }

    public byte[] readBytes(int addr, int n) { // Returns the n bytes starting at addr, e.g. readBytes(4, 4) -> boxes 4,5,6,7
        checkRange(addr, n); // Refuse addresses that do not exist
        byte[] result = new byte[n]; // A copy, so the caller cannot change memory by accident
        for (int i = 0; i < n; i++) {
            result[i] = data[addr + i];
        }
        return result;
    }

    public void writeBytes(int addr, byte[] bytes) { // Puts the given bytes into the boxes starting at addr (storeValue takes a number instead)
        checkRange(addr, bytes.length); // Every box written must exist
        for (int i = 0; i < bytes.length; i++) {
            data[addr + i] = bytes[i];
        }
    }

    private static int sizeOf(String opcode) { // 4 or 8 bytes; clear error for an opcode that is not a load/store
        int size = Opcodes.accessSize(opcode); // 0 means not a load/store
        if (size == 0) {
            throw new IllegalArgumentException(opcode + " is not a load or store");
        }
        return size;
    }

    private static boolean isFloat(String opcode) { // L.S, S.S, L.D, S.D are the FP loads/stores: they have a dot
        return opcode.contains(".");
    }

    public byte[] valueToBytes(Number value, String opcode) { // Number -> bytes, e.g. (10000, "SW") -> 00 00 27 10
        int size = sizeOf(opcode); // 4 or 8 bytes
        long bits; // The number as raw bits, before we cut it into bytes
        if (isFloat(opcode) && size == 4) {
            bits = Float.floatToIntBits(value.floatValue()); // IEEE 754 single (32 bits); a value too big for a float becomes Infinity
        } else if (isFloat(opcode)) {
            bits = Double.doubleToLongBits(value.doubleValue()); // IEEE 754 double (64 bits); an integer like 3 becomes 3.0
        } else {
            bits = value.longValue(); // Integer in two's complement; SW keeps only the low 32 bits (the loop below takes 4 bytes)
        }
        byte[] result = new byte[size]; // The bytes we produce
        for (int i = size - 1; i >= 0; i--) { // Fill from the LAST byte backwards...
            result[i] = (byte) bits; // ...each time taking the lowest 8 bits...
            bits = bits >> 8; // ...then moving the next 8 bits down
        }
        return result; // result[0] holds the most significant byte (big-endian)
    }

    public Number bytesToValue(byte[] bytes, String opcode) { // Bytes -> number, e.g. (FF FF FF FF, "LW") -> -1
        int size = sizeOf(opcode); // 4 or 8 bytes
        if (bytes.length != size) { // The caller must give exactly 4 or 8 bytes
            throw new IllegalArgumentException(opcode + " needs " + size + " bytes, got " + bytes.length);
        }
        long bits = 0; // Glue the bytes back together, most significant first
        for (int i = 0; i < size; i++) {
            bits = (bits << 8) | (bytes[i] & 0xFF); // Make room for 8 bits, put the next byte (as 0..255) at the bottom
        }
        if (isFloat(opcode) && size == 4) {
            return (double) Float.intBitsToFloat((int) bits); // Single -> Double, because FP registers hold Doubles
        } else if (isFloat(opcode)) {
            return Double.longBitsToDouble(bits); // Double
        } else if (size == 4) {
            return (long) (int) bits; // (int) reads the 32 bits as signed, (long) keeps the sign: LW is sign-extended
        } else {
            return bits; // 64-bit signed
        }
    }

    public void storeValue(int addr, Number value, String opcode) { // Used by the memory window: put a typed number at addr
        writeBytes(addr, valueToBytes(value, opcode)); // Translate to bytes, then write them
    }

    public Number readValue(int addr, String opcode) { // Used by the memory window: the number stored at addr
        return bytesToValue(readBytes(addr, sizeOf(opcode)), opcode); // Read 4 or 8 bytes, then translate
    }

    @Override
    public HashMap<String, Object> snapshot() { // What the memory window draws: every byte as a number 0..255
        ArrayList<Integer> bytes = new ArrayList<>(); // New list each time (snapshot rule)
        for (int i = 0; i < data.length; i++) {
            bytes.add(data[i] & 0xFF); // & 0xFF turns the signed byte -56 back into 200
        }
        HashMap<String, Object> snap = new HashMap<>(); // Empty table
        snap.put("size", size()); // Number of addresses
        snap.put("bytes", bytes); // Every byte
        return snap;
    }
}
