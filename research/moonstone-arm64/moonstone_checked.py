#!/usr/bin/env python3
"""Compare fixed checked-memory native handoff receipts with QEMU/Linux and the reference service.

No arbitrary ELF execution or external instruction input. The native Rust tests
compile only built-in GPR fixtures, stop before SVC, read from the same checked
memory domain, and resume at the fixed next instruction. The existing separate
Alpha007 suite covers actual native SVC traps.
"""
from __future__ import annotations

import argparse
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from moonstone_lab import (BASE, ENTRY, OFFSET, ELF64, PH64, ELF_MAGIC,
                           EM_AARCH64, PT_LOAD, ElfError, require, run_command,
                           sha, words, movz)
from moonstone_process import Process, MASK64

NATIVE_PC = 0x1000
NATIVE_DATA = 0x4000
DATA = ENTRY + (NATIVE_DATA - NATIVE_PC)
SVC = 0xD4000001
BRANCH_NEXT = 0x14000001
NOP = 0xD503201F
BYTE = 65
MARKER = "MOONSTONE_CHECKED "
MAX_LOG = 4 * 1024**2
CASES = {
    "write": (movz(0, 1), NOP, 1, 66, [BYTE]),
    "ebadf": (0x92800000, NOP, -9, 56, []),
    "efault": (movz(0, 1), movz(1, 0), -14, 51, []),
}


def fixture(name):
    require(name in CASES, "unknown fixed fixture")
    fd_word, pointer_word, _, _, _ = CASES[name]
    # ADR X1, +0x3000, MOV X3,#65, STR X3,[X1], LDR X4,[X1].
    adr = 0x10000000 | ((NATIVE_DATA - NATIVE_PC) >> 2) << 5 | 1
    first = words([adr, movz(3, BYTE), 0xF9000023, 0xF9400024, fd_word,
                   pointer_word, movz(2, 1), movz(8, 64), BRANCH_NEXT])
    second = words([0x8B040000, movz(8, 93), BRANCH_NEXT])
    source = first + words([SVC]) + second + words([SVC])
    return first, second, source


def fixture_elf(name):
    _, _, source = fixture(name)
    ident = ELF_MAGIC + bytes([2, 1, 1, 0]) + bytes(8)
    data_page = DATA & -4096
    data_bytes = (DATA - data_page) + 128
    data_offset = 4096
    text_size = OFFSET + len(source)
    header = ELF64.pack(ident, 2, EM_AARCH64, 1, ENTRY, ELF64.size, 0, 0,
                        ELF64.size, PH64.size, 2, 0, 0, 0)
    text = PH64.pack(PT_LOAD, 5, 0, BASE, BASE, text_size, text_size, 4096)
    data = PH64.pack(PT_LOAD, 6, data_offset, data_page, data_page,
                     data_bytes, data_bytes, 4096)
    return (((header + text + data).ljust(OFFSET, b"\0") + source)
            .ljust(data_offset, b"\0") + bytes(data_bytes))


def parse_receipts(log):
    require(len(log.encode("utf-8")) <= MAX_LOG, "native log exceeds limit")
    rows = {}
    for line in log.splitlines():
        if MARKER not in line:
            continue
        row = json.loads(line.split(MARKER, 1)[1])
        require(isinstance(row, dict) and row.get("name") in CASES, "unexpected native receipt")
        name = row["name"]
        require(name not in rows, "duplicate native receipt")
        rows[name] = row
    require(set(rows) == set(CASES), "missing checked-memory receipts")
    return rows


def block_identity(block, entry, source):
    # GuestAddress is serialized by Rust's newtype representation as an integer.
    require(isinstance(block, dict) and block.get("entry") == entry and
            block.get("address_space") == 7, "wrong native block address identity")
    require(block.get("source_sha256") == sha(source), "wrong native block source digest")
    for key in ("native_sha256", "compiler_source_sha256"):
        digest = block.get(key)
        require(isinstance(digest, str) and len(digest) == 64 and
                all(c in "0123456789abcdef" for c in digest), "invalid native digest")
    require(type(block.get("native_bytes")) is int and block["native_bytes"] > 0,
            "no native block bytes")
    require(isinstance(block.get("abi"), str) and bool(block["abi"]) and
            block.get("target") is not None, "missing native profile identity")
    require(block.get("memory_model") == "checked-normal-wb-all-writers-reservations-lse-ordered-memory-v2",
            "wrong checked memory profile")


