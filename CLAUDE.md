# CLAUDE.md: Tomasulo Simulator (CSEN 702, Winter 2026)

Read this whole file before writing any code. It is the contract between the five team members:
if your code follows the interfaces below, all parts will fit together when we merge.

## The project

A Python + Tkinter GUI simulator of the Tomasulo algorithm (course brief: CSEN 702 project requirements).
It loads a MIPS program from a .txt file and shows, cycle by cycle, the instruction queue, every
reservation station and buffer, both register files, the cache, and the CDB.

- **Deadline:** submission Thu 10 Dec 2026, 11:59 PM. Evaluation 12-19 Dec: **every member must be able
  to explain every part**, so keep code simple and commented.
- **Python 3.10+**, standard library only (Tkinter, unittest, struct). No pip packages.
- **Source of truth, in this order:** (1) the project brief, (2) Lectures 11-12 and 13 (Tomasulo),
  (3) Lectures 1-3 (MIPS, pipeline, 2-bit predictor), (4) this file. If the brief says nothing,
  follow the lecture. If you find a contradiction, ask the team before coding around it.
- **Tracker (tasks, conventions, tests):** the team Google Sheet. Update your task status there.

## Rules for writing code (for humans and for Claude)

1. **Comment every line or small block** with a short end-of-line comment saying what it does,
   like the existing files. We must explain our code line by line in the evaluation.
2. **Only edit your own files** (see "Who owns what"). Changing a shared file (`core/instruction.py`,
   `core/config.py`, `core/engine.py`) needs the team's agreement first.
3. **`core/` never imports Tkinter.** All logic lives in `core/`; `gui/` only draws snapshots.
4. **Panels never compute anything.** A panel only copies values from the snapshot into a table.
5. **Every component inherits `Component`** from `core/engine.py` and only talks to other parts through
   `self.engine` (`self.engine.get("registers")`, `self.engine.broadcast(...)`, ...).
6. **Write a test for every step** in `tests/test_<your_part>.py` (unittest). Use small fake
   components for the parts you depend on so you can test alone. Run all tests:
   `python -m unittest discover -s tests -t .`
7. **Git:** never push to `main`. Work on your branch (`feature/parser`, `feature/rs`,
   `feature/memory`, `feature/cache-regs`, `feature/branch`), open a pull request, and have someone
   from another part review it.

## Folder structure

```
main.py                    Starts the GUI
core/                      Simulation logic (no GUI)
  instruction.py           SHARED: Instruction, IssuedInstruction, opcode tables   (done)
  config.py                SHARED: Config, all user-entered values                 (done)
  engine.py                SHARED: Component base class + Engine cycle loop        (done)
  parser.py, issue.py      Member 1
  stations.py, cdb.py      Member 2
  load_store.py, memory.py Member 3
  cache.py, registers.py   Member 4
  branch.py, pipeline.py   Member 5
  simulator.py             Member 1 (at integration): build() that registers all components
gui/
  panel.py, main_window.py Member 4 (shared GUI, build first)
  config_dialog.py         Member 5 (shared GUI, build first)
  panels/*.py              one panel per member (see each member's steps)
tests/                     test_*.py files + programs/*.txt test programs
docs/                      report and screenshots
```

## Agreed conventions (do not change without the team)

**Timing (checked against Lecture 11-12 Example 1 and Lecture 13):**
- One instruction is issued per cycle, **in program order (FIFO)**. If the head of the queue cannot
  issue (structural hazard, address clash, ...), **nothing behind it issues** that cycle.
- Each cycle runs three phases in this order for all components: **write result → execute → issue**.
- An instruction issued in cycle N starts executing in **N+1 at the earliest**.
- A value broadcast on the CDB in cycle N lets a waiting station start executing in **N+1**
  (Lecture 11-12: L2 writes in cycle 5, MUL starts in 6). **Record the cycle an operand arrived** and
  only start when `arrival_cycle < cycle`, because write result runs before execute in the same cycle.
