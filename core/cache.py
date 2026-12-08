# Fully associative data cache: hits, misses, LRU replacement, write-through + write-allocate.
# Owner: Member 4
#
# Policy (team decision): WRITE-THROUGH + WRITE-ALLOCATE.
#   - Write-through: every store writes the cache AND memory at once, so memory is always up to date.
#     That is why there are no dirty bits and nothing is written back when a block is evicted.
#   - Write-allocate: if a store's block is not in the cache, the block is brought in first.
# Timing: access() is the counted, timed access a load/store makes when it STARTS executing.
#         write() is the store's real write in its write-result cycle (not counted, no cycles).

from core.engine import Component  # Every part of the simulator inherits Component


class Cache(Component):  # Fully associative: any block can go in any slot
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        config = engine.config  # Shortcut to the user's settings
        self.block_size = config.block_size  # Bytes per block
        self.hit_latency = config.cache_hit_latency  # Cycles for a hit
        self.miss_penalty = config.cache_miss_penalty  # Extra cycles on a miss
        self.slots = [  # One dict per cache slot; all start invalid (cache starts empty)
            {"valid": False, "block": None, "data": bytearray(self.block_size), "last_used": 0}
            for _ in range(config.num_cache_blocks)  # cache_size // block_size slots
        ]
        self.hits = 0  # Counted hits so far
        self.misses = 0  # Counted misses so far
        self.use_counter = 0  # Grows on every counted block access; used for LRU (two accesses can share a cycle)
        self.last_results = []  # Results of the most recent access(), shown by the panel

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

    def _load_block(self, block):  # Brings one block from memory into a slot; returns that slot
        slot = self._choose_victim()  # Where the block goes (no write-back needed: write-through)
        memory = self._memory()  # Main memory component
        start = block * self.block_size  # First address of the block
        n = min(self.block_size, max(memory.size - start, 0))  # Bytes that really exist (memory may end mid-block)
        data = memory.read_bytes(start, n) if n > 0 else b""  # Copy them from memory
        slot["data"] = bytearray(data) + bytearray(self.block_size - n)  # Pad the missing tail with zeros
        slot["valid"] = True  # The slot now holds real data
        slot["block"] = block  # Tag = block number
        return slot

    def _blocks_touched(self, addr, size):  # Block numbers an access covers, e.g. (12, 8) with bs 16 -> 0, 1
        bs = self.block_size  # Shortcut
        return range(addr // bs, (addr + size - 1) // bs + 1)  # From the first byte's block to the last byte's block

    def _check_range(self, addr, size):  # Lets memory raise its own clear ValueError for bad addresses
        self._memory()._check_range(addr, size)  # Same message as a direct memory access

    # ---------- public interface ----------

    def access(self, addr, size, is_write=False, data=None):  # Counted, timed access -> (bytes, cycles, results)
        if is_write:  # Old-style store call: do the real write, no time counted
            self.write(addr, data)  # Stores should call write() directly
            return None, 0, []
        self._check_range(addr, size)  # Out-of-range address -> ValueError before anything changes
        cycles = 0  # Cache time for this access
        results = []  # (block, "hit"/"miss") for each block touched
        for block in self._blocks_touched(addr, size):  # One or two blocks
            slot = self._find(block)  # Is the block already cached?
            if slot is not None:  # Hit
                cycles += self.hit_latency  # Only the hit latency
                self.hits += 1  # Count it
                results.append((block, "hit"))
            else:  # Miss
                cycles += self.hit_latency + self.miss_penalty  # Hit latency + miss penalty (clarification 10)
                self.misses += 1  # Count it
                slot = self._load_block(block)  # Fetch the block from memory (evicts LRU if full)
                results.append((block, "miss"))
            self.use_counter += 1  # One more counted use
            slot["last_used"] = self.use_counter  # This slot is now the most recently used
        data_out = self._read_cached(addr, size)  # Collect the requested bytes from the cached blocks
        self.last_results = results  # Remember for the panel
        return data_out, cycles, results

    def write(self, addr, data):  # A store's real write (write-result cycle): cache + memory, not counted
        data = bytes(data)  # Accept bytes, bytearray or a list of ints
        self._check_range(addr, len(data))  # Out-of-range address -> ValueError before anything changes
        for block in self._blocks_touched(addr, len(data)):  # Write-allocate: make sure every block is cached
            if self._find(block) is None:  # Evicted since the store started (or never loaded)
                self._load_block(block)  # Bring it back silently (no hit/miss counted, LRU unchanged)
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
                    "valid": slot["valid"],  # Holds a block?
                    "block": slot["block"],  # Block number (tag) or None
                    "start": slot["block"] * bs if slot["valid"] else None,  # First address in the block
                    "end": slot["block"] * bs + bs - 1 if slot["valid"] else None,  # Last address in the block
                    "bytes": list(slot["data"]),  # Block contents as ints
                    "last_used": slot["last_used"],  # LRU counter value
                }
                for i, slot in enumerate(self.slots)  # Every slot, in order
            ],
        }

    def flush(self, after_issue_no):  # A branch flush does not undo cache contents
        pass

    def is_idle(self):  # The cache never holds unfinished work
        return True
