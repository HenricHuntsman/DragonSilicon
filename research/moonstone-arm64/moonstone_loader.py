#!/usr/bin/env python3
"""Bounded reference ELF64 loader for ARM64 static executables and relative-only PIEs.

This uses Python-owned byte arrays, never executable host mappings or guest
execution. It is deliberately not a Linux/Bionic dynamic loader.
"""
from __future__ import annotations

import argparse
import io
import json
import os
import stat
import struct
import sys
from dataclasses import dataclass
from pathlib import Path

from moonstone_lab import (
    ELF64, PH64, PT_LOAD, PT_DYNAMIC, PT_TLS, PT_INTERP, PF_X, PF_W,
    MAX_VA, ElfError, inspect_stream, require, sha,
)

PAGE = 4096
PF_R = 4
MAX_INPUT = 64 * 1024**2
MAX_MEMORY = 64 * 1024**2
MAX_RELOCS = 100_000
MAX_DYNAMIC = 4096
DT_NULL, DT_RELA, DT_RELASZ, DT_RELAENT = 0, 7, 8, 9
DT_RELRSZ, DT_RELR, DT_RELRENT = 35, 36, 37
DT_RELACOUNT, DT_FLAGS_1 = 0x6ffffff9, 0x6ffffffb
DF_1_PIE = 0x08000000
R_AARCH64_RELATIVE = 1027
DYN = struct.Struct("<qQ")
RELA = struct.Struct("<QQq")


def round_up(n):
    return (n + PAGE - 1) & -PAGE


def checked_address(bias, value):
    address = bias + value
    require(0 <= address < MAX_VA, "guest address overflow")
    return address


@dataclass
class Region:
    address: int
    flags: int
    file_size: int
    data: bytearray

    @property
    def end(self):
        return self.address + len(self.data)


class GuestImage:
    """Checked reference address space with no native host pointers."""
    def __init__(self, regions, entry, bias):
        self.regions = regions
        self.entry = entry
        self.bias = bias
        self.relocated = 0
        self.rela_relocated = 0
        self.relr_relocated = 0

    def locate(self, address, size, flags=0, file_backed=False):
        require(type(address) is int and type(size) is int and
                0 <= address < MAX_VA and 0 < size <= MAX_MEMORY and
                address + size <= MAX_VA, "invalid guest access bounds")
        for region in self.regions:
            offset = address - region.address
            limit = region.file_size if file_backed else len(region.data)
            if 0 <= offset and offset + size <= limit:
                require(region.flags & flags == flags, "guest permission denied")
                return region, offset
        raise ElfError("guest access outside mapped ranges")

    def read(self, address, size, flags=PF_R, file_backed=False):
        region, offset = self.locate(address, size, flags, file_backed)
        return bytes(region.data[offset:offset + size])

    def write_u64(self, address, value):
        require(address % 8 == 0 and 0 <= value < MAX_VA, "invalid relocation value or alignment")
        region, offset = self.locate(address, 8, PF_W)
        require(not region.flags & PF_X, "relocation into executable memory")
        struct.pack_into("<Q", region.data, offset, value)

    def report(self, source):
        return {
            "kind": "moonstone_reference_elf_load", "source_sha256": sha(source),
            "entry": self.entry, "load_bias": self.bias,
            "relative_relocations": self.relocated,
            "rela_relocations": self.rela_relocated,
            "relr_relocations": self.relr_relocated,
            "segments": [{"address": r.address, "end": r.end, "flags": r.flags,
                          "file_bytes": r.file_size, "memory_bytes": len(r.data),
                          "loaded_sha256": sha(r.data)} for r in self.regions],
            "native_execution": False, "android_compatible": False,
            "full_dynamic_linker": False,
        }


