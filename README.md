# Tomasulo Algorithm Simulator (CSEN 702, Winter 2026)

Simulator for the Tomasulo algorithm. The simulation core is written in Java (standard library only).
The front end (React) is not started yet.

## Requirements
JDK 17 or newer (`javac -version` must work). No libraries to install.

## Build and run the tests
From the project folder (works in PowerShell and in Git Bash):
```
javac --release 17 -d out src/core/*.java tests/core/*.java tests/testing/*.java
java -cp out testing.TestRunner
```
Run only some tests: `java -cp out testing.TestRunner Memory`

## Folder structure
| Path | What it holds | Owner |
|---|---|---|
| `src/core/` | Simulation logic (package `core`) | Everyone |
| `tests/core/` | Tests, one `<Part>Test.java` per part | Everyone |
| `tests/testing/` | Test runner and checks (`Assert`) | Shared |
| `tests/programs/` | Test programs (.txt) | Everyone |
| `docs/` | Report and screenshots | Everyone |

## Git workflow
- Never push directly to `main`.
- Work on your branch: `feature/parser`, `feature/rs`, `feature/memory`, `feature/cache-regs`, `feature/branch`.
- Open a pull request; someone from another workstream reviews it.