- An instruction issued in the **same** cycle as a broadcast receives that value at issue (Lecture
  11-12, cycle 4). This happens automatically because write result runs before issue.
- Execution of latency L starting in cycle S ends in cycle **S+L-1** (`exec_end`). Its result can be
  written at the earliest in **exec_end + 1**.
- A station/buffer is freed in the cycle it writes and can take a new instruction **next cycle**
  (mark it free from `cycle + 1`).
- **CDB:** one broadcast per cycle. If several results are ready, the **oldest** (smallest `issue_no`)
  wins; the others wait. Stores and branches do not use the CDB.
- **Stores** execute once both address and value are ready, then write to memory in the next cycle
  (Lecture 13: S.D executes 16, writes 17).

**Instructions** (`core/instruction.py`): ADD.D SUB.D MUL.D DIV.D ADD.S SUB.S MUL.S DIV.S, ADDI SUBI
(32-bit, sign-extended) DADDI DSUBI (64-bit), LW LD L.S L.D, SW SD S.S S.D, BEQ BNE BEQZ BNEZ.
- All instructions, integer included, enter Tomasulo (brief overrides the lecture). Integer ALU ops
  use I stations; DIV shares the M stations; branches use B stations.
- Registers R0-R31 and F0-F31 (separate files). R0 is always 0; writes to R0 are ignored.
- Integer values are Python ints kept in range with `wrap_int(value, INT_RESULT_BITS[op])`
  (64 bits for loads). FP values are Python floats; `.S` results are rounded to 32-bit float
  (`struct.unpack(">f", struct.pack(">f", x))[0]`).

**Input format** (Lectures 1-3): `L.D F4, 0(R2)`, `MUL.D F0, F4, F6`, `ADDI R1, R0, #8`,
`BNE R1, R2, LOOP`, `BNEZ R1, LOOP`. One instruction per line, `LABEL:` on its own line or before an
instruction, `#` before immediates optional, spaces optional, case-insensitive, blank lines and
comments (`;` or `//`) ignored.

**Memory and cache:**
- Memory is a byte array (one byte per address), **big-endian**: the most significant byte is at the
  lowest address. Floats use IEEE 754 (`struct` formats `>f` 4 bytes, `>d` 8 bytes).
  LW/SW/L.S/S.S access 4 bytes, LD/SD/L.D/S.D access 8 bytes. LW sign-extends to 64 bits.
- Effective address = offset + base register.
- Cache: fully associative, starts empty, LRU replacement, write-back with write-allocate.
  block number = address // block_size. A hit means the block is in the cache.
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
speculation). The branch resolves in its write-result step (exec_end + 1). On a misprediction: call
`engine.flush(branch_issue_no)`, restore the register status checkpoint taken when the branch issued,
and redirect the issue unit to the correct instruction.

**Regular pipeline mode** (Lecture 3): IF ID EX MEM WB in order, FP ops repeat EX for their latency,
the divider is not pipelined, RAW stalls in ID with forwarding. Output is a stall table like Lecture 3
slide 85. It is a separate simulator (`core/pipeline.py`) and does not use Tomasulo components.

## Shared code you will use (already written)

### `core/instruction.py`
- `Instruction` (frozen, one per program line): `index`, `opcode`, `dest`, `src1`, `src2`,
  `immediate`, `target_label`, `target_index`, `label`, `raw`; properties `op_type`, `station_kind`,
  `access_size`, `sources`.
  Field use per type: ALU `dest, src1, src2`; ADDI-type `dest, src1, immediate`; load
  `dest, src1=base, immediate=offset`; store `src1=base, src2=value register, immediate=offset`;
  branch `src1, src2 (None for BEQZ/BNEZ), target_label, target_index`.
