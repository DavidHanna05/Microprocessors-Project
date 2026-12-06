# Byte-addressable main memory (one byte per address).
# Owner: Member 3

import math  # math.copysign keeps the sign when a too-big float becomes infinity
import struct  # struct turns numbers into bytes and back (IEEE 754 floats, two's complement ints)

from core.engine import Component  # Every part of the simulator inherits Component
from core.instruction import wrap_int  # Cuts an integer down to a fixed number of bits

# How each memory opcode is stored: (struct format, is it a float?)
# ">" = big-endian (most significant byte first); i = 4-byte int, q = 8-byte int, f = 4-byte float, d = 8-byte float
VALUE_FORMAT = {
    "LW": (">i", False), "SW": (">i", False),  # Word: 4-byte signed integer
    "LD": (">q", False), "SD": (">q", False),  # Double word: 8-byte signed integer
    "L.S": (">f", True), "S.S": (">f", True),  # Single: 4-byte IEEE 754 float
    "L.D": (">d", True), "S.D": (">d", True),  # Double: 8-byte IEEE 754 float
}


def _format_of(opcode):  # Looks up the format of an opcode, with a clear error for non-memory opcodes
    if opcode not in VALUE_FORMAT:
        raise ValueError(f"{opcode} is not a load or store")
    return VALUE_FORMAT[opcode]


class Memory(Component):  # Main memory: a row of boxes, one byte (0-255) per address
    def __init__(self, engine):
        super().__init__(engine)  # Component stores self.engine for us
        size = engine.config.memory_size  # How many bytes the user asked for (default 1024)
        self.data = bytearray(size)  # bytearray: a list of bytes, all starting at 0
        for addr, value in engine.config.memory_preload.items():  # Bytes the user preloaded, address -> byte
            self.data[int(addr)] = int(value)  # int() in case they were typed as text in the GUI

    @property
    def size(self):  # Number of addresses (0 .. size-1)
        return len(self.data)

    def _check_range(self, addr, n):  # Stops with a clear error if bytes addr .. addr+n-1 do not all exist
        if addr < 0 or addr + n > self.size:  # Below 0, or the last byte is past the end
            raise ValueError(f"Address {addr}..{addr + n - 1} is outside memory (0..{self.size - 1})")

    def read_bytes(self, addr, n):  # Returns the n bytes starting at addr, e.g. read_bytes(4, 4) -> boxes 4,5,6,7
        self._check_range(addr, n)  # Refuse addresses that do not exist
        return bytes(self.data[addr:addr + n])  # Slice the boxes; bytes() gives an unchangeable copy
#takes actual bytes while store vslue takes num
    def write_bytes(self, addr, data):  # Puts the bytes of data into the boxes starting at addr
        self._check_range(addr, len(data))  # Every box written must exist
        self.data[addr:addr + len(data)] = bytes(data)  # Replace those boxes; bytes() also checks each is 0-255

    def value_to_bytes(self, value, opcode):  # Number -> bytes, e.g. (10000, "SW") -> 00 00 27 10
        fmt, is_float = _format_of(opcode)  # Which struct format to use
        size = struct.calcsize(fmt)  # 4 or 8 bytes
        if is_float:
            value = float(value)  # An int typed by the user (e.g. 3) is stored as 3.0
            try:
                return struct.pack(fmt, value)  # IEEE 754 encoding, done by Python
            except OverflowError:  # Too big for 4 bytes (e.g. 1e300 with S.S)
                return struct.pack(fmt, math.copysign(math.inf, value))  # Store +inf or -inf instead of crashing
        value = wrap_int(int(value), size * 8)  # Keep only the low 32 or 64 bits, like real MIPS (SW stores the low word)
        return struct.pack(fmt, value)  # Two's complement, big-endian

    def bytes_to_value(self, data, opcode):  # Bytes -> number, e.g. (FF FF FF FF, "LW") -> -1
        fmt, _ = _format_of(opcode)  # Which struct format to use
        if len(data) != struct.calcsize(fmt):  # The caller must give exactly 4 or 8 bytes
            raise ValueError(f"{opcode} needs {struct.calcsize(fmt)} bytes, got {len(data)}")
        return struct.unpack(fmt, bytes(data))[0]  # unpack returns a tuple; [0] takes the single number
        # LW: ">i" is signed, so FF FF FF FF gives -1 (sign-extended: a Python int has no fixed width)

    def store_value(self, addr, value, opcode):  # Used by the memory window: put a typed number at addr
        self.write_bytes(addr, self.value_to_bytes(value, opcode))  # Translate to bytes, then write them

    def read_value(self, addr, opcode):  # Used by the memory window: the number stored at addr
        size = struct.calcsize(_format_of(opcode)[0])  # 4 or 8 bytes
        return self.bytes_to_value(self.read_bytes(addr, size), opcode)  # Read the bytes, then translate

    def snapshot(self):  # What the memory window draws: every byte as a plain list of numbers
        return {"size": self.size, "bytes": list(self.data)}
