# CLAUDE.md: Tomasulo Simulator (CSEN 702, Winter 2026)

Read this whole file before writing any code. It is the contract between the five team members:
if your code follows the interfaces below, all parts will fit together when we merge.

## The project

A simulator of the Tomasulo algorithm (course brief: CSEN 702 project requirements).
It loads a MIPS program from a .txt file and shows, cycle by cycle, the instruction queue, every
reservation station and buffer, both register files, the cache, and the CDB.

- **Deadline:** submission Thu 10 Dec 2026, 11:59 PM. Evaluation 12-19 Dec: **every member must be able
  to explain every part**, so keep code simple and commented.
- **Language:** the simulation core is **Java 17+, standard library only** (no Maven/Gradle, no JUnit).
  The **front end will be React/JavaScript; it is on hold**: do not write UI code yet. The core must work
  and be fully tested without any UI.
- **Source of truth, in this order:** (1) the project brief, (2) Lectures 11-12 and 13 (Tomasulo),
  (3) Lectures 1-3 (MIPS, pipeline, 2-bit predictor), (4) this file. If the brief says nothing,
  follow the lecture. If you find a contradiction, ask the team before coding around it.
- **Tracker (tasks, conventions, tests):** the team Google Sheet. Update your task status there.

## Build and run the tests

Needs a JDK 17 or newer (`javac -version`). From the project folder, in PowerShell or Git Bash:
```
javac --release 17 -d out src/core/*.java tests/core/*.java tests/testing/*.java
java -cp out testing.TestRunner
```
`out/` holds the compiled classes (git-ignored). A failed check prints `FAIL  MemoryTest.java:48: expected ...`.

## Rules for writing code (for humans and for Claude)

1. **Comment every line or small block** with a short end-of-line comment saying what it does,
   like the existing files. We must explain our code line by line in the evaluation.
2. **Only edit your own files** (see "Who owns what"). Changing a shared file (`Instruction`,
   `IssuedInstruction`, `Opcodes`, `OpType`, `StationKind`, `Operand`, `ReadyResult`, `ResultSource`,
   `Config`, `Component`, `Engine`) needs the team's agreement first.
3. **`src/core/` has no UI code.** All logic lives in `core`; the front end will only draw snapshots.
4. **The front end never computes anything.** It only copies values from the snapshot into tables.
   So everything a table needs must be in your component's `snapshot()`.
5. **Every component extends `Component`** (`src/core/Component.java`) and only talks to other parts
   through `engine` (`RegisterFiles regs = (RegisterFiles) engine.get("registers");`, `engine.broadcast(...)`, ...).
6. **Plain Java only**, so everyone can explain every line: classes, constructors, getters, interfaces,
   abstract classes, inheritance, enums, `ArrayList`, `HashMap` (`put`, `get`, `containsKey`,
   `getOrDefault`, `keySet`, `values`), arrays, `if`/`switch`/`for`/`while`, try/catch, bit shifts.
   **Do not use:** records, lambdas (`->`), method references (`::`), streams, `var`, `Optional`,
   `Map.of`/`List.of`, `static { }` blocks, generic methods (`<T> T ...`), reflection, extra libraries.
   (`LinkedHashMap` = a `HashMap` that remembers insertion order; only the Engine uses it.)
7. **Write a test for every step** in `tests/core/<YourPart>Test.java` (package `core`). How tests work
   (copy `MemoryTest.java`):
   - The class `extends TestCase` (from `tests/testing/`), which gives it the checks `assertEquals`,
     `assertTrue`, `assertFalse`, `assertNull`, `assertNotEquals`, `assertClose`, `assertArrayEquals`,
     `fail`, and `bytes(0x40, 0x04, ...)`. `assertEquals(5, x)` works whether x is an int or a long.
   - Each test is a method `void testSomething()`. A `public static void runAll()` calls each one on a
     fresh object: `new MemoryTest().testLw10000();`. Fields act as setUp (made fresh for every test).
   - Add **two lines** for your class in `tests/testing/TestRunner.java` (the example is in there).
   - Expected exceptions: `try { call(); fail("should throw"); } catch (IllegalArgumentException e) { ... }`.
   - To test alone, make an `Engine` with your component plus small **fake components** for the parts
     you depend on (a fake is a tiny class that `extends Component`, or extends the real class and
     overrides a method). See `SharedCodeTest.Recorder` and `MemoryTest.makeMemory`:
     `Engine engine = new Engine(new Config(), new ArrayList<Instruction>());`
     `engine.addComponent("registers", new FakeRegisters(engine));`
