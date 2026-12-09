# Reads a .txt MIPS program and turns each line into an Instruction; resolves labels.
# Owner: Member 1

import dataclasses  # dataclasses.replace builds a copy of a frozen Instruction with one field changed
import re  # Regular expressions to recognise labels, registers, immediates and offset(base)

from core.instruction import INT_REGISTER_OPS, Instruction, OpType, normalize_opcode  # Shared instruction model

LABEL_RE = re.compile(r"^([A-Z_][A-Z0-9_]*)\s*:(.*)$")  # "LOOP:" or "LOOP: L.D F0, 0(R1)"
REGISTER_RE = re.compile(r"^([RF])(\d+)$")  # "R1", "F12" (after uppercasing)
NUMBER_RE = re.compile(r"^#?\s*([+-]?)\s*(0X[0-9A-F]+|\d+)$")  # "#8", "8", "-8", "#0x10"
MEMORY_RE = re.compile(r"^(.*?)\s*\(\s*([A-Z0-9]+)\s*\)$")  # "0(R1)", "-8(R2)", "(R3)" (offset optional)

# Register file each memory opcode's data register must come from (LD/SD accept both, like Lecture 13 "LD F0, 10(R1)")
DATA_FILES = {"LW": "R", "SW": "R", "L.S": "F", "S.S": "F", "L.D": "F", "S.D": "F", "LD": "RF", "SD": "RF"}

# Expected operands per category, used in error messages
OPERAND_FORMS = {
    OpType.FP_ADD: "Fd, Fs, Ft", OpType.FP_MUL: "Fd, Fs, Ft", OpType.FP_DIV: "Fd, Fs, Ft",  # e.g. MUL.D F2, F0, F4
    OpType.INT_ALU: "Rd, Rs, #imm",  # e.g. ADDI R1, R1, #8
    OpType.LOAD: "reg, offset(Rbase)", OpType.STORE: "reg, offset(Rbase)",  # e.g. L.D F0, 0(R1)
}


def strip_comment(line):  # Removes a ";" or "//" comment (a "#" is NOT a comment: it marks immediates)
    for marker in (";", "//"):  # Both comment styles are accepted
        position = line.find(marker)  # -1 if this marker is not on the line
        if position != -1:
            line = line[:position]  # Keep only the text before the comment
    return line.strip()  # Remove leading/trailing spaces


def parse_register(text, line_no, allowed="RF"):  # "r1" -> "R1"; checks the number and the register file
    reg = text.strip().upper()  # Case-insensitive
    match = REGISTER_RE.match(reg)
    if not match or int(match.group(2)) > 31:  # Only R0-R31 and F0-F31 exist
        raise ValueError(f"Line {line_no}: bad register '{text.strip()}' (use R0-R31 or F0-F31)")
    if match.group(1) not in allowed:  # e.g. an F register where an integer register is needed
        kind = "an integer (R)" if allowed == "R" else "a floating-point (F)"  # Wording for the message
        raise ValueError(f"Line {line_no}: '{reg}' must be {kind} register")
    return f"{match.group(1)}{int(match.group(2))}"  # Normalised form: "R01" -> "R1"


def parse_number(text, line_no):  # "#8" -> 8, "-8" -> -8, "#0x10" -> 16
    match = NUMBER_RE.match(text.strip().upper())
    if not match:
        raise ValueError(f"Line {line_no}: bad number '{text.strip()}'")
    sign, digits = match.groups()  # e.g. ("-", "8")
    value = int(digits, 16) if digits.startswith("0X") else int(digits)  # Hex or decimal
    return -value if sign == "-" else value  # Apply the sign


def parse_memory_operand(text, line_no):  # "8(R1)" -> (8, "R1"): offset and base register
    match = MEMORY_RE.match(text.strip().upper())
    if not match:
        raise ValueError(f"Line {line_no}: bad memory operand '{text.strip()}' (use offset(Rbase), e.g. 0(R1))")
    offset_text, base_text = match.groups()  # e.g. ("8", "R1")
    offset = parse_number(offset_text, line_no) if offset_text else 0  # "(R1)" means offset 0
    base = parse_register(base_text, line_no, "R")  # The base address is always an integer register
    return offset, base


def check_count(opcode, operands, expected, form, line_no):  # Raises if the operand count is wrong
    if len(operands) != expected:
        raise ValueError(f"Line {line_no}: {opcode} needs {expected} operands ({form}), got {len(operands)}")


