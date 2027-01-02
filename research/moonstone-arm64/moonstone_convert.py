#!/usr/bin/env python3
"""Strict 32-bit arithmetic source IR converter; never executes supplied code."""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from moonstone_lab import ElfError, require, run_command

REGS = {"arm64": ("w0", "w1", "w2", "w3"),
        "arm32": ("r0", "r1", "r2", "r3"),
        "x86_64": ("eax", "ecx", "edx", "r8d")}
TARGETS = (*REGS, "c")
MASK = 0xffffffff
MAX_SOURCE = 16 * 1024
MAX_OPS = 256


@dataclass(frozen=True)
class Operand:
    kind: str
    value: int


@dataclass(frozen=True)
class Instruction:
    op: str
    dest: int
    left: Operand
    right: Operand | None = None


def immediate(token, isa, op):
    prefix = "" if isa == "x86_64" else "#"
    require(token.startswith(prefix), "expected immediate")
    number = token[len(prefix):]
    require(re.fullmatch(r"(?:[0-9]{1,10}|0[xX][0-9a-fA-F]{1,8})", number) is not None,
            "invalid immediate")
    value = int(number, 16 if number.lower().startswith("0x") else 10)
    limit = (MASK if isa == "x86_64" else 255 if isa == "arm32" else
             65535 if op == "mov" else 4095)
    require(value <= limit, "immediate exceeds conservative target encoding")
    return Operand("imm", value)


def parse(source: str, isa: str):
    require(isa in REGS, "unsupported source ISA")
    require(len(source.encode("utf-8")) <= MAX_SOURCE, "source exceeds byte limit")
    registers = REGS[isa]
    initialized = set()
    code = []
    returned = False
    for line_number, raw in enumerate(source.splitlines(), 1):
        line = raw.strip().lower()
        if not line:
            continue
        try:
            require(not returned, "instruction after return")
            if line == ("bx lr" if isa == "arm32" else "ret"):
                require(0 in initialized, "return register not initialized")
                returned = True
                continue
            match = re.fullmatch(r"(mov|add|sub)\s+(.+)", line)
            require(match is not None, "unsupported instruction or directive")
            op, operands = match.groups()
            parts = [p.strip() for p in operands.split(",")]
            require(len(parts) == (2 if op == "mov" or isa == "x86_64" else 3), "wrong operand count")
            require(parts[0] in registers, "unsupported destination register")
            dst = registers.index(parts[0])
            def operand(token, reg_only=False):
                if token in registers:
                    r = registers.index(token)
                    require(r in initialized, "read before register initialization")
                    return Operand("reg", r)
                require(not reg_only, "first arithmetic operand must be a register")
                return immediate(token, isa, op)
            if op == "mov":
                row = Instruction(op, dst, operand(parts[1]))
            elif isa == "x86_64":
                row = Instruction(op, dst, operand(parts[0], True), operand(parts[1]))
            else:
                row = Instruction(op, dst, operand(parts[1], True), operand(parts[2]))
            code.append(row)
            initialized.add(dst)
            require(len(code) <= MAX_OPS, "instruction limit exceeded")
        except ElfError as exc:
            raise ElfError(f"line {line_number}: {exc}") from exc
    require(returned, "missing return")
    return tuple(code)


def recheck(code):
    require(0 < len(code) <= MAX_OPS, "invalid IR length")
    seen = set()
    for item in code:
        require(isinstance(item, Instruction) and item.op in ("mov", "add", "sub") and
                type(item.dest) is int and 0 <= item.dest < 4, "invalid IR instruction")
        require((item.right is None) == (item.op == "mov"), "invalid IR operand count")
        require(item.op == "mov" or item.left.kind == "reg", "invalid arithmetic left operand")
        for operand in (item.left, item.right):
            if operand is None:
                continue
            require(isinstance(operand, Operand) and type(operand.value) is int, "invalid IR operand")
            require((operand.kind == "reg" and operand.value in seen) or
                    (operand.kind == "imm" and 0 <= operand.value <= MASK), "invalid or uninitialized IR operand")
        seen.add(item.dest)
    require(0 in seen, "missing result register")


def evaluate(code):
    recheck(code)
    values = [0] * 4
    def get(operand):
        return values[operand.value] if operand.kind == "reg" else operand.value
    for item in code:
        left = get(item.left)
        if item.op != "mov":
            right = get(item.right)
            left = left + right if item.op == "add" else left - right
        values[item.dest] = left & MASK
    return values[0]


