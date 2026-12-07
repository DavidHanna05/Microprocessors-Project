// Runs every test class. When you add a test class, add one line for it in main() below.
// Run: java -cp out testing.TestRunner

package testing; // Test helpers live in the package "testing"

import core.MemoryTest; // Member 3
import core.SharedCodeTest; // Shared code

public class TestRunner {
    public static void main(String[] args) {
        System.out.println("SharedCodeTest");
        try { SharedCodeTest.runAll(); } catch (Exception e) { TestCase.crashed("SharedCodeTest", e); }

        System.out.println("MemoryTest");
        try { MemoryTest.runAll(); } catch (Exception e) { TestCase.crashed("MemoryTest", e); }

        // Add your test class here, the same way:
        // System.out.println("ParserTest");
        // try { ParserTest.runAll(); } catch (Exception e) { TestCase.crashed("ParserTest", e); }

        System.out.println(); // Blank line before the summary
        System.out.println(TestCase.getPassed() + " checks passed, " + TestCase.getFailed() + " failed");
        if (TestCase.getFailed() > 0) {
            System.exit(1); // Exit code 1 tells scripts that something failed
        }
    }
}
