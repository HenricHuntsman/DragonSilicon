#!/usr/bin/env python3
"""Moonstone reference AArch64 process bootstrap and synthetic SVC boundary.

No native execution, no host syscall forwarding, no real Android TLS ABI.
The bounded memory and syscall model are for differential tests and contract
development before a checked native guest-process engine is connected.
"""
from __future__ import annotations

import argparse
import json
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

from moonstone_lab import ELF64, PH64, PT_LOAD, PF_W, PF_X, ElfError, require, sha
from moonstone_loader import PAGE, PF_R, Region, load_image, read_regular, round_up
from moonstone_vmem import ReferenceMemory

STACK_TOP = 0x7fff0000
STACK_SIZE = 256 * 1024
TLS_BASE = 0x70000000
MAX_ARGS = 128
MAX_STRING = 4096
MAX_IO = 65536
MAX_OUTPUT = 1024 * 1024
MASK64 = (1 << 64) - 1
AT_NULL, AT_PHDR, AT_PHENT, AT_PHNUM, AT_PAGESZ, AT_BASE, AT_ENTRY = 0, 3, 4, 5, 6, 7, 9
AT_UID, AT_EUID, AT_GID, AT_EGID, AT_HWCAP, AT_SECURE, AT_RANDOM, AT_EXECFN = 11, 12, 13, 14, 16, 23, 25, 31
SVC0 = b"\x01\x00\x00\xd4"
EFAULT, EINVAL, EBADF, ENOSYS, ENOSPC = 14, 22, 9, 38, 28


def put(memory, address, data):
    if not data:
        return
    if isinstance(memory, ReferenceMemory):
        memory.write(address, data)
        return
    region, offset = memory.locate(address, len(data), PF_W)
    require(not region.flags & PF_X, "write to executable memory")
    region.data[offset:offset + len(data)] = data


def add_region(image, address, size, guard=PAGE):
    require(address >= guard and address % PAGE == 0 and size > 0 and size % PAGE == 0
            and address + size + guard <= MASK64, "invalid bootstrap region")
    lo, hi = address - guard, address + size + guard
    for r in image.regions:
        require(hi <= (r.address & -PAGE) or lo >= round_up(r.end),
                "bootstrap guard or region overlaps mapped memory")
    image.regions.append(Region(address, PF_R | PF_W, 0, bytearray(size)))


def phdr_address(source, image):
    header = ELF64.unpack_from(source)
    phoff, phnum = header[5], header[10]
    size = phnum * PH64.size
    candidates = []
    for n in range(phnum):
        p = PH64.unpack_from(source, phoff + n * PH64.size)
        if p[0] == PT_LOAD and p[2] <= phoff and phoff + size <= p[2] + p[5]:
            candidates.append(image.bias + p[3] + phoff - p[2])
    require(len(candidates) == 1, "initial auxv requires unique mapped program headers")
    require(image.read(candidates[0], size, file_backed=True) == source[phoff:phoff+size],
            "mapped program headers differ from ELF")
    return candidates[0], phnum


def string_bytes(value):
    require(isinstance(value, str) and "\0" not in value, "invalid bootstrap string")
    data = value.encode("utf-8")
    require(len(data) < MAX_STRING, "bootstrap string too long")
    return data + b"\0"