- `IssuedInstruction` (one per issue): `issue_no`, `instruction`, `iteration`, `tag`, `issue_cycle`,
  `exec_start`, `exec_end`, `write_cycle`, `flushed`; `finished`, `is_older_than(other)`.
- Tables/helpers: `OPCODES`, `OpType`, `StationKind`, `STATION_FOR`, `ACCESS_SIZE`, `INT_RESULT_BITS`,
  `normalize_opcode(text)`, `make_tag(kind, n)`, `register_file_of(reg)`, `wrap_int(value, bits)`.

### `core/config.py`
`Config` fields: `latencies` (opcode → cycles), `station_sizes` (tag letter → count), `cache_size`,
`block_size`, `cache_hit_latency`, `cache_miss_penalty`, `memory_size`, `int_registers`,
`fp_registers`, `memory_preload` (address → byte). Methods: `latency_of(op)`, `size_of(kind)`,
`memory_cycles(op, hit)`, `num_cache_blocks`, `validate()` (list of error messages).

### `core/engine.py`
- `Component(engine)`: override only what you need: `write_result(cycle)`, `execute(cycle)`,
  `issue(cycle)`, `on_cdb(tag, value)`, `flush(after_issue_no)`, `snapshot()`, `is_idle()`.
- `Engine(config, program, build)`: `step()`, `run()`, `next()`, `previous()`, `current()`,
  `reset()`, `new_issue(instruction)` (creates the IssuedInstruction), `broadcast(tag, value)`,
  `flush(after_issue_no)`, `get(name)`, `add_component(name, c)`, `cycle`, `issued`, `history`.
- Snapshot (what panels draw): `{"cycle", "issued", "cdb", "finished", "components": {name: snapshot()}}`.

## Component names and run order

`core/simulator.py` registers components in this order (it is also the order inside each phase):

| Name | Class | File | Owner |
|---|---|---|---|
| `"registers"` | `RegisterFiles` | core/registers.py | Member 4 |
| `"memory"` | `Memory` | core/memory.py | Member 3 |
| `"cache"` | `Cache` | core/cache.py | Member 4 |
| `"stations"` | `ReservationStations` | core/stations.py | Member 2 |
| `"load_store"` | `LoadStoreBuffers` | core/load_store.py | Member 3 |
| `"branch"` | `BranchUnit` | core/branch.py | Member 5 |
| `"cdb"` | `CDB` | core/cdb.py | Member 2 |
| `"issue"` | `IssueUnit` | core/issue.py | Member 1 |

## Interfaces between parts (implement exactly these names)

- **registers** (M4): `read(reg) -> (value, qi)` (qi is a tag string or `None`), `set_qi(reg, tag)`,
  `write(reg, value)` (R0 ignored), `checkpoint() -> id`, `restore(id)`, `drop_checkpoint(id)`.
  `on_cdb`: every register whose `qi == tag` takes the value and sets `qi = None` (also inside saved
  checkpoints, so a restore never brings back a tag that already finished).
- **memory** (M3): `read_bytes(addr, n) -> bytes`, `write_bytes(addr, data)`,
  `value_to_bytes(value, opcode) -> bytes`, `bytes_to_value(data, opcode)`, `store_value(addr, value, opcode)`
  (used by the memory window to preload typed values). Out-of-range address → `ValueError` with a clear message.
- **cache** (M4): `access(addr, size, is_write, data=None) -> (data_or_None, cache_cycles, results)` where
  `results` is a list like `[(block_number, "hit"), (block_number, "miss")]`. Fills from / writes back to
  memory itself. Loads/stores call it **when they start executing**; total time =
  `config.latency_of(opcode) + cache_cycles`.
- **stations** (M2): `has_free(kind, cycle) -> bool`,
  `accept(record, vj, vk, qj, qk, cycle) -> tag`, `ready_results(cycle) -> [(record, tag, value)]`
  (only those with `exec_end < cycle`), `release(tag, cycle)`.
