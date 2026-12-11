# Fully associative data cache: hits, misses, LRU replacement, write-through + write-allocate.
# Owner: Member 4
#
# Policy (team decision): WRITE-THROUGH + WRITE-ALLOCATE.
#   - Write-through: every store writes the cache AND memory at once, so memory is always up to date.
#     That is why there are no dirty bits and nothing is written back when a block is evicted.
#   - Write-allocate: if a store's block is not in the cache, the block is brought in first.
# Timing: an access has two halves, like real hardware:
#   begin_access()  when the load/store STARTS: counts hit/miss, gives the cache cycles, reserves the slot.
#                   On a miss the slot is only "filling": no data has arrived yet.
#   finish_access() in the LAST cache cycle: the block arrives from memory and the bytes are returned.
#   write()         the store's real write in its write-result cycle (not counted, no cycles).
#   access()        begin + finish at once (kept for old callers and simple tests).
# Misprediction: wrong-path loads/stores may EXECUTE (TA), so they can bring blocks in, evict others,
#   change LRU and the hit/miss counters. Every counted access with an owner (its issue_no) is written to
#   an undo log; flush(after_issue_no) undoes, newest first, what the younger (wrong-path) ones changed.
#   Memory never needs undoing: a wrong-path store is never allowed to write (load_store.write_result).

from core.engine import Component  # Every part of the simulator inherits Component