@dataclass
class Process:
    memory: object
    pc: int
    sp: int
    thread_pointer: int
    auxv: dict
    registers: list[int] = field(default_factory=lambda: [0] * 31)
    stdin: bytes = b""
    stdin_offset: int = 0
    stdout: bytearray = field(default_factory=bytearray)
    stderr: bytearray = field(default_factory=bytearray)
    exit_status: int | None = None
    calls: list[dict] = field(default_factory=list)

    @classmethod
    def bootstrap(cls, source, bias=0, argv=("fixture",), env=(), stdin=b""):
        require(0 < len(argv) <= MAX_ARGS and len(env) <= MAX_ARGS and
                all(isinstance(e, str) and "=" in e and not e.startswith("=") for e in env), "invalid argv or environment")
        require(isinstance(stdin, bytes) and len(stdin) <= MAX_OUTPUT, "invalid synthetic stdin")
        image = load_image(source, bias)
        phdr, phnum = phdr_address(source, image)
        stack_base = STACK_TOP - STACK_SIZE
        add_region(image, stack_base, STACK_SIZE)
        # One deterministic reference TCB, not a Bionic TLS layout. No ELF
        # PT_TLS accepted by the loader yet; this only models TPIDR_EL0 state.
        add_region(image, TLS_BASE, PAGE)
        put(image, TLS_BASE, struct.pack("<Q", TLS_BASE))
        cursor = STACK_TOP
        def push(data):
            nonlocal cursor
            cursor -= len(data)
            require(cursor >= stack_base, "initial stack overflow")
            put(image, cursor, data)
            return cursor
        arg_ptrs = [push(string_bytes(v)) for v in argv]
        env_ptrs = [push(string_bytes(v)) for v in env]
        # Explicitly deterministic fixture bytes, never real randomness or
        # Android stack canary material.
        random_ptr = push(bytes(range(16)))
        auxv = {AT_PHDR: phdr, AT_PHENT: PH64.size, AT_PHNUM: phnum,
                AT_PAGESZ: PAGE, AT_BASE: 0, AT_ENTRY: image.entry,
                AT_UID: 1000, AT_EUID: 1000, AT_GID: 1000, AT_EGID: 1000,
                AT_HWCAP: 0, AT_SECURE: 0, AT_RANDOM: random_ptr, AT_EXECFN: arg_ptrs[0]}
        words = [len(argv), *arg_ptrs, 0, *env_ptrs, 0]
        for key, value in auxv.items():
            words.extend((key, value))
        words.extend((AT_NULL, 0))
        payload = struct.pack("<" + "Q" * len(words), *words)
        sp = (cursor - len(payload)) & -16
        require(sp >= stack_base, "initial stack overflow")
        put(image, sp, payload)
        return cls(ReferenceMemory(image), image.entry, sp, TLS_BASE, auxv, stdin=stdin)

    def dispatch_svc(self):
        """Handle one explicit reference trap with bounded, in-memory effects."""
        require(self.exit_status is None, "process already exited")
        require(self.pc % 4 == 0 and self.memory.read(self.pc, 4, PF_X, True) == SVC0,
                "only mapped AArch64 SVC #0 is accepted")
        require(len(self.calls) < 4096, "synthetic syscall budget exhausted")
        require(len(self.registers) == 31 and all(type(x) is int and 0 <= x <= MASK64
                for x in self.registers), "invalid register state")
        n = self.registers[8]
        a, b, c = self.registers[:3]
        ret = -ENOSYS
        try:
            if n in (93, 94):  # exit, exit_group
                self.exit_status = a & 255
                ret = 0
            elif n in (172, 178):  # getpid, gettid
                ret = 1
            elif n == 64:  # write: only synthetic stdout or stderr
                if a not in (1, 2):
                    ret = -EBADF
                elif c > MAX_IO:
                    ret = -EINVAL
                elif c == 0:
                    ret = 0
                else:
                    target = self.stdout if a == 1 else self.stderr
                    if len(target) + c > MAX_OUTPUT:
                        ret = -ENOSPC
                    else:
                        target.extend(self.memory.read(b, c))
                        ret = c
            elif n == 63:  # read: only synthetic stdin
                if a != 0:
                    ret = -EBADF
                elif c > MAX_IO:
                    ret = -EINVAL
                else:
                    data = self.stdin[self.stdin_offset:self.stdin_offset+c]
                    put(self.memory, b, data)
                    self.stdin_offset += len(data)
                    ret = len(data)
            elif n == 214:  # brk, raw Linux return convention
                ret = self.memory.brk(a)
            elif n == 222:  # mmap; anonymous private reference pages only
                ret = self.memory.mmap(a, b, c, *self.registers[3:6])
            elif n == 226:  # mprotect; no executable anonymous mappings
                ret = self.memory.mprotect(a, b, c)
            elif n == 215:  # munmap
                ret = self.memory.munmap(a, b)
            elif n == 113:  # deterministic clock_gettime, not host time
                if a not in (0, 1):
                    ret = -EINVAL
                else:
                    put(self.memory, b, struct.pack("<qq", 1_000_000 if a == 0 else 1, 0))
                    ret = 0
        except ElfError:
            ret = -EFAULT
        self.registers[0] = ret & MASK64
        self.calls.append({"number": n, "result": ret})
        self.pc += 4
        return ret

    def report(self, source):
        return {"kind": "moonstone_reference_process", "source_sha256": sha(source),
                "entry": self.memory.entry, "pc": self.pc, "sp": self.sp,
                "thread_pointer": self.thread_pointer, "auxv": self.auxv,
                "syscalls": self.calls, "exit_status": self.exit_status,
                "virtual_memory": self.memory.report(),
                "stdout_hex": self.stdout.hex(), "stderr_hex": self.stderr.hex(),
                "native_execution": False, "host_syscalls_forwarded": False,
                "real_android_tls": False, "android_compatible": False}


def fixture_exit_handoff(source, body_size, x0):
    """A known fixture's native X0 passes to a modeled exit service.

    The exit wrapper's MOVZ is checked but its X8 is initialized by this test;
    it is not claimed as native-executed. No user code executes here.
    """
    proc = Process.bootstrap(source)
    wrapper = proc.memory.read(proc.memory.entry + body_size, 8, PF_X, True)
    require(wrapper == struct.pack("<I", 0xd2800ba8) + SVC0, "unexpected fixture exit wrapper")
    proc.pc = proc.memory.entry + body_size + 4
    proc.registers[0], proc.registers[8] = x0, 93
    proc.dispatch_svc()
    report = proc.report(source)
    report["exit_wrapper_register_setup"] = "synthetic"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("--bias", type=lambda s: int(s, 0), default=0)
    args = parser.parse_args()
    try:
        source = read_regular(args.elf)
        print(json.dumps(Process.bootstrap(source, args.bias).report(source), indent=2))
        return 0
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
