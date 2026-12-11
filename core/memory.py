# Byte-addressable main memory (one byte per address).
# Owner: Member 3

import math  # math.copysign keeps the sign when a too-big float becomes infinity
import struct  # struct turns numbers into bytes and back (IEEE 754 floats, two's complement ints)

from core.engine import Component  # Every part of the simulator inherits Component
from core.instruction import wrap_int  # Cuts an integer down to a fixed number of bits(32 or 64)

# How each memory opcode is stored in bytes: (struct format, is it a float?)
# It converts the DATA value the instruction moves, not the instruction itself (instructions are never in memory)
# e.g. S.D F2, 0(R1): the value in F2 becomes 8 bytes with struct.pack("<d", value), written at address R1 + 0
# e.g. LW R3, 4(R1) with R1 = 0: bytes 10 27 00 00 at addresses 4..7 are read with struct.unpack("<i", ...) -> R3 = 10000
# ENDIAN "<" = little-endian: the LEAST significant byte is at the lowest address (">" would be big-endian).
# i = 4-byte int signed, q = 8-byte int signed, f = 4-byte float, d = 8-byte float
ENDIAN = "<"  # The only place the byte order is chosen
VALUE_FORMAT = {
    "LW": (ENDIAN + "i", False), "SW": (ENDIAN + "i", False),  # Word: 4-byte signed integer
    "LD": (ENDIAN + "q", False), "SD": (ENDIAN + "q", False),  # Double word: 8-byte signed integer
    "L.S": (ENDIAN + "f", True), "S.S": (ENDIAN + "f", True),  # Single: 4-byte IEEE 754 float
    "L.D": (ENDIAN + "d", True), "S.D": (ENDIAN + "d", True),  # Double: 8-byte IEEE 754 float
}

# Required starting contents (TA clarification): 10 doubles, 8 bytes each, in addresses 0..79
# 4.00 at 0-7, 2.00 at 8-15, 3.00 at 16-23, ... 9.00 at 72-79
INITIAL_DOUBLES = [4.0, 2.0, 3.0, 6.0, 5.0, 10.0, 7.0, 8.0, 9.0, 9.0]

#_abl function name means private to this file bas mesh forced by pyhton
def _format_of(opcode):  # Looks up the format of an opcode in VALUE_FORMAT, with a clear error for non-memory opcodes(if not found fel table)
    if opcode not in VALUE_FORMAT:
        raise ValueError(f"{opcode} is not a load or store")
    return VALUE_FORMAT[opcode]#law memory opcode, return the struct format and whether it is a float

#get from component execute write etc (methods).engine calls them on every component evry cycle
class Memory(Component):  # Main memory: a row of boxes, one byte (0-255) per address
    def __init__(self, engine):#constructor
        super().__init__(engine)  # Component stores self.engine for us
        size = engine.config.memory_size  # How many bytes the user asked for (default 1024)
        self.data = bytearray(size)  # bytearray: a list of bytes, all starting at 0 value 0-255
        for i, value in enumerate(INITIAL_DOUBLES):  # i = 0, 1, 2, ... and value = 4.0, 2.0, 3.0, ...
            addr = i * 8  # Each double takes 8 bytes: value number i starts at address 8*i
            if addr + 8 <= size:  # Skip values that do not fit if the user chose a tiny memory
                self.store_value(addr, value, "S.D")  # Write its 8 IEEE 754 bytes (little-endian)
        for addr, value in engine.config.memory_preload.items():  # Bytes the user preloaded, address -> byte
            self.data[int(addr)] = int(value)  # int() in case they were typed as text in the GUI. data[addr] = value is a single byte, so 0-255

    @property #mehtod used liek a variable
    def size(self):  # Number of addresses (0 .. size-1)
        return len(self.data)#han call it memory.size

    def _check_range(self, addr, n):  # Stops with a clear error if bytes addr .. addr+n-1 do not all exist
        if addr < 0 or addr + n > self.size:  # Below 0, or the last byte is past the end
            raise ValueError(f"Address {addr}..{addr + n - 1} is outside memory (0..{self.size - 1})")
        