- **load_store** (M3): `can_issue(record_instruction, address, cycle) -> bool` (free buffer and no clash),
  `accept(record, address, v, q, cycle) -> tag` (v/q = store value or its tag; `None` for loads),
  `ready_results(cycle)`, `release(tag, cycle)`.
- **branch** (M5): `has_free(cycle)`, `predict(index) -> bool` (True = taken),
  `accept(record, vj, vk, qj, qk, predicted_taken, checkpoint_id, cycle) -> tag`,
  `can_execute(record) -> bool` (False while an older branch is unresolved; stations and buffers must
  check this before starting execution).
- **cdb** (M2): in `write_result`, collects `ready_results(cycle)` from `stations` and `load_store`,
  broadcasts the oldest with `engine.broadcast(tag, value)`, sets `record.write_cycle = cycle`, and
  calls `release(tag, cycle)` on its owner.
- **issue** (M1): `redirect(index)` (used by branch on a misprediction), `snapshot()` with the queue.

---

# Work plan per member

Do the steps in order. Each step ends with a test; do not start the next step until it passes.
Shared GUI pieces (Member 4 step 1, Member 5 step 1) come first because every panel needs them.

## Member 1: parser, issue stage, status table, integration

1. **Parser basics** (`core/parser.py`): `parse_program(text) -> list[Instruction]`. Split lines, drop
   comments and blank lines, uppercase, split `LABEL:`, `normalize_opcode`, fill fields per type
   (table above), `raw` = original line, `index` = position.
   *Test:* parse `tests/programs/example_loop.txt`: 8 instructions, `L.D` has `dest="F0"`,
   `src1="R1"`, `immediate=0`, label `"LOOP"`.
2. **Labels and errors:** resolve `target_label` → `target_index` (rebuild the frozen Instruction with
   `dataclasses.replace`). Raise `ValueError("Line 5: unknown opcode FOO")`-style errors for unknown
   opcodes, wrong operand count, bad registers, undefined labels.
   *Test:* BNE in the example points to index 2; each bad line gives the right message.
3. **Issue unit, ALU and branches** (`core/issue.py`, `IssueUnit(Component)`): keep `pc`; in `issue()`
   take `program[pc]`, check a free station (`stations.has_free` / `branch.has_free`), read operands with
   `registers.read` (value → V, tag → Q), call `engine.new_issue`, `accept(...)`, set the record's `tag`,
   and `registers.set_qi(dest, tag)` (this renaming removes WAR/WAW). Branches: `predict`, take a
   `registers.checkpoint()`, next `pc` = target or `pc + 1`. Stall (do nothing) if not possible.
   *Test:* with fake stations/registers, issue the brief's example; check tags, Q fields, stalls when full.
4. **Loads and stores:** base register must be ready (`qi is None`), else stall. Address = offset +
   base value. Ask `load_store.can_issue`; stall if False. Loads set `qi` of dest; stores pass the value
   register as V or Q. Add `redirect(index)` and `is_idle()` (`pc >= len(program)`).
   *Test:* load with unready base stalls; clash stall with a fake `load_store`.
5. **Panel** (`gui/panels/program_panel.py`): code listing with the next instruction highlighted, the
   queue, and the instruction status table from `snapshot["issued"]` (columns: iteration, instruction,
   issue, execute `start…end`, write; flushed rows greyed).
6. **Integration (Wed):** `core/simulator.py` with `build(engine)` registering all components in the
   order above; run every program in `tests/programs/` end to end.

## Member 2: reservation stations, execution, CDB

1. **Station table** (`core/stations.py`, `ReservationStations(Component)`): for kinds FP_ADD, FP_MUL,
   INT create `config.size_of(kind)` entries tagged A1.., M1.., I1.. with fields Busy, Op, Vj, Vk, Qj, Qk,
   A, remaining, record, plus the cycle each operand arrived and the cycle the entry becomes free.
   Implement `has_free`, `accept`, `snapshot`.
   *Test:* fill all A stations, `has_free` turns False; tags are correct.
