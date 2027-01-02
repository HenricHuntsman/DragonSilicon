#!/usr/bin/env python3
"""Lift bounded, acyclic AArch64 integer leaf bytes into portable C.

Fixed aligned stack frames only; no pointers, flags, syscalls, calls or full ABI.
Qualification executes only the built-in synthetic fixtures.
"""
from __future__ import annotations

import argparse
import json
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from moonstone_lab import ElfError, make_elf, require, run_command, sha, words, movz
from moonstone_loader import read_regular
from moonstone_portir import MAX_OPS, MAX_BYTES, emit_c, evaluate, harness, prog, validate

RET = 0xd65f03c0
MASK = (1 << 64) - 1
REGOPS = {0x8b000000:"add", 0xcb000000:"sub", 0x8a000000:"and",
          0xaa000000:"or", 0xca000000:"xor", 0x9b007c00:"mul"}


def lift(raw, argc):
    require(isinstance(raw, bytes) and 0 < len(raw) <= MAX_OPS*4 and len(raw)%4==0,
            "invalid AArch64 instruction byte extent")
    code=[]; starts=[]; fixups=[]
    machine_words=[w for (w,) in struct.iter_unpack("<I",raw)]
    count=len(machine_words)
    frame=0
    if machine_words[0]&0xffc003ff==0xd10003ff:
        frame=(machine_words[0]>>10)&0xfff
        require(0<frame<=MAX_BYTES and frame%16==0,"invalid aligned stack frame")
    epilogue=0x910003ff|(frame<<10)
    if frame:
        for i,w in enumerate(machine_words):
            if w==RET:
                require(i>1 and machine_words[i-1]==epilogue,"RET without matching stack restoration")
            if w==epilogue:
                require(i+1<count and machine_words[i+1]==RET,"stack restoration must immediately precede RET")
    def reg(n):
        require(0<=n<=7, "only x0-x7 supported (no SP, XZR or reserved scratch)")
        return n
    def target(i,value,bits):
        if value&(1<<(bits-1)):value-=1<<bits
        dest=i+value
        require(i<dest<count,"branch target must be a forward in-range instruction")
        require(not frame or machine_words[dest]!=RET,"branch bypasses stack restoration")
        return dest
    for i,(word,) in enumerate(struct.iter_unpack("<I",raw)):
        starts.append(len(code))
        if frame and (i==0 or word==epilogue):
            code.append(["nop"]);continue
        if word==RET:
            code.append(["ret",0]);continue
        if word&0xfc000000==0x14000000:
            dest=target(i,word&0x3ffffff,26)
            fixups.append((len(code),dest));code.append(["jmp",dest]);continue
        if word&0x7f000000 in (0x34000000,0x35000000):
            dest=target(i,(word>>5)&0x7ffff,19)
            r=reg(word&31)
            if not word&0x80000000:
                code.append(["low32",8,r]);r=8
            fixups.append((len(code),dest))
            code.append(["nez" if word&(1<<24) else "eqz",r,dest]);continue
        if word&0x3fc003e0 in (0x390003e0,0x394003e0):
            width=1<<(word>>30);offset=((word>>10)&0xfff)*width
            require(frame and offset+width<=frame,"stack memory outside allocated frame")
            r=reg(word&31)
            code.append(["memload",r,offset,width] if word&0x00400000 else ["memstore",offset,width,r])
            continue
        dst=reg(word&31)
        width=64 if word&0x80000000 else 32
        wn=(word|0x80000000)&0xff800000
        rn=(word>>5)&31
        rm=(word>>16)&31
        op=(word|0x80000000)&0xffe0fc00
        if wn in (0xd2800000,0x92800000,0xf2800000):
            shift=16*((word>>21)&3)
            require(shift<width,"reserved move-wide shift")
            immediate=(word>>5)&0xffff
            if wn==0xf2800000:
                code.append(["insert16",dst,immediate,shift,width])
            else:
                value=immediate<<shift
                code.append(["const",dst,value if wn==0xd2800000 else ((1<<width)-1)^value])
        elif wn in (0x91000000,0xd1000000):
            value=((word>>10)&0xfff)<<(12 if word&(1<<22) else 0)
            code.extend([["const",8,value],["add" if wn==0x91000000 else "sub",dst,reg(rn),8]])
        elif op==0xaa000000 and rn==31:
            code.append(["mov",dst,reg(rm)])
        elif op in REGOPS:
            code.append([REGOPS[op],dst,reg(rn),reg(rm)])
        else:
            raise ElfError(f"unsupported AArch64 instruction at +{i*4:#x}: {word:#010x}")
        if width==32 and wn not in (0xd2800000,0x92800000,0xf2800000):
            code.append(["low32",dst,dst])
        require(len(code)<MAX_OPS,"IR operation budget exceeded")
    require(len(code)<=MAX_OPS,"IR operation budget exceeded")
    require(code and code[-1][0]=="ret","missing exact RET x30")
    for ir_index,dest in fixups:
        code[ir_index][-1]=starts[dest]
    return validate(prog(64,argc,code,version=2))