def parse_instruction(opcode, operands, line_no):  # Returns the Instruction fields for one line as a dict
    op_type = normalize_and_type(opcode, line_no)  # Category decides the operand format
    form = OPERAND_FORMS.get(op_type)  # Text shown in the operand count error
    if op_type in (OpType.FP_ADD, OpType.FP_MUL, OpType.FP_DIV):  # ADD.D Fd, Fs, Ft
        check_count(opcode, operands, 3, form, line_no)
        return {"dest": parse_register(operands[0], line_no, "F"),  # Result register
                "src1": parse_register(operands[1], line_no, "F"),  # First operand
                "src2": parse_register(operands[2], line_no, "F")}  # Second operand
    if opcode in INT_REGISTER_OPS:  # DSUB Rd, Rs, Rt (second operand is a register)
        check_count(opcode, operands, 3, "Rd, Rs, Rt", line_no)
        return {"dest": parse_register(operands[0], line_no, "R"),  # Result register
                "src1": parse_register(operands[1], line_no, "R"),  # First operand
                "src2": parse_register(operands[2], line_no, "R")}  # Second operand
    if op_type == OpType.INT_ALU:  # ADDI Rd, Rs, #imm
        check_count(opcode, operands, 3, form, line_no)
        return {"dest": parse_register(operands[0], line_no, "R"),  # Result register
                "src1": parse_register(operands[1], line_no, "R"),  # Register operand
                "immediate": parse_number(operands[2], line_no)}  # Constant operand
    if op_type in (OpType.LOAD, OpType.STORE):  # L.D F0, 0(R1) / S.D F2, 0(R1)
        check_count(opcode, operands, 2, form, line_no)
        data_reg = parse_register(operands[0], line_no, DATA_FILES[opcode])  # F for L.D/S.D, R for LW/SW
        offset, base = parse_memory_operand(operands[1], line_no)  # Address = offset + base
        if op_type == OpType.LOAD:
            return {"dest": data_reg, "src1": base, "immediate": offset}  # Load writes data_reg
        return {"src1": base, "src2": data_reg, "immediate": offset}  # Store reads data_reg (its value)
    # Branches: BEQ/BNE Rs, Rt, LABEL or BEQZ/BNEZ Rs, LABEL
    one_register = opcode in ("BEQZ", "BNEZ")  # These compare one register with 0
    expected = 2 if one_register else 3  # Registers + the label
    form = "Rs, LABEL" if one_register else "Rs, Rt, LABEL"
    check_count(opcode, operands, expected, form, line_no)
    label = operands[-1].strip().upper()  # The target label is always last
    if not re.match(r"^[A-Z_][A-Z0-9_]*$", label):  # A label is a name, not a number or register expression
        raise ValueError(f"Line {line_no}: bad branch target '{operands[-1].strip()}'")
    return {"src1": parse_register(operands[0], line_no, "R"),  # First compared register
            "src2": None if one_register else parse_register(operands[1], line_no, "R"),  # Second one (or 0)
            "target_label": label}  # Resolved to target_index in pass 2


def normalize_and_type(opcode, line_no):  # Returns the OpType of a known opcode, or raises
    if normalize_opcode(opcode) is None:  # Not in the shared OPCODES table
        raise ValueError(f"Line {line_no}: unknown opcode {opcode}")
    return Instruction(index=0, opcode=opcode).op_type  # Reuse the shared opcode -> category table


def parse_program(text):  # Main entry point: program text -> list of Instruction (index = position = PC)
    program = []  # Instructions in order
    labels = {}  # label name -> index of the instruction it marks
    pending = []  # Labels seen but not yet attached to an instruction (e.g. "LOOP:" on its own line)
    branch_lines = {}  # instruction index -> source line number (for undefined label errors)

    # Pass 1: read every line, build instructions, remember where labels are
    for line_no, raw_line in enumerate(text.splitlines(), start=1):  # Line numbers start at 1 like an editor
        line = strip_comment(raw_line)  # Drop comments and spaces
        while True:  # A line may start with one or more "LABEL:" prefixes
            match = LABEL_RE.match(line.upper())
            if not match:
                break
            name = match.group(1)  # e.g. "LOOP"
            if name in labels or name in pending:  # The same label twice would make branches ambiguous
                raise ValueError(f"Line {line_no}: label {name} is defined twice")
            pending.append(name)  # Attach it to the next instruction
            line = line[len(line) - len(match.group(2)):].strip()  # Rest of the line after "LABEL:" (original case)
        if not line:  # Blank, comment-only or label-only line
            continue
        parts = line.split(None, 1)  # Opcode, then everything else
        opcode = parts[0].upper()  # e.g. "l.d" -> "L.D"
        operands = [op for op in parts[1].split(",")] if len(parts) > 1 else []  # "F0, 0(R1)" -> ["F0", " 0(R1)"]
        if any(not op.strip() for op in operands):  # e.g. "ADD.D F0,,F2" or a trailing comma
            raise ValueError(f"Line {line_no}: empty operand in '{line}'")
        fields = parse_instruction(opcode, operands, line_no)  # dest/src1/src2/immediate/target_label
        index = len(program)  # This instruction's position (its PC)
        for name in pending:
            labels[name] = index  # Every waiting label points to this instruction
        program.append(Instruction(index=index, opcode=opcode, label=pending[0] if pending else None,
                                   raw=line, **fields))  # raw = the instruction as written (for the GUI)
        pending = []  # Labels are used up
        if fields.get("target_label"):
            branch_lines[index] = line_no  # Remember the line for pass 2 errors

    for name in pending:  # Labels after the last instruction point just past the end (branch there = exit)
        labels[name] = len(program)

    if not program:
        raise ValueError("The program has no instructions")

    # Pass 2: replace every branch's label by the index it jumps to (labels may come after the branch)
    for index, line_no in branch_lines.items():
        instruction = program[index]
        if instruction.target_label not in labels:
            raise ValueError(f"Line {line_no}: undefined label {instruction.target_label}")
        program[index] = dataclasses.replace(instruction, target_index=labels[instruction.target_label])  # Frozen: make a copy
    return program
