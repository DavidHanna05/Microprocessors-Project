// Base class of every test class: gives it the checks below (assertEquals, assertTrue, ...).
// A failed check prints the file and line that failed, counts it, and the test goes on.

package testing; // Test helpers live in the package "testing"

import java.util.Arrays; // Arrays.equals / Arrays.toString for byte arrays

public class TestCase {
    private static int passed = 0; // Checks that passed, counted over all test classes
    private static int failed = 0; // Checks that failed

    public static int getPassed() { return passed; } // Used by TestRunner for the summary
    public static int getFailed() { return failed; }

    private static void record(boolean ok, String message) { // Counts one check; prints where it failed
        if (ok) {
            passed++;
            return;
        }
        failed++;
        System.out.println("  FAIL  " + findTestLine() + ": " + message);
    }

    private static String findTestLine() { // The line in YOUR test file that called the check, e.g. "MemoryTest.java:40"
        StackTraceElement[] calls = new Throwable().getStackTrace(); // The chain of method calls that led here
        for (int i = 0; i < calls.length; i++) {
            if (!calls[i].getClassName().equals("testing.TestCase")) { // Skip the calls inside this file
                return calls[i].getFileName() + ":" + calls[i].getLineNumber();
            }
        }
        return "?"; // Not found (should not happen)
    }

    public static void crashed(String testClass, Exception e) { // TestRunner calls this when a test threw an unexpected exception
        failed++;
        System.out.println("  CRASH " + testClass + ": " + e); // The exception and its message
        StackTraceElement[] calls = e.getStackTrace(); // Where it happened
        for (int i = 0; i < calls.length && i < 5; i++) { // First few lines are enough to find it
            System.out.println("        at " + calls[i]);
        }
    }

    // The checks

    protected void fail(String message) { // Always fails (e.g. "this line should not be reached")
        record(false, message);
    }

    protected void assertTrue(boolean condition) { // Fails if condition is false
        record(condition, "expected true, got false");
    }

    protected void assertFalse(boolean condition) { // Fails if condition is true
        record(!condition, "expected false, got true");
    }

    protected void assertNull(Object actual) { // Fails unless actual is null
        record(actual == null, "expected null, got <" + actual + ">");
    }

    protected void assertEquals(Object expected, Object actual) { // Any two values: 64 vs size(), -1L vs a Long, 2.5 vs a Double, lists
        record(same(expected, actual), "expected <" + expected + "> but was <" + actual + ">");
    }

    protected void assertNotEquals(Object unexpected, Object actual) { // Fails if they are equal
        record(!same(unexpected, actual), "did not expect <" + actual + ">");
    }

    protected void assertClose(double expected, double actual, double tolerance) { // Floats that may differ a little
        record(Math.abs(expected - actual) <= tolerance,
                "expected <" + expected + "> +/- " + tolerance + " but was <" + actual + ">");
    }

    protected void assertArrayEquals(byte[] expected, byte[] actual) { // Same bytes in the same order
        record(Arrays.equals(expected, actual),
                "expected " + Arrays.toString(expected) + " but was " + Arrays.toString(actual));
    }

    protected byte[] bytes(int... values) { // bytes(0x00, 0x27, 0xFF) -> byte array; "int..." means: any number of ints
        byte[] result = new byte[values.length]; // Same length
        for (int i = 0; i < values.length; i++) {
            result[i] = (byte) values[i]; // Keeps the low 8 bits (0xFF becomes -1, which is the same bit pattern)
        }
        return result;
    }

    private static boolean same(Object a, Object b) { // equals(), except that int 5 and long 5L count as the same number
        if (a == null || b == null) {
            return a == b; // Equal only if both are null
        }
        if ((a instanceof Integer || a instanceof Long) && (b instanceof Integer || b instanceof Long)) {
            return ((Number) a).longValue() == ((Number) b).longValue(); // Compare whole numbers by value
        }
        return a.equals(b); // Everything else (Double 2.5 is NOT equal to Long 2: FP and integer values differ)
    }
}
