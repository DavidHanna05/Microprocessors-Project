// Runs every test: each class whose name ends in "Test", each public method whose name starts with "test".
// A new object is made for every test method, so the constructor works as setUp.
// Run: java -cp out testing.TestRunner            (all tests)
//      java -cp out testing.TestRunner Memory     (only classes whose name contains "Memory")

package testing; // Test helpers live in the package "testing"

import java.io.IOException; // Thrown if the out folder cannot be read
import java.lang.reflect.InvocationTargetException; // Wraps the exception a test method threw
import java.lang.reflect.Method; // One method of a class, found at run time
import java.lang.reflect.Modifier; // Tells whether a method is public
import java.nio.file.Files; // Walks the folder of compiled classes
import java.nio.file.Path; // A file path
import java.nio.file.Paths; // Makes a Path from text
import java.util.ArrayList; // Growable list
import java.util.Arrays; // Sorting the methods
import java.util.Comparator; // Sort by name
import java.util.List; // List type
import java.util.stream.Stream; // Result of Files.walk

public final class TestRunner {
    private TestRunner() { // Only main(): never create a TestRunner object
    }

    public static void main(String[] args) throws Exception {
        String filter = args.length > 0 ? args[0] : ""; // Optional part of a class name, e.g. "Memory"
        Path root = Paths.get("out"); // Folder javac wrote the .class files into
        int passed = 0; // Counters for the summary
        List<String> failures = new ArrayList<>(); // "Class.method: message" for every failed test
        for (String className : findTestClasses(root)) { // e.g. "core.MemoryTest"
            if (!className.contains(filter)) continue; // Skip classes the user did not ask for
            Class<?> testClass = Class.forName(className); // Load the class
            Method[] methods = testClass.getDeclaredMethods(); // All its methods
            Arrays.sort(methods, Comparator.comparing(Method::getName)); // Same order every run
            for (Method method : methods) {
                boolean isTest = method.getName().startsWith("test") // Name starts with "test"
                        && method.getParameterCount() == 0 // Takes no arguments
                        && Modifier.isPublic(method.getModifiers()); // And is public
                if (!isTest) continue; // Helpers are skipped
                String name = testClass.getSimpleName() + "." + method.getName(); // For the report
                try {
                    Object instance = testClass.getDeclaredConstructor().newInstance(); // Fresh object per test (constructor = setUp)
                    method.invoke(instance); // Run the test
                    passed++; // No exception: passed
                    System.out.println("  ok    " + name);
                } catch (InvocationTargetException e) { // The test method threw something
                    Throwable cause = e.getCause(); // The real exception (AssertionError for a failed check)
                    failures.add(name + ": " + cause); // Remember it for the summary
                    System.out.println("  FAIL  " + name + ": " + cause);
                    StackTraceElement where = findLineInTest(cause, testClass); // Line in the test file that failed
                    if (where != null) System.out.println("        at " + where);
                }
            }
        }
        System.out.println(); // Blank line before the summary
        System.out.println(passed + " passed, " + failures.size() + " failed"); // Summary
        System.exit(failures.isEmpty() ? 0 : 1); // Exit code 1 tells scripts that something failed
    }

    private static List<String> findTestClasses(Path root) throws IOException { // All "...Test" classes under root
        List<String> names = new ArrayList<>(); // Class names found
        try (Stream<Path> files = Files.walk(root)) { // Every file under out/, in all subfolders
            files.forEach(file -> {
                String relative = root.relativize(file).toString().replace('\\', '/'); // e.g. "core/MemoryTest.class"
                if (relative.endsWith("Test.class") && !relative.contains("$")) { // $ = inner class, not a test class
                    names.add(relative.replace(".class", "").replace('/', '.')); // -> "core.MemoryTest"
                }
            });
        }
        names.sort(null); // Alphabetical order
        return names;
    }

    private static StackTraceElement findLineInTest(Throwable error, Class<?> testClass) { // First stack line inside the test class
        for (StackTraceElement element : error.getStackTrace()) {
            if (element.getClassName().equals(testClass.getName())) return element; // e.g. core.MemoryTest.testLw(MemoryTest.java:40)
        }
        return null; // Not found
    }
}