class Cache(Component):  # Fully associative: any block can go in any slot
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        config = engine.config  # Shortcut to the user's settings
        self.block_size = config.block_size  # Bytes per block
        self.hit_latency = config.cache_hit_latency  # Cycles for a hit
        self.miss_penalty = config.cache_miss_penalty  # Extra cycles on a miss
        self.slots = [  # One dict per cache slot; all start invalid (cache starts empty)
            {"valid": False, "block": None, "data": bytearray(self.block_size), "last_used": 0,
             "filling": False, "owner": None,  # filling: reserved by a miss, data not arrived; owner: its issue_no
             "changed_by": None}  # Id of the last change to this slot (so an undo never erases a later change)
            for _ in range(config.num_cache_blocks)  # cache_size // block_size slots
        ]
        self.hits = 0  # Counted hits so far
        self.misses = 0  # Counted misses so far
        self.use_counter = 0  # Grows on every counted block access; used for LRU (two accesses can share a cycle)
        self.last_results = []  # Results of the most recent access(), shown by the panel
        self.undo_log = []  # One entry per slot change made by an access with an owner (see flush)
        self.next_change_id = 1  # Id given to the next slot change

    # ---------- private helpers ----------

    def _memory(self):  # Memory is looked up when needed (it may be registered after the cache is built)
        return self.engine.get("memory")

    def _find(self, block):  # Slot holding this block, or None on a miss
        for slot in self.slots:  # Fully associative: search every slot
            if slot["valid"] and slot["block"] == block:  # Valid slot with the right tag
                return slot
        return None  # Not in the cache

    def _choose_victim(self):  # Slot to fill: an empty one first, otherwise the least recently used
        for slot in self.slots:  # Prefer a slot that holds nothing yet
            if not slot["valid"]:
                return slot
        return min(self.slots, key=lambda s: s["last_used"])  # LRU: smallest last_used was used longest ago

    def _reserve(self, block, owner=None, slot=None):  # Miss: picks a slot for the block; its data comes later
        if slot is None:  # Caller did not choose the slot already
            slot = self._choose_victim()  # Where the block goes (no write-back needed: write-through)
        self._mark_changed(slot)  # A later undo of an older change must not erase this one
        slot["valid"] = True  # The slot now belongs to this block (a later lookup finds it)
        slot["block"] = block  # Tag = block number
        slot["filling"] = True  # But its bytes have not arrived from memory yet
        slot["owner"] = owner  # issue_no of the load/store that missed (used by flush)
        return slot

    def _mark_changed(self, slot):  # Gives this change a new id and stamps the slot with it; returns the id
        change_id = self.next_change_id  # New unique id
        self.next_change_id += 1
        slot["changed_by"] = change_id  # The slot now shows this change last
        return change_id

    def _save_for_undo(self, slot, owner, kind):  # Before a counted change: remember how the slot looked
        if owner is None:  # No issue_no (e.g. regular pipeline): nothing can flush it, nothing to remember
            return None
        entry = {"owner": owner, "kind": kind, "slot": self.slots.index(slot),  # Who, hit/miss, which slot
                 "before": {key: slot[key] for key in ("valid", "block", "filling", "owner", "last_used", "changed_by")}}
        self.undo_log.append(entry)  # Newest last
        return entry

    def _fill(self, slot):  # The block arrives: copy its bytes from memory into the slot
        memory = self._memory()  # Main memory component
        start = slot["block"] * self.block_size  # First address of the block
        n = min(self.block_size, max(memory.size - start, 0))  # Bytes that really exist (memory may end mid-block)
        data = memory.read_bytes(start, n) if n > 0 else b""  # Copy them from memory
        slot["data"] = bytearray(data) + bytearray(self.block_size - n)  # Pad the missing tail with zeros
        slot["filling"] = False  # Data is here now
        slot["owner"] = None

    def _load_block(self, block):  # Reserve + fill at once (silent reloads); returns the slot
        slot = self._reserve(block)
        self._fill(slot)
        return slot

    def _ensure_filled(self, addr, size):  # Every block of the range is cached with its data (not counted)
        for block in self._blocks_touched(addr, size):
            slot = self._find(block)  # Reserved earlier by begin_access?
            if slot is None:  # Evicted in the meantime (tiny cache): bring it back silently
                self._load_block(block)
            elif slot["filling"]:  # Its miss is over now: the data arrives
                self._fill(slot)

    def _blocks_touched(self, addr, size):  # Block numbers an access covers, e.g. (12, 8) with bs 16 -> 0, 1
        bs = self.block_size  # Shortcut
        return range(addr // bs, (addr + size - 1) // bs + 1)  # From the first byte's block to the last byte's block

    def _check_range(self, addr, size):  # Lets memory raise its own clear ValueError for bad addresses
        self._memory()._check_range(addr, size)  # Same message as a direct memory access

    # ---------- public interface ----------

    def access(self, addr, size, is_write=False, data=None):  # begin + finish at once -> (bytes, cycles, results)
        if is_write:  # Old-style store call: do the real write, no time counted
            self.write(addr, data)  # Stores should call write() directly
            return None, 0, []
        cycles, results = self.begin_access(addr, size)  # Count and time it
        return self.finish_access(addr, size), cycles, results  # Data at once

    def begin_access(self, addr, size, owner=None, booked_is_hit=False):  # Start of a load/store -> (cycles, results)
        # booked_is_hit: regular pipeline only. It times an access in ID, but memory is used in program order, so a
        # block booked by an older miss has always arrived before this access reaches MEM: it is a hit there.
        self._check_range(addr, size)  # Out-of-range address -> ValueError before anything changes
        cycles = 0  # Cache time for this access
        results = []  # (block, "hit"/"miss") for each block touched
        for block in self._blocks_touched(addr, size):  # One or two blocks
            slot = self._find(block)  # Is the block already cached (or on its way)?
            if slot is not None and (not slot["filling"] or booked_is_hit):  # Hit: block in the cache (or will be)
                entry = self._save_for_undo(slot, owner, "hit")  # Its LRU time changes: remember the old one
                cycles += self.hit_latency  # Only the hit latency
                self.hits += 1  # Count it
                self._mark_changed(slot)  # Stamp the change
                results.append((block, "hit"))
            elif slot is not None:  # An earlier miss booked this block but its data has not arrived yet:
                entry = self._save_for_undo(slot, owner, "miss")  # the block is NOT in the cache, so this is a
                cycles += self.hit_latency + self.miss_penalty  # miss too: hit latency + miss penalty
                self.misses += 1  # Count it
                self._mark_changed(slot)  # Same slot, still filling (no second slot for the same block)
                results.append((block, "miss"))
            else:  # Miss
                slot = self._choose_victim()  # Slot that will hold the block (empty, or LRU)
                entry = self._save_for_undo(slot, owner, "miss")  # Remember the block it held (may be evicted)
                cycles += self.hit_latency + self.miss_penalty  # Hit latency + miss penalty (clarification 10)
                self.misses += 1  # Count it
                self._reserve(block, owner, slot)  # Reserve it (evicts the old block); data arrives later
                results.append((block, "miss"))
            if entry is not None:  # Remember which change id this entry stands for
                entry["change_id"] = slot["changed_by"]
            self.use_counter += 1  # One more counted use
            slot["last_used"] = self.use_counter  # This slot is now the most recently used
        self.last_results = results  # Remember for the panel
        return cycles, results

    def finish_access(self, addr, size):  # Last cache cycle of a load/store: the block arrives -> the bytes
        self._check_range(addr, size)  # Same range check as begin_access
        self._ensure_filled(addr, size)  # Missed blocks get their data now (not counted again)
        return self._read_cached(addr, size)  # The requested bytes, from the cache

    def write(self, addr, data):  # A store's real write (write-result cycle): cache + memory, not counted
        data = bytes(data)  # Accept bytes, bytearray or a list of ints
        self._check_range(addr, len(data))  # Out-of-range address -> ValueError before anything changes
        self._ensure_filled(addr, len(data))  # Write-allocate: every block cached with its data (not counted)
        bs = self.block_size  # Shortcut
        for i, byte in enumerate(data):  # Put each byte into its cached block
            a = addr + i  # Address of this byte
            self._find(a // bs)["data"][a % bs] = byte  # Block a // bs, offset a % bs
        self._memory().write_bytes(addr, data)  # Write-through: memory changes in the same cycle

    def _read_cached(self, addr, size):  # The size bytes starting at addr, taken from cached slots
        bs = self.block_size  # Shortcut
        return bytes(self._find(a // bs)["data"][a % bs] for a in range(addr, addr + size))  # Byte by byte

    def snapshot(self):  # Plain values only, for the cache panel
        bs = self.block_size  # Shortcut
        return {
            "block_size": bs,  # Bytes per block
            "num_slots": len(self.slots),  # How many slots
            "hits": self.hits,  # Counted hits
            "misses": self.misses,  # Counted misses
            "last_results": [[block, kind] for block, kind in self.last_results],  # Most recent access
            "slots": [
                {
                    "slot": i,  # Slot number
                    "valid": slot["valid"],  # Holds (or is waiting for) a block?
                    "filling": slot["filling"],  # Miss in progress: the block's data has not arrived yet
                    "block": slot["block"],  # Block number (tag) or None
                    "start": slot["block"] * bs if slot["valid"] else None,  # First address in the block
                    "end": slot["block"] * bs + bs - 1 if slot["valid"] else None,  # Last address in the block
                    "bytes": list(slot["data"]),  # Block contents as ints
                    "last_used": slot["last_used"],  # LRU counter value
                }
                for i, slot in enumerate(self.slots)  # Every slot, in order
            ],
        }

    def flush(self, after_issue_no):  # Misprediction: undo what wrong-path loads/stores did to the cache
        keep = []  # Log entries that stay (older instructions: a later flush of an older branch may need them)
        undo = []  # Entries of wrong-path accesses, undone below
        for entry in self.undo_log:
            (undo if entry["owner"] > after_issue_no else keep).append(entry)
        for entry in reversed(undo):  # Newest change first, so each slot goes back step by step
            if entry["kind"] == "hit":  # Take the access back out of the counters
                self.hits -= 1
            else:
                self.misses -= 1
            slot = self.slots[entry["slot"]]
            if slot["changed_by"] != entry["change_id"]:  # An older (right-path) access changed it since:
                continue  # keep that newer, correct state
            slot.update(entry["before"])  # Block, LRU time, filling state as before the wrong-path access
            if slot["valid"] and not slot["filling"]:  # An evicted block comes back:
                self._fill(slot)  # its bytes are read again from memory (memory is always up to date)
        self.undo_log = keep  # Wrong-path entries are gone

    def is_idle(self):  # The cache never holds unfinished work
        return True