def emit_body(code, target):
    recheck(code)
    require(target in TARGETS, "unsupported target")
    lines = []
    def fmt(operand, op):
        if target == "c":
            return f"v{operand.value}" if operand.kind == "reg" else f"UINT32_C({operand.value})"
        if operand.kind == "reg":
            return REGS[target][operand.value]
        token = ("" if target == "x86_64" else "#") + str(operand.value)
        immediate(token, target, op)
        return token
    for row in code:
        dst = f"v{row.dest}" if target == "c" else REGS[target][row.dest]
        left = fmt(row.left, row.op)
        right = fmt(row.right, row.op) if row.right else None
        if target == "c":
            expression = left if right is None else f"{left} {'+' if row.op == 'add' else '-'} {right}"
            lines.append(f"    {dst} = (uint32_t)({expression});")
        elif row.op == "mov":
            lines.append(f"    mov {dst}, {left}")
        elif target == "x86_64":
            # Scratch EDI is outside the IR register set and caller-saved.
            # This preserves overlapping/aliased source and destination operands.
            # Emit unsigned arithmetic modulo 2^32.
            if dst == left:
                lines.append(f"    {row.op} {dst}, {right}")
            else:
                lines.extend([f"    mov edi, {left}", f"    {row.op} edi, {right}", f"    mov {dst}, edi"])
        else:
            lines.append(f"    {row.op} {dst}, {left}, {right}")
    return "\n".join(lines) + "\n"


def emit(code, target):
    body = emit_body(code, target)
    if target == "c":
        # Only declare registers actually assigned, keeping -Werror builds clean.
        used = sorted({i.dest for i in code})
        decl = "".join(f"    uint32_t v{r};\n" for r in used)
        # Some IR writes may not feed the result; explicitly mark those registers.
        return "#include <stdint.h>\nuint32_t moonstone_converted(void) {\n" + decl + body + \
            "".join(f"    (void)v{r};\n" for r in used if r != 0) + "    return v0;\n}\n"
    pre = ".intel_syntax noprefix\n" if target == "x86_64" else ".syntax unified\n.arm\n.arch armv7-a\n" if target == "arm32" else ""
    end = "    bx lr\n" if target == "arm32" else "    ret\n"
    # GNU assembler type syntax differs between ARM32 and the others.
    typ = "%function" if target == "arm32" else "@function" if target == "x86_64" else "%function"
    return pre + f".text\n.global moonstone_converted\n.type moonstone_converted, {typ}\nmoonstone_converted:\n" + body + end + \
        ".size moonstone_converted, .-moonstone_converted\n" + \
        ('.section .note.GNU-stack,"",@progbits\n' if target == "x86_64" else "")