#bytearray can be changed da our mem bas bytes cant its a copy fa when we read mesh changed
    def read_bytes(self, addr, n):  # Returns the n (num of bytesto read) starting at addr, e.g. read_bytes(4, 4) -> boxes 4,5,6,7
        self._check_range(addr, n)  # Refuse addresses that do not exist
        return bytes(self.data[addr:addr + n])  # Slice the boxes men start and not including end; bytes() gives an unchangeable copy

    
#takes actual bytes(data) while store vslue takes num
    def write_bytes(self, addr, data):  # Puts the bytes of data into the boxes starting at addr
        self._check_range(addr, len(data))  # Every box written must exist. addr and num of bytes given
        self.data[addr:addr + len(data)] = bytes(data)  # Replace those boxes; bytes() also checks each is 0-255

    def value_to_bytes(self, value, opcode):  # Number -> bytes, e.g. (10000, "SW") -> 10 27 00 00
        fmt, is_float = _format_of(opcode)  # Which struct format to use.fmt like "<i" or "<d", is_float True for floats
        size = struct.calcsize(fmt)  # 4 or 8 bytes
        if is_float:
            value = float(value)  # An int typed by the user (e.g. 3) is stored as 3.0
            try:
                return struct.pack(fmt, value)  # IEEE 754 encoding, done by Python
            except OverflowError:  # Too big for 4 bytes (e.g. 1e300 with S.S)
                return struct.pack(fmt, math.copysign(math.inf, value))  # Store +inf or -inf instead of crashing
        value = wrap_int(int(value), size * 8)  # Keep only the low 32 or 64 bits, like real MIPS (SW stores the low word).*8byte to bit then wrap keeps lower 32
        return struct.pack(fmt, value)  # Two's complement, little-endian

    def bytes_to_value(self, data, opcode):  # Bytes -> number, e.g. (FF FF FF FF, "LW") -> -1
        fmt, _ = _format_of(opcode)  # Which struct format to use
        if len(data) != struct.calcsize(fmt):  # The caller must give exactly 4 or 8 bytes
            raise ValueError(f"{opcode} needs {struct.calcsize(fmt)} bytes, got {len(data)}")
        return struct.unpack(fmt, bytes(data))[0]  # unpack returns a tuple; [0] takes the single number
        # LW: "<i" is signed, so FF FF FF FF gives -1 (sign-extended: a Python int has no fixed width)

    def store_value(self, addr, value, opcode):  # Used by the memory window: put a typed number at addr
        self.write_bytes(addr, self.value_to_bytes(value, opcode))  # Translate to bytes, then write them

    def read_value(self, addr, opcode):  # Used by the memory window: the number stored at addr
        size = struct.calcsize(_format_of(opcode)[0])  # 4 or 8 bytes.0 to get the struct format gets awel item like >i, then calcsize to get the number of bytes
        return self.bytes_to_value(self.read_bytes(addr, size), opcode)  # Read the bytes, then translate

    def snapshot(self):  # What the memory window draws: every byte as a plain list of numbers
        return {"size": self.size,  # Number of addresses
                "bytes": list(self.data),  # Every byte, e.g. [64, 16, 0, ...]
                "doubles": [self.read_value(addr, "L.D") for addr in range(0, self.size - 7, 8)],  # Each 8-byte group as a double (0-7, 8-15, ...), so the window does not compute
                "longs": [self.read_value(addr, "LD") for addr in range(0, self.size - 7, 8)],  # Same 8-byte groups as 64-bit integers
                "words": [self.read_value(addr, "LW") for addr in range(0, self.size - 3, 4)]}  # Each 4-byte group (0-3, 4-7, ...) as a 32-bit integer