2. **Operands from the CDB:** `on_cdb(tag, value)` fills Vj/Vk and clears Qj/Qk where they match;
   store the arrival cycle.
   *Test:* station waiting on `L1` gets the value; others ignore it.
3. **Execution:** in `execute(cycle)` start an entry when both Q are empty, `arrival < cycle`,
   `record.issue_cycle < cycle`, and `branch.can_execute(record)`; set `exec_start`,
   `remaining = latency`; count down; at 0 set `exec_end` and compute the value
   (FP: + - * /, `.S` rounded to 32-bit; integer: `wrap_int`; divide by zero gives `inf`/`nan`, never crashes).
   *Test:* reproduce Lecture 11-12 Example 1 timings (MUL.D 6…15, write 16) using fake loads.
4. **CDB** (`core/cdb.py`, `CDB(Component)`): collect `ready_results` from stations and load_store,
   broadcast the oldest, set `write_cycle`, `release` it; keep this cycle's broadcast and the waiting list
   for the snapshot. Implement `ready_results`/`release` in stations (freed from `cycle + 1`).
   *Test:* two results ready in the same cycle: the older wins, the other writes next cycle.
5. **Flush:** `flush(after_issue_no)` clears entries whose record is younger.
   *Test:* entries younger than the given issue_no disappear.
6. **Panel** (`gui/panels/stations_panel.py`): one table per station kind with
   Busy/Op/Vj/Vk/Qj/Qk/A/remaining, and a line showing this cycle's CDB broadcast.

## Member 3: load/store buffers, address clashes, memory

1. **Memory** (`core/memory.py`, `Memory(Component)`): `bytearray(config.memory_size)` loaded from
   `config.memory_preload`; `read_bytes`, `write_bytes`, range checks.
   *Test:* write then read 4 bytes; out of range raises `ValueError`.
2. **Value conversion:** `value_to_bytes` / `bytes_to_value` / `store_value`, big-endian, LW
   sign-extended, LD 64-bit signed, L.S/L.D IEEE 754.
   *Test:* 10000 as LW → `00 00 27 10`; -1 as LW → `FF FF FF FF` → -1; 2.5 as L.D round-trips.
3. **Buffers** (`core/load_store.py`, `LoadStoreBuffers(Component)`): L1.. and S1.. entries (Busy,
   Address, V, Q for stores, remaining, record); `accept`, `on_cdb` for store values, `snapshot`.
   *Test:* fill all load buffers; store waiting on `M1` receives the value.
4. **Address clashes:** `can_issue(instruction, address, cycle)`: free buffer of the right kind AND no
   unfinished older clash (load vs stores; store vs loads and stores), comparing the **byte ranges**
   each access touches. The issue unit stalls when it returns False.
   *Test:* Lecture 13 slides 26-34 cases (LD 10(R1), SD 12(R2), ... with R1=10, R2=8, R3=6, R4=4).
5. **Execution:** start when ready (as in Member 2 step 3, including `branch.can_execute`): call
   `cache.access` at start, `remaining = latency_of(op) + cache_cycles`; loads keep the read data and
   convert it with `bytes_to_value`; stores write in `write_result` the cycle after `exec_end` (no CDB),
   then free. Implement `ready_results` / `release` for loads (freed from `cycle + 1`), and `flush`.
   *Test:* with a fake cache returning hit/miss, a miss load takes latency + hit + penalty cycles.
6. **Panels:** `gui/panels/buffers_panel.py` (load and store buffer tables) and
   `gui/panels/memory_window.py` (separate window: address, bytes in hex, value; preload a typed value
   at an address before the run using `store_value`). Document the addressing strategy for the report.

## Member 4: main window (shared), cache, register files