def read_source(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_SOURCE, "invalid source file")
        data = stream.read(MAX_SOURCE+1)
        after = os.fstat(stream.fileno())
        require(len(data) <= MAX_SOURCE and (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "source changed or too large")
        return data.decode("utf-8")


def digest(data):
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def convert(source, origin, target, out):
    code = parse(source, origin)
    generated = emit(code, target)
    out.mkdir(parents=True, exist_ok=False)
    filename = "converted.c" if target == "c" else "converted.S"
    (out/filename).write_text(generated, encoding="utf-8")
    report = {"source_isa": origin, "target": target, "source_sha256": digest(source),
              "output_sha256": digest(generated), "output": filename, "instructions": len(code),
              "reference_result": evaluate(code), "status": "generated_unqualified",
              "original_untouched": True, "executed": False}
    (out/"conversion.json").write_text(json.dumps(report, indent=2)+"\n")
    return report


FIXTURES = (
    ("arm64", "mov w0, #65535\nmov w1, #4\nadd w1, w0, w1\nsub w0, w1, #9\nret", 65530),
    ("arm64", "mov w1, #0\nsub w0, w1, #1\nret", MASK),
    ("arm64", "mov w0, #5\nmov w1, #12\nsub w1, w0, w1\nmov w0, w1\nret", MASK-6),
    ("arm32", "mov r1, #3\nmov r0, #0\nsub r0, r0, r1\nadd r0, r0, #2\nbx lr", MASK),
    ("x86_64", "mov eax, 4294967295\nadd eax, 2\nret", 1),
    ("x86_64", "mov ecx, 17\nmov eax, ecx\nsub eax, 1\nret", 16),
)
HARNESS = '#include <stdint.h>\n#include <inttypes.h>\n#include <stdio.h>\nuint32_t moonstone_converted(void);\nint main(void) { printf("%" PRIu32 "\\n", moonstone_converted()); return 0; }\n'


def qualify_native(out, cc="cc"):
    """Build and run only checked-in synthetic fixtures, not CLI conversion input."""
    require(platform.machine() in ("x86_64", "AMD64"), "native qualification requires x86-64")
    compiler = shutil.which(cc)
    require(compiler is not None, "C compiler missing")
    out.mkdir(parents=True, exist_ok=False)
    results = []
    for idx, (origin, source, expected) in enumerate(FIXTURES):
        code = parse(source, origin)
        require(evaluate(code) == expected, "reference fixture mismatch")
        for target in ("x86_64", "c"):
            case = out/f"{idx}-{target}"
            report = convert(source, origin, target, case)
            (case/"harness.c").write_text(HARNESS)
            build = run_command([compiler, "-std=c11", "-Wall", "-Wextra", "-Werror", "-O2",
                                 "harness.c", report["output"], "-o", "fixture"], case)
            run = run_command([str((case/"fixture").resolve())], case) if build["exit_code"] == 0 else None
            passed = bool(run and run["exit_code"] == 0 and run["stdout"].strip() == str(expected))
            results.append({"case": idx, "origin": origin, "target": target, "expected": expected,
                            "passed": passed, "build": build, "run": run, "conversion": report})
    (out/"qualification.json").write_text(json.dumps({"cases": results,
        "passed": sum(r["passed"] for r in results), "failed": sum(not r["passed"] for r in results),
        "synthetic_only": True, "android_compatible": False}, indent=2)+"\n")
    print(f"{sum(r['passed'] for r in results)}/{len(results)} native rebuilds passed")
    return int(not all(r["passed"] for r in results))


CROSS = {
    "arm64": ("aarch64-linux-gnu", "qemu-aarch64", """
.text
.global _start
_start:
    bl moonstone_converted
    sub sp, sp, #16
    str w0, [sp]
    mov x0, #1
    mov x1, sp
    mov x2, #4
    mov x8, #64
    svc #0
    mov x0, #0
    mov x8, #93
    svc #0
"""),
    "arm32": ("armv7-linux-gnueabi", "qemu-arm", """
.syntax unified
.arm
.arch armv7-a
.text
.global _start
_start:
    bl moonstone_converted
    sub sp, sp, #8
    str r0, [sp]
    mov r0, #1
    mov r1, sp
    mov r2, #4
    mov r7, #4
    svc #0
    mov r0, #0
    mov r7, #1
    svc #0
"""),
}


def qualify_cross(out):
    """Cross-build generated ARM assembly and compare full u32 results via QEMU."""
    compiler = shutil.which("clang-21")
    linker = shutil.which("ld.lld-21") or shutil.which("ld.lld")
    require(compiler and linker, "clang-21 and lld-21 required")
    commands = {isa: shutil.which(tool) for isa, (_, tool, _) in CROSS.items()}
    require(all(commands.values()), "qemu-arm and qemu-aarch64 required")
    out.mkdir(parents=True, exist_ok=False)
    results = []
    # Cases with immediates within the conservative encoding limits for both
    # targets. Refused conversions are separately asserted in the unit tests.
    for idx in (1, 2, 3, 5):
        origin, source, expected = FIXTURES[idx]
        for target, (triple, _, harness) in CROSS.items():
            case = out/f"{idx}-{target}"
            report = convert(source, origin, target, case)
            (case/"start.S").write_text(harness)
            build = run_command([compiler, "--target="+triple, "--ld-path="+linker,
                                  "-nostdlib", "-static", "-Wl,-e,_start", "start.S",
                                  report["output"], "-o", "fixture"], case)
            receipt = None
            if build["exit_code"] == 0:
                proc = subprocess.run([commands[target], str((case/"fixture").resolve())],
                                      cwd=case, capture_output=True, timeout=20)
                receipt = {"exit_code": proc.returncode, "stdout_hex": proc.stdout.hex(),
                           "stderr": proc.stderr.decode("utf-8", "replace")}
            passed = bool(receipt and receipt["exit_code"] == 0 and
                          receipt["stdout_hex"] == expected.to_bytes(4,"little").hex())
            results.append({"case": idx, "origin": origin, "target": target, "expected": expected,
                            "passed": passed, "build": build, "run": receipt, "conversion": report})
    (out/"qualification.json").write_text(json.dumps({"cases": results,
        "passed": sum(r["passed"] for r in results), "failed": sum(not r["passed"] for r in results),
        "synthetic_only": True, "android_compatible": False}, indent=2)+"\n")
    print(f"{sum(r['passed'] for r in results)}/{len(results)} cross rebuilds passed")
    return int(not all(r["passed"] for r in results))


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    sub = ap.add_subparsers(dest="command", required=True)
    p = sub.add_parser("convert")
    p.add_argument("--from", dest="origin", choices=REGS, required=True)
    p.add_argument("--to", dest="target", choices=TARGETS, required=True)
    p.add_argument("--source", type=Path, required=True)
    p.add_argument("--out", type=Path, required=True)
    q = sub.add_parser("qualify")
    q.add_argument("--out", type=Path, required=True)
    q.add_argument("--cross-out", type=Path)
    args = ap.parse_args()
    try:
        if args.command == "convert":
            print(json.dumps(convert(read_source(args.source), args.origin, args.target, args.out), indent=2))
            return 0
        result = qualify_native(args.out.resolve())
        if args.cross_out is not None:
            result |= qualify_cross(args.cross_out.resolve())
        return result
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