8. **Git:** never push to `main`. Work on your branch (`feature/parser`, `feature/rs`,
   `feature/memory`, `feature/cache-regs`, `feature/branch`), open a pull request, and have someone
   from another part review it.

## Folder structure

```
src/core/                      Simulation logic (package core), no UI
  Opcodes.java OpType.java StationKind.java     SHARED: opcode tables and helpers      (done)
  Instruction.java IssuedInstruction.java       SHARED: instruction records             (done)
  Operand.java ReadyResult.java ResultSource.java  SHARED: small types between parts    (done)
  Config.java                  SHARED: all user-entered values                          (done)
  Component.java Engine.java   SHARED: Component base class + Engine cycle loop         (done)
  Parser.java, IssueUnit.java                   Member 1
  ReservationStations.java, CDB.java            Member 2
  LoadStoreBuffers.java, Memory.java            Member 3   (Memory done, steps 1-2)
  Cache.java, RegisterFiles.java                Member 4
  BranchUnit.java, Pipeline.java                Member 5
  Simulator.java               Member 1 (at integration): createEngine(config, program) that registers all components
tests/
  core/<Part>Test.java         tests, one file per part (package core)
  testing/                     TestRunner + TestCase (shared)
  programs/*.txt               test programs
docs/                          report and screenshots
(front end)                    React, later; folder to be decided
```

## Java conventions used everywhere

- **Values:** integer register values are `Long`, FP register values are `Double`; anything that can
  be either (CDB values, operands, results) has type `Number`. Check with `value instanceof Double`
  or read with `value.longValue()` / `value.doubleValue()`.
- **Data holders use public fields** (`Config`, `IssuedInstruction`): `config.cacheSize`,
  `record.execStart = cycle;`. Everything else uses methods.
- **Cycle fields of `IssuedInstruction` are `int`, 0 = "not yet"** (cycles start at 1), so there are no nulls:
  `record.execEnd > 0 && record.execEnd < cycle`.