1. **Shared GUI first** (`gui/panel.py`, `gui/main_window.py`, `main.py`): `Panel(tk.Frame)` with
   `render(snapshot)`; main window with top bar (Load program, Config, Previous, Next, Run to end, Reset,
   cycle counter, Tomasulo/regular mode switch) and the fixed panel grid from the plan (all panels
   visible at once). Buttons call `engine.previous/next/run/reset` and then `render(engine.current())` on
   every panel. Use empty placeholder panels until members deliver theirs.
   *Test:* window opens; with a fake engine, Next/Previous change the cycle counter.
2. **Register files** (`core/registers.py`, `RegisterFiles(Component)`): R0-R31 and F0-F31 with value and
   Qi, preloaded from `config.int_registers` / `config.fp_registers`; `read`, `set_qi`, `write`
   (R0 ignored), `on_cdb` (only if Qi still matches the tag).
   *Test:* WAW case: F6 renamed from A1 to A2; broadcasting A1 must not overwrite F6.
3. **Checkpoints:** `checkpoint()`, `restore(id)`, `drop_checkpoint(id)`; `on_cdb` also clears matching
   tags inside saved checkpoints.
   *Test:* checkpoint, set Qi, broadcast an older tag, restore: no finished tag comes back.
4. **Cache** (`core/cache.py`, `Cache(Component)`): `config.num_cache_blocks` slots (valid, tag = block
   number, dirty, data bytes, last used cycle); `access()` per block touched: hit → hit latency; miss →
   hit latency + penalty, fill the block from memory, evict LRU (write back if dirty).
   *Test:* the brief's loop addresses 0, 8, 16, 24 with block size 16 give miss, hit, miss, hit;
   an access at 12 with size 8 touches two blocks.
5. **Panels:** `gui/panels/registers_panel.py` (two tables: register, value, Qi; editable before the run)
   and `gui/panels/cache_panel.py` (slots table plus hit/miss counters).

## Member 5: config dialog (shared), branches, regular pipeline

1. **Shared GUI first** (`gui/config_dialog.py`): form for every `Config` field (latency per opcode,
   station sizes per kind, cache size, block size, hit latency, miss penalty) with defaults filled in;
   on OK run `config.validate()` and show the errors instead of closing.
   *Test:* invalid cache size shows the error; valid input returns a Config.
2. **Predictor** (`core/branch.py`): 2-bit counter per branch index (states 0-3: strongly not taken,
   weakly not taken, weakly taken, strongly taken); `predict(index)`, `update(index, taken)`.
   *Test:* from weakly not taken, the outcome sequence T, T, N gives predictions N, T, T.
3. **Branch unit** (`BranchUnit(Component)`): B stations; `has_free`, `accept`, `on_cdb` for operands;
   execute like an integer station (compare src1 with src2, or with 0 for BEQZ/BNEZ);
   `can_execute(record)` = no unresolved branch older than `record`.
   *Test:* an instruction issued after an unresolved branch cannot start.
4. **Resolve and flush:** in `write_result` (the cycle after `exec_end`), compare the outcome with the
   prediction, `update` the predictor; if wrong: `engine.flush(record.issue_no)`,
   `registers.restore(checkpoint)`, `issue.redirect(correct_index)`; else `drop_checkpoint`. Free the station.
   *Test:* the brief's loop exit mispredicts once and flushes the wrongly issued instructions.
5. **Regular pipeline** (`core/pipeline.py`): `simulate_pipeline(program, config) -> table` producing per
   instruction the stage in each cycle (IF ID EX/A1../M1.. MEM WB, "Stall"), following Lecture 3.
   *Test:* reproduce the Lecture 3 slide 85 table (L.D, MUL.D, ADD.D, S.D, latencies 7 and 4).
6. **Panels:** `gui/panels/predictor_panel.py` (branch, state, prediction, outcome, flush log) and
   `gui/panels/pipeline_window.py` (stall table + total cycles Tomasulo vs pipeline).