def convert(raw,argc,out):
    program=lift(raw,argc)
    generated=emit_c(program)
    out.mkdir(parents=True,exist_ok=False)
    (out/"portable.c").write_text(generated)
    (out/"program.json").write_text(json.dumps(program,indent=2)+"\n")
    receipt={"input_sha256":sha(raw),"generated_sha256":sha(generated.encode()),
             "input_format":"raw_aarch64_le","input_bytes":len(raw),"args":argc,
             "status":"generated_unqualified","native_executed":False,
             "guest_abi":"AAPCS64 integer leaf (x0-x7 inputs, x0 result)",
             "target_abi":"native C integer function",
             "memory_model":"bounded little-endian byte-addressed stack; no host pointers"}
    (out/"conversion.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return program,receipt


FIXTURES=(
    ("eight_args",words([0x8b010000,0x8b020000,0x8b030000,0x8b040000,0x8b050000,0x8b060000,0x8b070000,RET]),list(range(1,9)),36),
    ("scratch_no_alias",words([0x91000400,0x8b070000,RET]),[10,0,0,0,0,0,0,7],18),
    ("w_wrap",words([0x0b010000,RET]),[0xffffffff,2],1),
    ("w_zero_extend",words([0x2a0103e0,RET]),[0,0x1234567887654321],0x87654321),
    ("w_movn",words([0x12800000,RET]),[],0xffffffff),
    ("movk_x",words([0xd2800020,0xf2e24680,RET]),[],0x1234000000000001),
    ("movk_w",words([0x72a24680,RET]),[0xffffffffffff5678],0x12345678),
    ("w_cbz_high_ignored",words([0x34000060,movz(0,9),RET,movz(0,42),RET]),[1<<32],42),
    ("w_cbnz_low",words([0x35000060,movz(0,9),RET,movz(0,42),RET]),[(1<<32)|1],42),
    ("stack_byte_extract",words([0xd10043ff,0xf90003e0,0x39400fe0,0x910043ff,RET]),[0x1122334455667788],0x55),
    ("stack_half_extract",words([0xd10043ff,0xf90003e0,0x794007e0,0x910043ff,RET]),[0x1122334455667788],0x5566),
    ("stack_word_extract",words([0xd10043ff,0xf90003e0,0xb94007e0,0x910043ff,RET]),[0x1122334455667788],0x11223344),
    ("stack_mixed_overwrite",words([0xd10043ff,0xf90003e0,0xb90007e1,0xf94003e0,0x910043ff,RET]),[0x1122334455667788,0xaabbccdd],0xaabbccdd55667788),
    ("stack_two_words",words([0xd10043ff,0xb90003e0,0xb90007e1,0xf94003e0,0x910043ff,RET]),[0x55667788,0x11223344],0x1122334455667788),
    ("stack_byte_overwrite",words([0xd10043ff,0xf90003e0,0x390007e1,0xf94003e0,0x910043ff,RET]),[0x1234,0xff],0xff34),
    ("stack_roundtrip",words([0xd10043ff,0xf90003e0,0xf94003e0,0x910043ff,RET]),[42],42),
    ("stack_second_slot",words([0xd10043ff,0xf90007e1,0xf94007e2,0x8b020000,0x910043ff,RET]),[7,9],16),
    ("stack_join",words([0xd10043ff,0xf90003e0,0xb4000040,0xf90003e1,0xf94003e0,0x910043ff,RET]),[0,9],0),
    ("stack_join_nonzero",words([0xd10043ff,0xf90003e0,0xb4000040,0xf90003e1,0xf94003e0,0x910043ff,RET]),[7,9],9),
    ("constant",words([movz(0,42),RET]),[],42),
    ("wide_constant",words([0xd2e24680,RET]),[],0x1234000000000000),
    ("add",words([0x8b010000,RET]),[7,9],16),
    ("subtract_wrap",words([0xcb010000,RET]),[1,2],MASK),
    ("multiply",words([0x9b017c00,RET]),[6,7],42),
    ("shifted_immediate",words([0x91400400,RET]),[5],4101),
    ("subtract_immediate",words([0xd1000400,RET]),[0],MASK),
    ("mov_and_xor",words([0xaa0103e2,0xca020000,RET]),[0xf0,0x33],0xc3),
    ("and_or",words([0x8a010002,0xaa020000,RET]),[0xf0,0x33],0xf0),
    ("movn",words([0x92800000,RET]),[],MASK),
    ("cbz_zero",words([0xb4000060,movz(0,9),RET,movz(0,42),RET]),[0],42),
    ("cbz_nonzero",words([0xb4000060,movz(0,9),RET,movz(0,42),RET]),[8],9),
    ("cbnz_join_zero",words([0xb5000060,0x91001c00,0x14000002,0x91000800,RET]),[0],7),
    ("cbnz_join_nonzero",words([0xb5000060,0x91001c00,0x14000002,0x91000800,RET]),[8],10),

)


def oracle_elf(raw,args):
    require(len(args)<=8 and all(type(a) is int and 0<=a<=MASK for a in args),"oracle arg outside uint64 domain")
    before=[]
    for i,a in enumerate(args):
        before.append(movz(i,a&0xffff))
        for shift in (16,32,48):
            chunk=(a>>shift)&0xffff
            if chunk:
                before.append(0xf2800000 | ((shift//16)<<21) | (chunk<<5) | i)
    after=[0xd10043ff,0xf90003e0,movz(0,1),0x910003e1,movz(2,8),movz(8,64),
           0xd4000001,movz(0,0),movz(8,93),0xd4000001]
    return make_elf(words(before+[0x94000000|len(after)+1]+after)+raw)


def run_oracle(emulator,binary,raw,args,expected):
    binary.write_bytes(oracle_elf(raw,args))
    binary.chmod(0o700)
    p=subprocess.run([emulator,str(binary.resolve())],capture_output=True,check=False,timeout=30)
    result={"passed":p.returncode==0 and p.stdout==struct.pack("<Q",expected),
            "exit_code":p.returncode,"stdout_hex":p.stdout.hex(),
            "stderr":p.stderr.decode("utf-8",errors="replace")}
    if not result["passed"]:
        print(f"QEMU mismatch {binary.name}: {result}",file=sys.stderr)
    return result


def qualify(out,cc="cc",qemu=None):
    compiler=shutil.which(cc); require(compiler,"native C compiler missing")
    emulator=shutil.which(qemu) if qemu else None
    require(not qemu or emulator,"requested QEMU oracle missing")
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for name,raw,args,expected in FIXTURES:
        program=lift(raw,len(args))
        require(evaluate(program,args)==expected,"IR reference mismatch: "+name)
        oracle=None
        if emulator:
            oracle=run_oracle(emulator,out/(name+".elf"),raw,args,expected)
        for optimization in ("O0","O2"):
            case=out/f"{name}-{optimization}"
            _,receipt=convert(raw,len(args),case)
            (case/"source.arm64").write_bytes(raw)
            (case/"harness.c").write_text(harness(program,args))
            build=run_command([compiler,"-std=c11","-Wall","-Wextra","-Werror","-"+optimization,
                               "portable.c","harness.c","-o","fixture"],case)
            run=run_command([str((case/"fixture").resolve())],case) if build["exit_code"]==0 else None
            passed=bool(run and run["exit_code"]==0 and run["stdout"].strip()==str(expected)
                        and (oracle is None or oracle["passed"]))
            rows.append({"case":name,"optimization":optimization,"expected":expected,
                         "passed":passed,"oracle":oracle,"build":build,"run":run,"conversion":receipt})
    summary={"kind":"moonstone_raw_arm64_lift_qualification","synthetic_only":True,
             "host_os":platform.system(),"host_architecture":platform.machine(),
             "qemu_requested":bool(qemu),"qemu_qualified":bool(emulator) and all(r["oracle"]["passed"] for r in rows),
             "passed":sum(r["passed"] for r in rows),"failed":sum(not r["passed"] for r in rows),"cases":rows}
    (out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(f"{summary['passed']}/{len(rows)} native rebuilds passed on {summary['host_architecture']}; QEMU qualified: {summary['qemu_qualified']}")
    return int(bool(summary["failed"]))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest="command",required=True)
    c=sub.add_parser("convert");c.add_argument("raw",type=Path);c.add_argument("--args",type=int,required=True)
    c.add_argument("--out",type=Path,required=True)
    q=sub.add_parser("qualify");q.add_argument("--out",type=Path,required=True)
    q.add_argument("--cc",default="cc");q.add_argument("--qemu")
    a=parser.parse_args()
    try:
        if a.command=="convert":
            _,receipt=convert(read_regular(a.raw),a.args,a.out);print(json.dumps(receipt,indent=2));return 0
        return qualify(a.out,a.cc,a.qemu)
    except (OSError,ValueError,subprocess.TimeoutExpired) as exc:
        print(f"error: {exc}",file=sys.stderr);return 1


if __name__=="__main__":
    sys.exit(main())