- **Errors:** bad input → `throw new IllegalArgumentException("clear message")` (Python's `ValueError`).
- **Lists and maps:** use `ArrayList` and `HashMap` as the declared types (`ArrayList<String> x = new ArrayList<>();`).
- **"Not set" values without null:** in `Instruction`, `immediate` is 0 if none, `targetIndex` is -1 until
  resolved, `getAccessSize()` is 0 for non-memory instructions. Unused register fields are `null`.
- **Snapshots** (`snapshot()` returns `HashMap<String, Object>`): build **new** maps/lists every call (the
  engine keeps every cycle's snapshot, they must never change later), and put only `String`, numbers,
  `Boolean`, `null`, `ArrayList` and `HashMap` inside, so the snapshot can be sent to the front end.
- **Names:** classes `PascalCase`, methods and fields `camelCase`. Component names in the engine stay
  the strings below (`"load_store"`, ...).

## Agreed conventions (do not change without the team)

**Timing (checked against Lecture 11-12 Example 1 and Lecture 13):**
- One instruction is issued per cycle, **in program order (FIFO)**. If the head of the queue cannot
  issue (structural hazard, address clash, ...), **nothing behind it issues** that cycle.
- Each cycle runs three phases in this order for all components: **write result → execute → issue**.
- An instruction issued in cycle N starts executing in **N+1 at the earliest**.
- A value broadcast on the CDB in cycle N lets a waiting station start executing in **N+1**
  (Lecture 11-12: L2 writes in cycle 5, MUL starts in 6). **Record the cycle an operand arrived** and
  only start when `arrivalCycle < cycle`, because write result runs before execute in the same cycle.
- An instruction issued in the **same** cycle as a broadcast receives that value at issue (Lecture
  11-12, cycle 4). This happens automatically because write result runs before issue.
- Execution of latency L starting in cycle S ends in cycle **S+L-1** (`execEnd`). Its result can be
  written at the earliest in **execEnd + 1**.
- A station/buffer is freed in the cycle it writes and can take a new instruction **next cycle**
  (mark it free from `cycle + 1`).
- **CDB:** one broadcast per cycle. If several results are ready, the **oldest** (smallest `issueNo`)
  wins; the others wait. Stores and branches do not use the CDB.
- **Stores** execute once both address and value are ready, then write to memory in the next cycle
  (Lecture 13: S.D executes 16, writes 17).

**Instructions** (`Opcodes.java`): ADD.D SUB.D MUL.D DIV.D ADD.S SUB.S MUL.S DIV.S, ADDI SUBI
(32-bit, sign-extended) DADDI DSUBI (64-bit), LW LD L.S L.D, SW SD S.S S.D, BEQ BNE BEQZ BNEZ.
- All instructions, integer included, enter Tomasulo (brief overrides the lecture). Integer ALU ops
  use I stations; DIV shares the M stations; branches use B stations.
- Registers R0-R31 and F0-F31 (separate files). R0 is always 0; writes to R0 are ignored.
- Integer values are `long`s kept in range with `Opcodes.wrapInt(value, Opcodes.intResultBits(op))`
  (64 bits for loads; Java `long` arithmetic already wraps at 64 bits). FP values are `double`s;
  `.S` results are rounded to 32-bit float with `(double) (float) x`.

**Input format** (Lectures 1-3): `L.D F4, 0(R2)`, `MUL.D F0, F4, F6`, `ADDI R1, R0, #8`,
`BNE R1, R2, LOOP`, `BNEZ R1, LOOP`. One instruction per line, `LABEL:` on its own line or before an
instruction, `#` before immediates optional, spaces optional, case-insensitive, blank lines and
comments (`;` or `//`) ignored.

**Memory and cache:**
- Memory is a byte array (one byte per address), **big-endian**: the most significant byte is at the
  lowest address. Floats use IEEE 754 (`Float.floatToIntBits` 4 bytes, `Double.doubleToLongBits` 8 bytes,
  then cut into bytes with shifts, see `Memory.java`). LW/SW/L.S/S.S access 4 bytes, LD/SD/L.D/S.D access 8 bytes.
  LW sign-extends to 64 bits. Java bytes are signed: show them as 0-255 with `b & 0xFF`.
- Effective address = offset + base register.
- Cache: fully associative, starts empty, LRU replacement, write-back with write-allocate.
  block number = address / blockSize. A hit means the block is in the cache.
  An access spanning two blocks counts as two block accesses (times added).
- **Load/store time** = its own latency (address calculation) + cache time
  (hit latency on a hit; hit latency + miss penalty on a miss), for each block touched.
- **Address clashes (Lecture 13, slides 32-34):** the address is computed **at issue**, in program
  order, so the base register must be ready at issue (otherwise the load/store stalls at the head of
  the queue). A load is not issued while an earlier unfinished **store** has the same address. A store
  is not issued while an earlier unfinished **load or store** has the same address. Both stall.

**Branches:** 2-bit predictor per branch address (a prediction changes only after two misses in a
row, Lecture 3), starting state agreed by the team (default: weakly not taken). Instructions after a
branch are issued on the predicted path but **do not start executing until the branch resolves** (no
speculation). The branch resolves in its write-result step (execEnd + 1). On a misprediction: call
`engine.flush(branch.issueNo)`, restore the register status checkpoint taken when the branch issued,
and redirect the issue unit to the correct instruction.

**Regular pipeline mode** (Lecture 3): IF ID EX MEM WB in order, FP ops repeat EX for their latency,
the divider is not pipelined, RAW stalls in ID with forwarding. Output is a stall table like Lecture 3
slide 85. It is a separate simulator (`Pipeline.java`) and does not use Tomasulo components.

## Shared code you will use (already written)

### `Opcodes`, `OpType`, `StationKind`
- `OpType`: `FP_ADD FP_MUL FP_DIV INT_ALU LOAD STORE BRANCH` (`.label` = readable name).
- `StationKind`: `FP_ADD("A") FP_MUL("M") INT("I") LOAD("L") STORE("S") BRANCH("B")` (`.letter`).
- `Opcodes` (all static): `ALL_OPCODES` (String array, fixed order), `opTypeOf(op)` (null if unknown),
  `stationFor(opType)`, `accessSize(op)` (0 if not a load/store), `intResultBits(op)` (32 or 64),
  `normalizeOpcode(text)` (null if unknown), `makeTag(kind, n)` → `"A2"`,
  `registerFileOf(reg)` → `'F'`/`'R'`, `wrapInt(value, bits)`.

### `Instruction` (never changes; one per program line)
`new Instruction(index, opcode, dest, src1, src2, immediate, targetLabel, targetIndex, label, raw)`
(`immediate` 0 if none, `targetIndex` -1 if none). Getters: `getIndex()`, `getOpcode()`, `getDest()`,
`getSrc1()`, `getSrc2()`, `getImmediate()`, `getTargetLabel()`, `getTargetIndex()`, `getLabel()`,
`getRaw()`; plus `getOpType()`, `getStationKind()`, `getAccessSize()` (0 for non-memory),
`getSources()`, `withTargetIndex(i)` (copy with the branch target filled in).
Unused register/label fields are `null`. Field use per type: ALU `dest, src1, src2`; ADDI-type `dest, src1, immediate`;
load `dest, src1=base, immediate=offset`; store `src1=base, src2=value register, immediate=offset`;
branch `src1, src2 (null for BEQZ/BNEZ), targetLabel, targetIndex`.

### `IssuedInstruction` (one per issue; public fields)
`issueNo`, `instruction`, `iteration`, `tag`, `issueCycle`, `execStart`, `execEnd`, `writeCycle`
(0 = not yet), `flushed`; methods `isFinished()`, `isOlderThan(other)`, `toMap()`.

### Small shared types
- `Operand`: what `registers.read` returns. `new Operand(5L, null)` = ready, `new Operand(null, "L1")` =
  waiting; `getValue()`, `getTag()`, `isReady()` (tag is null).
- `ReadyResult`: one result waiting for the CDB. `new ReadyResult(record, tag, value)`; `getRecord()`,
  `getTag()`, `getValue()`.
- `ResultSource` interface: `ArrayList<ReadyResult> readyResults(int cycle)`, `void release(String tag, int cycle)`.
  `ReservationStations` and `LoadStoreBuffers` implement it, so the CDB treats both the same way.

### `Config` (public fields)
`latencies` (opcode → cycles), `stationSizes` (tag letter → count), `cacheSize`, `blockSize`,
`cacheHitLatency`, `cacheMissPenalty`, `memorySize`, `intRegisters` (`"R2"` → Long),
`fpRegisters` (`"F4"` → Double), `memoryPreload` (address → byte 0-255).
Methods: `latencyOf(op)`, `sizeOf(kind)`, `memoryCycles(op, hit)`, `numCacheBlocks()`,
`validate()` (list of error messages; empty = valid).

### `Component` and `Engine`
- `Component(engine)`: override only what you need: `writeResult(cycle)`, `execute(cycle)`,
  `issue(cycle)`, `onCdb(tag, value)`, `flush(afterIssueNo)`, `snapshot()`, `isIdle()`.
  Your constructor must call `super(engine)`; then use the protected field `engine`.
- `new Engine(config, program)`, then `addComponent(name, c)` for each component (in run order).
  Methods: `step()`, `run()`, `next()`, `previous()`, `current()`, `newIssue(instruction)` (creates the
  IssuedInstruction), `broadcast(tag, value)`, `flush(afterIssueNo)`, `get(name)` (returns a `Component`:
  cast it, `(RegisterFiles) engine.get("registers")`), `isFinished()`, getters `getConfig()`,
  `getProgram()`, `getCycle()`, `getIssued()`, `getHistory()`, `getCdbLog()`, `getView()`.
  To start over (Reset button), make a new Engine.
- Snapshot (what the front end will draw): a `HashMap` with `"cycle"`, `"issued"` (list of `toMap()` rows),
  `"cdb"` (list of `{tag, value}`), `"finished"`, `"components"` (name → that component's `snapshot()`).

## Component names and run order

`Simulator.createEngine(config, program)` registers components in this order (it is also the order inside each phase):

| Name | Class | File (src/core/) | Owner |
|---|---|---|---|
| `"registers"` | `RegisterFiles` | RegisterFiles.java | Member 4 |
| `"memory"` | `Memory` | Memory.java | Member 3 |
| `"cache"` | `Cache` | Cache.java | Member 4 |
| `"stations"` | `ReservationStations` | ReservationStations.java | Member 2 |
| `"load_store"` | `LoadStoreBuffers` | LoadStoreBuffers.java | Member 3 |
| `"branch"` | `BranchUnit` | BranchUnit.java | Member 5 |
| `"cdb"` | `CDB` | CDB.java | Member 2 |
| `"issue"` | `IssueUnit` | IssueUnit.java | Member 1 |

Each of these files already exists as an empty class that compiles; fill in your own.

## Interfaces between parts (implement exactly these signatures)

- **registers** (M4): `Operand read(String reg)`, `void setQi(String reg, String tag)`,
  `void write(String reg, Number value)` (R0 ignored), `int checkpoint()`, `void restore(int id)`,
  `void dropCheckpoint(int id)`.
  `onCdb`: every register whose `qi` equals the tag takes the value and sets `qi = null` (also inside saved
  checkpoints, so a restore never brings back a tag that already finished).
- **memory** (M3, done): `byte[] readBytes(int addr, int n)`, `void writeBytes(int addr, byte[] data)`,
  `byte[] valueToBytes(Number value, String opcode)`, `Number bytesToValue(byte[] data, String opcode)`,
  `void storeValue(int addr, Number value, String opcode)`, `Number readValue(int addr, String opcode)`.
  Out-of-range address → `IllegalArgumentException` with a clear message.
- **cache** (M4): `CacheResult access(int addr, int size, boolean isWrite, byte[] data)` where
  `CacheResult` is a small class (M4 writes it in `CacheResult.java`) with public fields
  `byte[] data` (bytes read; null for writes), `int cycles` (cache time), and two lists of the same length
  `ArrayList<Integer> blocks` / `ArrayList<Boolean> hits` (block number touched, hit or miss). Fills
  from / writes back to memory itself. Loads/stores call it **when they start executing**; total time =
  `config.latencyOf(opcode) + result.cycles`.
- **stations** (M2, `implements ResultSource`): `boolean hasFree(StationKind kind, int cycle)`,
  `String accept(IssuedInstruction record, Number vj, Number vk, String qj, String qk, int cycle)` → tag,
  `readyResults(cycle)` (only those with `execEnd < cycle`), `release(tag, cycle)`.
- **load_store** (M3, `implements ResultSource`): `boolean canIssue(Instruction instruction, int address, int cycle)`
  (free buffer and no clash), `String accept(IssuedInstruction record, int address, Number v, String q, int cycle)`
  (v/q = store value or its tag; both null for loads), `readyResults(cycle)`, `release(tag, cycle)`.
- **branch** (M5): `boolean hasFree(int cycle)`, `boolean predict(int index)` (true = taken),
  `String accept(IssuedInstruction record, Number vj, Number vk, String qj, String qk, boolean predictedTaken, int checkpointId, int cycle)`,
  `boolean canExecute(IssuedInstruction record)` (false while an older branch is unresolved; stations
  and buffers must check this before starting execution).
- **cdb** (M2): in `writeResult`, collects `readyResults(cycle)` from `"stations"` and `"load_store"`
  (as `ResultSource`), broadcasts the oldest with `engine.broadcast(tag, value)`, sets
  `record.writeCycle = cycle`, and calls `release(tag, cycle)` on its owner.
- **issue** (M1): `void redirect(int index)` (used by branch on a misprediction), `snapshot()` with the queue.

---

# Work plan per member

Do the steps in order. Each step ends with a test; do not start the next step until it passes.
**UI steps are on hold** until the team starts the React front end; for now, make sure your
`snapshot()` holds everything the UI step describes, and test it.

## Member 1: parser, issue stage, status table, integration

1. **Parser basics** (`Parser.java`): `public static ArrayList<Instruction> parseProgram(String text)`. Split
   lines, drop comments and blank lines, uppercase, split `LABEL:`, `normalizeOpcode`, fill fields per
   type (table above), `raw` = original line, `index` = position.
   *Test:* parse `tests/programs/example_loop.txt` (read it with `new String(Files.readAllBytes(Paths.get(...)))`):
   8 instructions, `L.D` has `dest="F0"`, `src1="R1"`, `immediate=0`, label `"LOOP"`.
2. **Labels and errors:** resolve `targetLabel` → `targetIndex` (`withTargetIndex`). Throw
   `IllegalArgumentException("Line 5: unknown opcode FOO")`-style errors for unknown opcodes, wrong
   operand count, bad registers, undefined labels.
   *Test:* BNE in the example points to index 2; each bad line gives the right message.
3. **Issue unit, ALU and branches** (`IssueUnit.java`): keep `pc`; in `issue(cycle)` take `program.get(pc)`,
   check a free station (`stations.hasFree` / `branch.hasFree`), read operands with `registers.read`
   (value → V, tag → Q), call `engine.newIssue`, `accept(...)`, set the record's `tag`, and
   `registers.setQi(dest, tag)` (this renaming removes WAR/WAW). Branches: `predict`, take a
   `registers.checkpoint()`, next `pc` = target or `pc + 1`. Stall (do nothing) if not possible.
   *Test:* with fake stations/registers, issue the brief's example; check tags, Q fields, stalls when full.
4. **Loads and stores:** base register must be ready (`operand.isReady()`), else stall. Address =
   offset + base value. Ask `loadStore.canIssue`; stall if false. Loads set `qi` of dest; stores pass
   the value register as V or Q. Add `redirect(index)` and `isIdle()` (`pc >= program.size()`).
   *Test:* load with unready base stalls; clash stall with a fake load_store.
5. **UI (on hold):** code listing with the next instruction highlighted, the queue, and the instruction
   status table from `snapshot["issued"]` (columns: iteration, instruction, issue, execute
   `start…end`, write; flushed rows greyed). Now: the issue unit's snapshot has `pc` and the queue.
6. **Integration (Wed):** `Simulator.createEngine(config, program)`: `new Engine(...)` + `addComponent` for each component in the order above; run
   every program in `tests/programs/` end to end (`Simulator.createEngine(config, program).run()`).

## Member 2: reservation stations, execution, CDB

1. **Station table** (`ReservationStations.java`): for kinds FP_ADD, FP_MUL, INT create
   `config.sizeOf(kind)` entries tagged A1.., M1.., I1.. with fields busy, op, vj, vk, qj, qk,
   a, remaining, record, plus the cycle each operand arrived and the cycle the entry becomes free.
   Implement `hasFree`, `accept`, `snapshot`.
   *Test:* fill all A stations, `hasFree` turns false; tags are correct.
2. **Operands from the CDB:** `onCdb(tag, value)` fills vj/vk and clears qj/qk where they match;
   store the arrival cycle (`engine.getCycle()`).
   *Test:* station waiting on `L1` gets the value; others ignore it.
3. **Execution:** in `execute(cycle)` start an entry when both Q are empty, `arrival < cycle`,
   `record.issueCycle < cycle`, and `branch.canExecute(record)`; set `execStart`,
   `remaining = latency`; count down; at 0 set `execEnd` and compute the value
   (FP: + - * /, `.S` rounded to 32-bit; integer: `wrapInt`; divide by zero gives Infinity/NaN, never crashes).
   *Test:* reproduce Lecture 11-12 Example 1 timings (MUL.D 6…15, write 16) using fake loads.
4. **CDB** (`CDB.java`): collect `readyResults` from stations and load_store, broadcast the oldest, set
   `writeCycle`, `release` it; keep this cycle's broadcast and the waiting list for the snapshot.
   Implement `readyResults`/`release` in stations (freed from `cycle + 1`).
   *Test:* two results ready in the same cycle: the older wins, the other writes next cycle.
5. **Flush:** `flush(afterIssueNo)` clears entries whose record is younger.
   *Test:* entries younger than the given issueNo disappear.
6. **UI (on hold):** one table per station kind with busy/op/vj/vk/qj/qk/a/remaining, and a line showing
   this cycle's CDB broadcast. Now: make sure the snapshots hold all of these.

## Member 3: load/store buffers, address clashes, memory

1. **Memory** (`Memory.java`): done (byte array from `config.memoryPreload`, `readBytes`, `writeBytes`,
   range checks). *Tests in `MemoryTest`.*
2. **Value conversion:** done (`valueToBytes` / `bytesToValue` / `storeValue` / `readValue`,
   big-endian, LW sign-extended, LD 64-bit signed, L.S/L.D IEEE 754). *Tests in `MemoryTest`.*
3. **Buffers** (`LoadStoreBuffers.java`): L1.. and S1.. entries (busy, address, v, q for stores,
   remaining, record); `accept`, `onCdb` for store values, `snapshot`.
   *Test:* fill all load buffers; store waiting on `M1` receives the value.
4. **Address clashes:** `canIssue(instruction, address, cycle)`: free buffer of the right kind AND no
   unfinished older clash (load vs stores; store vs loads and stores), comparing the **byte ranges**
   each access touches. The issue unit stalls when it returns false.
   *Test:* Lecture 13 slides 26-34 cases (LD 10(R1), SD 12(R2), ... with R1=10, R2=8, R3=6, R4=4).
5. **Execution:** start when ready (as in Member 2 step 3, including `branch.canExecute`): call
   `cache.access` at start, `remaining = latencyOf(op) + result.cycles`; loads keep the read data and
   convert it with `bytesToValue`; stores write in `writeResult` the cycle after `execEnd` (no CDB),
   then free. Implement `readyResults` / `release` for loads (freed from `cycle + 1`), and `flush`.
   *Test:* with a fake cache returning hit/miss, a miss load takes latency + hit + penalty cycles.
6. **UI (on hold):** load and store buffer tables, and a memory window (address, bytes in hex, value;
   preload a typed value at an address before the run using `storeValue`). Document the addressing
   strategy for the report.

## Member 4: cache, register files

1. **UI (on hold):** main window with top bar (Load program, Config, Previous, Next, Run to end,
   Reset, cycle counter, Tomasulo/regular mode switch) and all panels visible at once, calling
   `engine.previous/next/run` (Reset = make a new engine) and drawing `engine.current()`. Skip until the front end starts;
   go to step 2.
2. **Register files** (`RegisterFiles.java`): R0-R31 and F0-F31 with value and qi, preloaded from
   `config.intRegisters` / `config.fpRegisters`; `read`, `setQi`, `write` (R0 ignored), `onCdb`
   (only if qi still matches the tag).
   *Test:* WAW case: F6 renamed from A1 to A2; broadcasting A1 must not overwrite F6.
3. **Checkpoints:** `checkpoint()`, `restore(id)`, `dropCheckpoint(id)`; `onCdb` also clears matching
   tags inside saved checkpoints.
   *Test:* checkpoint, set qi, broadcast an older tag, restore: no finished tag comes back.
4. **Cache** (`Cache.java`): `config.numCacheBlocks()` slots (valid, tag = block number, dirty, data
   bytes, last used cycle); `access()` per block touched: hit → hit latency; miss → hit latency +
   penalty, fill the block from memory, evict LRU (write back if dirty).
   *Test:* the brief's loop addresses 0, 8, 16, 24 with block size 16 give miss, hit, miss, hit;
   an access at 12 with size 8 touches two blocks.
5. **UI (on hold):** two register tables (register, value, Qi; editable before the run) and the cache
   slots table plus hit/miss counters. Now: snapshots hold these, including hit/miss counters.

## Member 5: config, branches, regular pipeline

1. **UI (on hold):** config form for every `Config` field with defaults filled in; on OK run
   `config.validate()` and show the errors instead of closing. Skip for now; `validate()` already exists.
2. **Predictor** (in `BranchUnit.java`, or a `BranchPredictor.java` you own): 2-bit counter per branch
   index (states 0-3: strongly not taken, weakly not taken, weakly taken, strongly taken);
   `predict(index)`, `update(index, taken)`.
   *Test:* from weakly not taken, the outcome sequence T, T, N gives predictions N, T, T.
3. **Branch unit** (`BranchUnit.java`): B stations; `hasFree`, `accept`, `onCdb` for operands;
   execute like an integer station (compare src1 with src2, or with 0 for BEQZ/BNEZ);
   `canExecute(record)` = no unresolved branch older than `record`.
   *Test:* an instruction issued after an unresolved branch cannot start.
4. **Resolve and flush:** in `writeResult` (the cycle after `execEnd`), compare the outcome with the
   prediction, `update` the predictor; if wrong: `engine.flush(record.issueNo)`,
   `registers.restore(checkpoint)`, `issue.redirect(correctIndex)`; else `dropCheckpoint`. Free the station.
   *Test:* the brief's loop exit mispredicts once and flushes the wrongly issued instructions.
5. **Regular pipeline** (`Pipeline.java`): `simulatePipeline(program, config)` producing per
   instruction the stage in each cycle (IF ID EX/A1../M1.. MEM WB, "Stall"), following Lecture 3.
   Return plain lists/maps (or a small record) so it can be sent to the front end.
   *Test:* reproduce the Lecture 3 slide 85 table (L.D, MUL.D, ADD.D, S.D, latencies 7 and 4).
6. **UI (on hold):** predictor table (branch, state, prediction, outcome, flush log) and the pipeline
   stall table + total cycles Tomasulo vs pipeline.