def dynamic_relocate(image, source, headers, planned):
    dynamics = [p for p in headers if p[0] == PT_DYNAMIC]
    if not dynamics:
        return
    require(len(dynamics) == 1, "multiple dynamic tables")
    _, _, off, va, _, filesz, memsz, _ = dynamics[0]
    require(0 < filesz <= memsz and filesz % DYN.size == 0 and
            filesz // DYN.size <= MAX_DYNAMIC, "invalid dynamic table length")
    # The table must name bytes in exactly one file-backed LOAD segment.
    backing = [s for s in planned if s["vaddr"] <= va and
               va + filesz <= s["vaddr"] + s["filesz"] and
               s["offset"] + va - s["vaddr"] == off]
    require(len(backing) == 1, "dynamic table is not backed by its declared file range")
    table = image.read(checked_address(image.bias, va), filesz, file_backed=True)
    require(table == source[off:off + filesz], "dynamic table mismatch")
    allowed = {DT_RELA, DT_RELASZ, DT_RELAENT, DT_RELACOUNT, DT_FLAGS_1,
               DT_RELR, DT_RELRSZ, DT_RELRENT}
    tags = {}
    terminated = False
    for tag, value in DYN.iter_unpack(table):
        if tag == DT_NULL:
            terminated = True
            break
        require(tag in allowed, f"unsupported dynamic tag {tag:#x}; full linker required")
        require(tag not in tags, "duplicate dynamic tag")
        tags[tag] = value
    require(terminated, "unterminated dynamic table")
    require(tags.get(DT_FLAGS_1, 0) & ~DF_1_PIE == 0, "unsupported dynamic flags")
    # Stage both tables and validate every target before writing to memory.
    # No symbols, Android APS2 packed relocations, text relocations, or host
    # pointers. Standard ELF64 RELR entries use implicit addends in the image.
    writes = {}
    def stage(target, value, implicit=False):
        address = checked_address(image.bias, target)
        require(address % 8 == 0 and address not in writes,
                "unaligned or duplicate relocation target")
        require(len(writes) < MAX_RELOCS, "combined relocation limit exceeded")
        region, _ = image.locate(address, 8, PF_W | (PF_R if implicit else 0))
        require(not region.flags & PF_X, "relocation into executable memory")
        writes[address] = checked_address(image.bias, value)

    rel_fields = {DT_RELA, DT_RELASZ, DT_RELAENT}
    if rel_fields.intersection(tags):
        require(rel_fields.issubset(tags), "incomplete RELA table metadata")
        size, entsize = tags[DT_RELASZ], tags[DT_RELAENT]
        require(entsize == RELA.size and size % entsize == 0 and
                size // entsize <= MAX_RELOCS, "invalid RELA table length")
        count = size // entsize
        require(tags.get(DT_RELACOUNT, 0) <= count, "relative count exceeds table")
        if count:
            records = image.read(checked_address(image.bias, tags[DT_RELA]), size, file_backed=True)
            for target, info, addend in RELA.iter_unpack(records):
                require(info == R_AARCH64_RELATIVE, "unsupported relocation type or symbol")
                stage(target, addend)
    else:
        require(not tags.get(DT_RELACOUNT, 0), "relative count without table")
    rela_count = len(writes)

    relr_fields = {DT_RELR, DT_RELRSZ, DT_RELRENT}
    if relr_fields.intersection(tags):
        require(relr_fields.issubset(tags), "incomplete RELR table metadata")
        size, entsize = tags[DT_RELRSZ], tags[DT_RELRENT]
        require(entsize == 8 and size % entsize == 0 and
                size // entsize <= MAX_RELOCS, "invalid RELR table length")
        if size:
            table_addr = checked_address(image.bias, tags[DT_RELR])
            require(table_addr % 8 == 0, "unaligned RELR table")
            records = image.read(table_addr, size, file_backed=True)
            cursor = None
            def implicit(target):
                address = checked_address(image.bias, target)
                addend = struct.unpack("<Q", image.read(address, 8))[0]
                stage(target, addend, True)
            for (word,) in struct.iter_unpack("<Q", records):
                if word & 1 == 0:
                    require(word % 8 == 0 and (cursor is None or word >= cursor),
                            "unaligned or backward RELR direct entry")
                    implicit(word)
                    cursor = word + 8
                else:
                    require(cursor is not None, "RELR bitmap without direct entry")
                    require(cursor + 63*8 <= MAX_VA - image.bias,
                            "RELR bitmap cursor overflow")
                    bitmap = word >> 1
                    # Bit 0 of this shifted value is the next eight-byte slot.
                    while bitmap:
                        bit = (bitmap & -bitmap).bit_length() - 1
                        implicit(cursor + bit*8)
                        bitmap &= bitmap - 1
                    cursor += 63*8
    for address, value in writes.items():
        image.write_u64(address, value)
    image.relocated = len(writes)
    image.rela_relocated = rela_count
    image.relr_relocated = len(writes) - rela_count


def load_image(source, bias=0):
    require(len(source) <= MAX_INPUT, "ELF input exceeds loader limit")
    require(type(bias) is int and 0 <= bias < MAX_VA and bias % PAGE == 0,
            "load bias must be a nonnegative page-aligned integer")
    plan = inspect_stream(io.BytesIO(source), len(source))
    require(plan["status"] == "arm64_plan_only", "unsupported ARM64 ELF")
    require(plan["type"] == 3 or bias == 0, "ET_EXEC requires zero bias")
    require(plan["entry_mapping"] is not None, "entryless shared library requires full linker")
    require(not plan["interpreter"], "interpreter requires full linker")
    require(not plan["tls"], "TLS requires guest thread runtime")
    phoff, phnum = ELF64.unpack_from(source)[5], ELF64.unpack_from(source)[10]
    headers = [PH64.unpack_from(source, phoff + PH64.size * i) for i in range(phnum)]
    planned = [s for s in plan["load_segments"] if s["memsz"]]
    require(sum(s["memsz"] for s in planned) <= MAX_MEMORY, "mapped memory limit exceeded")
    regions = []
    page_ranges = []
    for s in sorted(planned, key=lambda s: s["vaddr"]):
        require(s["flags"] & ~7 == 0, "unsupported LOAD flags")
        require(not (s["executable"] and s["writable"]), "writable executable segment refused")
        require(s["align"] <= 1 or bias % s["align"] == 0, "bias violates segment alignment")
        address = checked_address(bias, s["vaddr"])
        end = address + s["memsz"]
        require(end <= MAX_VA, "biased segment overflow")
        lo, hi = address & -PAGE, round_up(end)
        require(not page_ranges or lo >= page_ranges[-1][1], "overlapping LOAD pages")
        page_ranges.append((lo, hi))
        data = bytearray(s["memsz"])
        data[:s["filesz"]] = source[s["offset"]:s["offset"] + s["filesz"]]
        regions.append(Region(address, s["flags"], s["filesz"], data))
    entry = checked_address(bias, plan["entry"])
    image = GuestImage(regions, entry, bias)
    image.locate(entry, 4, PF_X, file_backed=True)
    dynamic_relocate(image, source, headers, plan["load_segments"])
    return image


def read_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as stream:
        before = os.fstat(stream.fileno())
        require(stat.S_ISREG(before.st_mode) and before.st_size <= MAX_INPUT, "not a bounded regular ELF")
        source = stream.read(MAX_INPUT + 1)
        after = os.fstat(stream.fileno())
        require(len(source) == before.st_size and
                (before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "input changed during load")
        return source


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("elf", type=Path)
    parser.add_argument("--bias", type=lambda s: int(s, 0), default=0)
    args = parser.parse_args()
    try:
        source = read_regular(args.elf)
        print(json.dumps(load_image(source, args.bias).report(source), indent=2))
        return 0
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
