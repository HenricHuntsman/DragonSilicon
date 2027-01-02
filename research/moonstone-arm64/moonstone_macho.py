#!/usr/bin/env python3
"""Extract an isolated ARM64 Mach-O object text section for the bounded lifter.

Not a Darwin loader or linker. Never executes the input or generated code.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

from moonstone_binary_ir import convert
from moonstone_lab import ElfError, require, sha
from moonstone_loader import read_regular
from moonstone_portir import MAX_OPS


def extract(data):
    require(len(data) >= 32, "truncated Mach-O header")
    magic, cpu, subtype, kind, count, extent, flags, reserved = struct.unpack_from("<8I", data)
    require(magic == 0xfeedfacf, "only thin little-endian Mach-O64 supported")
    require(cpu == 0x0100000c and subtype == 0, "only baseline ARM64 supported")
    require(kind == 1 and reserved == 0, "only MH_OBJECT supported")
    end = 32 + extent
    require(0 < count <= 128 and end <= len(data), "invalid load command extent")
    pos = 32
    text = None
    seen = set()
    for _ in range(count):
        require(pos + 8 <= end, "truncated command header")
        cmd, size = struct.unpack_from("<II", data, pos)
        require(size >= 8 and size % 8 == 0 and pos + size <= end, "invalid command size")
        require(cmd not in seen, "duplicate load command")
        seen.add(cmd)
        if cmd == 0x19:
            require(size >= 72, "truncated segment")
            _, _, off, length, _, _, sections, _ = struct.unpack_from("<QQQQIIII", data, pos+24)
            require(sections <= 128 and size == 72 + 80*sections, "invalid section table")
            require(end <= off <= len(data) and length <= len(data)-off, "invalid segment file extent")
            for i in range(sections):
                name, segment, addr, n, start, align, reloc, nr, attrs, *_ = struct.unpack_from(
                    "<16s16sQQ8I", data, pos+72+80*i)
                is_text = name == b"__text".ljust(16,b"\0") and segment == b"__TEXT".ljust(16,b"\0")
                instruction = attrs & 0x80000400
                require(not instruction or is_text, "multiple or unexpected executable sections")
                if is_text:
                    require(text is None and instruction and attrs & 255 == 0, "invalid text section")
                    require(nr == 0 and reloc == 0, "text relocations are unsupported")
                    require(0 < n <= MAX_OPS*4 and n % 4 == 0 and 2 <= align <= 15,
                            "invalid text size or alignment")
                    require(start % (1 << align) == 0 and off <= start and start+n <= off+length,
                            "text outside segment or misaligned")
                    text = (data[start:start+n], start)
        elif cmd in (2, 0xb):
            require(size == {2:24, 0xb:80}[cmd], "invalid symbol metadata command")
            # Symbols and non-code relocations are intentionally not interpreted.
        elif cmd == 0x32:
            require(size >= 24 and size == 24+8*struct.unpack_from("<I",data,pos+20)[0],
                    "invalid build version command")
        else:
            raise ElfError(f"unsupported load command 0x{cmd:x}")
        pos += size
    require(pos == end and text is not None, "missing text or command extent mismatch")
    return text


def bridge(source, argc, out):
    raw, offset = extract(source)
    program, _ = convert(raw, argc, out)
    receipt = {"source_format":"thin_arm64_mach_o_object", "source_sha256":sha(source),
               "text_offset":offset, "text_size":len(raw), "text_sha256":sha(raw),
               "scope":"entire isolated text as one bounded integer leaf; caller supplies argument count",
               "status":"generated_unqualified", "native_executed":False,
               "darwin_runtime":False, "symbols_interpreted":False}
    (out/"macho-source.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return program, receipt


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("object",type=Path)
    p.add_argument("--args",type=int,required=True)
    p.add_argument("--out",type=Path,required=True)
    a = p.parse_args()
    try:
        _, receipt = bridge(read_regular(a.object), a.args, a.out)
        print(json.dumps(receipt,indent=2))
        return 0
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
