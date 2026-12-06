// Small set of checks for our tests (we use only the standard library, so no JUnit).
// Use them with: import static testing.Assert.*;

package testing; // Test helpers live in the package "testing"

import java.util.Arrays; // Arrays.equals / toString for byte arrays
import java.util.Objects; // Objects.equals works with null too

public final class Assert {
    private Assert() { // Only static methods: never create an Assert object
    }

    public interface Code { // A piece of code to run inside assertThrows, written as a lambda: () -> memory.readBytes(-1, 1)
        void run() throws Exception;
    }

    public static void fail(String message) { // Stops the test and marks it failed
        throw new AssertionError(message);
    }

    public static void assertTrue(boolean condition) { // Fails if condition is false
        if (!condition) fail("expected true, got false");
    }

    public static void assertFalse(boolean condition) { // Fails if condition is true
        if (condition) fail("expected false, got true");
    }

    public static void assertNull(Object actual) { // Fails unless actual is null
        if (actual != null) fail("expected null, got <" + actual + ">");
    }

    public static void assertEquals(Object expected, Object actual) { // Any two values: 64 vs size(), -1L vs a Long, 2.5 vs a Double, lists, maps
        if (!same(expected, actual)) {
            fail("expected <" + expected + "> but was <" + actual + ">");
        }
    }

    private static boolean same(Object a, Object b) { // equals(), except that int 5 and long 5L count as the same number
        if (isWhole(a) && isWhole(b)) {
            return ((Number) a).longValue() == ((Number) b).longValue(); // Compare whole numbers by value, whatever their type
        }
        return Objects.equals(a, b); // Everything else (Double 2.5 is NOT equal to Long 2: FP and integer values differ)
    }

    private static boolean isWhole(Object x) { // Integer, Long, Short or Byte
        return x instanceof Integer || x instanceof Long || x instanceof Short || x instanceof Byte;
    }

    public static void assertNotEquals(Object unexpected, Object actual) { // Fails if they are equal
        if (same(unexpected, actual)) fail("did not expect <" + actual + ">");
    }

    public static void assertClose(double expected, double actual, double tolerance) { // Floats that may differ a little
        if (Math.abs(expected - actual) > tolerance) {
            fail("expected <" + expected + "> +/- " + tolerance + " but was <" + actual + ">");
        }
    }

    public static void assertArrayEquals(byte[] expected, byte[] actual) { // Same bytes in the same order
        if (!Arrays.equals(expected, actual)) {
            fail("expected " + Arrays.toString(expected) + " but was " + Arrays.toString(actual));
        }
    }

    public static <T extends Throwable> T assertThrows(Class<T> type, Code code) { // Fails unless code throws this type of exception
        try {
            code.run(); // Should throw
        } catch (Throwable thrown) {
            if (type.isInstance(thrown)) return type.cast(thrown); // Right exception: give it back so the test can check the message
            fail("expected " + type.getSimpleName() + " but got " + thrown); // Wrong exception
        }
        fail("expected " + type.getSimpleName() + " but nothing was thrown"); // No exception at all
        return null; // Never reached (fail always throws), but Java needs a return
    }

    public static byte[] bytes(int... values) { // bytes(0x00, 0x27, 0xFF) -> byte array; lets tests write bytes as 0..255
        byte[] result = new byte[values.length]; // Same length
        for (int i = 0; i < values.length; i++) {
            result[i] = (byte) values[i]; // Keeps the low 8 bits (0xFF becomes -1, which is the same bit pattern)
        }
        return result;
    }
}