def check_native(name, row):
    first, second, source = fixture(name)
    _, _, result, expected_exit, output = CASES[name]
    first_pc = NATIVE_PC + len(first)
    resume = first_pc + 4
    last_pc = resume + len(second)
    require(row.get("name") == name and row.get("source_sha256") == sha(source),
            "wrong checked fixture source digest")
    block_identity(row.get("first_block"), NATIVE_PC, first)
    block_identity(row.get("second_block"), resume, second)
    require(row["first_block"]["compiler_source_sha256"] ==
            row["second_block"]["compiler_source_sha256"], "compiler identity changed")
    require(row["first_block"].get("abi") == row["second_block"].get("abi") and
            row["first_block"].get("target") == row["second_block"].get("target"),
            "native profile changed during resume")
    pcs = tuple(row.get(key) for key in ("first_svc_pc", "resume_pc", "last_svc_pc"))
    require(all(type(pc) is int for pc in pcs) and pcs == (first_pc, resume, last_pc),
            "checked memory handoff PC mismatch")
    require(type(row.get("service_return")) is int and row["service_return"] == result and
            type(row.get("exit")) is int and row["exit"] == expected_exit,
            "checked memory service/exit mismatch")
    require(all(type(row.get(key)) is int and row[key] == BYTE
                for key in ("loaded_value", "memory_value")), "checked memory load/store mismatch")
    require(row.get("stdout_bytes") == output, "checked memory output mismatch")
    require(row.get("native_svc_executed") is False and row.get("host_syscalls_forwarded") is False,
            "unexpected syscall forwarding or native trap claim")


def reference_service(name, source):
    """Exercise the existing Python service with modeled, not native, register setup."""
    first, second, _ = fixture(name)
    _, _, result, expected_exit, output = CASES[name]
    process = Process.bootstrap(source)
    require(process.memory.read(DATA, 8) == bytes(8), "reference initial data not zero")
    process.memory.write(DATA, struct.pack("<Q", BYTE))
    process.pc = ENTRY + len(first)
    process.registers[0:4] = [MASK64 if name == "ebadf" else 1,
                               0 if name == "efault" else DATA, 1, BYTE]
    process.registers[4] = struct.unpack("<Q", process.memory.read(DATA, 8))[0]
    process.registers[8] = 64
    returned = process.dispatch_svc()
    require(returned == result and process.pc == ENTRY + len(first) + 4,
            "reference service result or resume mismatch")
    process.registers[0] = (process.registers[0] + process.registers[4]) & MASK64
    process.registers[8] = 93
    process.pc += len(second)
    process.dispatch_svc()
    require(process.exit_status == expected_exit and list(process.stdout) == output,
            "reference service exit/output mismatch")
    return {"service_return": returned, "exit": process.exit_status,
            "stdout_bytes": list(process.stdout), "modeled_register_setup": True,
            "native_execution": False}


def qualify(native_rows, qemu, out):
    require(set(native_rows) == set(CASES), "missing checked-memory cases")
    qemu = shutil.which(qemu)
    require(qemu is not None, "missing qemu-aarch64")
    qemu = str(Path(qemu).resolve())
    out = out.resolve()
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for name in CASES:
        row = {"name": name, "status": "failed", "native": native_rows[name]}
        try:
            check_native(name, native_rows[name])
            source = fixture_elf(name)
            elf = out / (name + ".elf")
            elf.write_bytes(source)
            elf.chmod(0o700)
            row["elf_sha256"] = sha(source)
            row["reference_service"] = reference_service(name, source)
            row["qemu"] = run_command([qemu, str(elf)], out)
            require(row["qemu"]["exit_code"] == CASES[name][3] and
                    list(row["qemu"]["stdout"].encode("ascii")) == CASES[name][4] and
                    row["qemu"]["stderr"] == "", "QEMU exit/output mismatch")
            row["status"] = "passed"
        except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
            row["error"] = str(exc)
        rows.append(row)
        print(name + ": " + row["status"] + (" (" + row["error"] + ")" if "error" in row else ""),
              flush=True)
    report = {"kind": "moonstone_checked_memory_service_qualification", "cases": rows,
              "passed": sum(r["status"] == "passed" for r in rows), "total": len(CASES),
              "scope": "fixed native load/store and modeled service handoff; QEMU real syscall",
              "native_svc_executed": False, "host_syscalls_forwarded": False,
              "android_compatible": False, "arbitrary_guest_execution": False}
    (out / "qualification.json").write_text(json.dumps(report, indent=2) + "\n")
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--native-log", required=True, type=Path)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--out", required=True, type=Path)
    args = parser.parse_args()
    try:
        with args.native_log.open("rb") as stream:
            raw = stream.read(MAX_LOG + 1)
        require(len(raw) <= MAX_LOG, "native log exceeds limit")
        report = qualify(parse_receipts(raw.decode("utf-8")), args.qemu, args.out)
        return int(report["passed"] != report["total"])
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
