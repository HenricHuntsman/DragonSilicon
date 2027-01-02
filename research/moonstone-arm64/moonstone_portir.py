#!/usr/bin/env python3
"""Checked, acyclic portable integer IR; source adapters and C code generation."""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path

from moonstone_convert import read_source
from moonstone_lab import ElfError, require, run_command

MAX_OPS = 256
MAX_REGS = 8
MAX_SLOTS = 16
MAX_BYTES = MAX_SLOTS * 8
V2_REGS = 9
BINARY = {"add": "+", "sub": "-", "mul": "*", "and": "&", "or": "|", "xor": "^",
          "shl": "<<", "shr": ">>"}
SCHEMA = "moonstone-portir-v1"
SCHEMA_V2 = "moonstone-portir-v2"


def reg(value, limit=MAX_REGS):
    require(type(value) is int and 0 <= value < limit, "invalid register")
    return value


def slot(value):
    require(type(value) is int and 0 <= value < MAX_SLOTS, "invalid memory slot")
    return value


def validate(program):
    require(isinstance(program, dict) and set(program) == {"schema","bits","args","code"},
            "invalid program fields")
    v2=program["schema"]==SCHEMA_V2
    require(type(program["bits"]) is int and
            (v2 and program["bits"]==64 or program["schema"]==SCHEMA and program["bits"] in (32,64)),
            "unsupported schema or integer width")
    limit=V2_REGS if v2 else MAX_REGS
    def checked_reg(value):
        return reg(value,limit)
    def memrange(offset,width):
        require(type(offset) is int and type(width) is int and width in (1,2,4,8)
                and 0<=offset<=MAX_BYTES-width and offset%width==0,"invalid aligned memory extent")
        return set(range(offset,offset+width))
    argc=program["args"]; bits=program["bits"]; code=program["code"]
    require(type(argc) is int and 0<=argc<=(8 if v2 else 4), "invalid argument count")
    require(isinstance(code,list) and 0<len(code)<=MAX_OPS, "invalid instruction count")
    # All branches are forward. Intersect initialization state at join points:
    # a register or local slot must be written on every incoming path.
    incoming={0:(set(range(argc)),set())}
    def send(target, state):
        require(type(target) is int and i<target<len(code), "target not a forward instruction")
        if target in incoming:
            a,b=incoming[target]
            incoming[target]=(a & state[0],b & state[1])
        else:
            incoming[target]=(set(state[0]),set(state[1]))
    for i,ins in enumerate(code):
        require(i in incoming, f"instruction {i}: unreachable code")
        regs,slots=map(set,incoming[i])
        require(isinstance(ins,list) and ins and isinstance(ins[0],str), "invalid instruction")
        op=ins[0]
        def count(n):
            require(len(ins)==n, f"instruction {i}: wrong operand count")
        def get(r):
            r=checked_reg(r)
            require(r in regs, f"instruction {i}: uninitialized register r{r}")
            return r
        if op=="nop":
            count(1)
        elif op=="const":
            count(3); dst=checked_reg(ins[1]); value=ins[2]
            require(type(value) is int and 0<=value<(1<<bits), "constant out of range")
            regs.add(dst)
        elif op=="mov":
            count(3); dst=checked_reg(ins[1]); get(ins[2]); regs.add(dst)
        elif op in BINARY:
            count(4); dst=checked_reg(ins[1]); get(ins[2]); get(ins[3]); regs.add(dst)
        elif op=="low32":
            require(v2,"low32 requires v2"); count(3)
            dst=checked_reg(ins[1]);get(ins[2]);regs.add(dst)
        elif op=="insert16":
            require(v2,"insert16 requires v2");count(5)
            dst=get(ins[1]);value,shift,width=ins[2:]
            require(type(value) is int and 0<=value<=65535 and type(shift) is int
                    and type(width) is int and width in (32,64)
                    and shift in range(0,width,16),"invalid insert16 operands")
        elif op=="memstore":
            require(v2,"memstore requires v2");count(4)
            extent=memrange(ins[1],ins[2]);get(ins[3]);slots.update(extent)
        elif op=="memload":
            require(v2,"memload requires v2");count(4)
            dst=checked_reg(ins[1]);extent=memrange(ins[2],ins[3])
            require(extent<=slots,f"instruction {i}: uninitialized memory bytes")
            regs.add(dst)
        elif op=="store":
            require(not v2,"legacy slot ops require v1")
            count(3); s=slot(ins[1]); get(ins[2]); slots.add(s)
        elif op=="load":
            require(not v2,"legacy slot ops require v1")
            count(3); dst=checked_reg(ins[1]); s=slot(ins[2])
            require(s in slots, f"instruction {i}: uninitialized memory slot {s}")
            regs.add(dst)
        elif op in ("eq","ne"):
            count(4); get(ins[1]); get(ins[2]); send(ins[3],(regs,slots))
        elif op in ("eqz","nez"):
            count(3); get(ins[1]); send(ins[2],(regs,slots))
        elif op=="jmp":
            count(2); send(ins[1],(regs,slots)); continue
        elif op=="ret":
            count(2); get(ins[1]); continue
        else:
            raise ElfError(f"instruction {i}: unsupported operation {op}")
        send(i+1,(regs,slots))
    return program


def evaluate(program,args):
    validate(program)
    bits=program["bits"]; mask=(1<<bits)-1
    require(isinstance(args,(tuple,list)) and len(args)==program["args"] and
            all(type(a) is int and 0<=a<=mask for a in args), "invalid argument values")
    v2=program["schema"]==SCHEMA_V2
    regs=[0]*(V2_REGS if v2 else MAX_REGS); regs[:len(args)]=args
    memory=bytearray(MAX_BYTES) if v2 else [0]*MAX_SLOTS
    pc=0
    for _ in range(MAX_OPS):
        ins=program["code"][pc]; op=ins[0]; pc+=1
        if op=="ret": return regs[ins[1]]
        if op=="nop": pass
        elif op=="const": regs[ins[1]]=ins[2]
        elif op=="mov": regs[ins[1]]=regs[ins[2]]
        elif op=="low32": regs[ins[1]]=regs[ins[2]]&0xffffffff
        elif op=="insert16":
            dst,value,shift,width=ins[1:]
            regs[dst]=((regs[dst]&~(0xffff<<shift))|(value<<shift))&((1<<width)-1)
        elif op=="memstore":
            off,width,src=ins[1:]
            memory[off:off+width]=(regs[src]&((1<<(8*width))-1)).to_bytes(width,"little")
        elif op=="memload":
            dst,off,width=ins[1:];regs[dst]=int.from_bytes(memory[off:off+width],"little")
        elif op=="store": memory[ins[1]]=regs[ins[2]]
        elif op=="load": regs[ins[1]]=memory[ins[2]]
        elif op=="jmp": pc=ins[1]
        elif op in ("eq","ne"):
            if (regs[ins[1]]==regs[ins[2]])==(op=="eq"): pc=ins[3]
        elif op in ("eqz","nez"):
            if (regs[ins[1]]==0)==(op=="eqz"): pc=ins[2]
        else:
            a,b=regs[ins[2]],regs[ins[3]]
            if op=="add": value=a+b
            elif op=="sub": value=a-b
            elif op=="mul": value=a*b
            elif op=="and": value=a&b
            elif op=="or": value=a|b
            elif op=="xor": value=a^b
            elif op=="shl": value=a<<(b&(bits-1))
            elif op=="shr": value=a>>(b&(bits-1))
            regs[ins[1]]=value&mask
    raise ElfError("validated program did not return")


def emit_c(program):
    validate(program)
    bits=program["bits"]; argc=program["args"]; code=program["code"]
    t=f"uint{bits}_t"
    v2=program["schema"]==SCHEMA_V2
    limit=V2_REGS if v2 else MAX_REGS
    mtype,msize=("uint8_t",MAX_BYTES) if v2 else (t,MAX_SLOTS)
    params=", ".join(f"{t} a{i}" for i in range(argc)) or "void"
    # Initialize physically to zero to keep diagnostics clean; validator still
    # rejects every possible logically uninitialized use.
    lines=["#include <stdint.h>",f"{t} moonstone_portable({params}) {{",
           f"    {t} r[{limit}] = {{0}};",f"    {mtype} m[{msize}] = {{0}};",
           "    (void)m;"]
    lines += [f"    r[{i}] = a{i};" for i in range(argc)]
    targets={ins[-1] for ins in code if ins[0] in ("eq","ne","eqz","nez","jmp")}
    for i,ins in enumerate(code):
        if i in targets: lines.append(f"L{i}:")
        op=ins[0]
        if op=="nop": stmt=";"
        elif op=="const": stmt=f"r[{ins[1]}] = UINT{bits}_C({ins[2]});"
        elif op=="mov": stmt=f"r[{ins[1]}] = r[{ins[2]}];"
        elif op=="low32": stmt=f"r[{ins[1]}] = (uint32_t)r[{ins[2]}];"
        elif op=="insert16":
            dst,value,shift,width=ins[1:]
            mask=((1<<width)-1)&~(0xffff<<shift)
            stmt=f"r[{dst}] = (r[{dst}] & UINT64_C({mask})) | UINT64_C({value<<shift});"
        elif op=="memstore":
            off,width,src=ins[1:]
            stmt=" ".join(f"m[{off+j}] = (uint8_t)(r[{src}] >> {8*j});" for j in range(width))
        elif op=="memload":
            dst,off,width=ins[1:]
            value=" | ".join(f"((uint64_t)m[{off+j}] << {8*j})" for j in range(width))
            stmt=f"r[{dst}] = {value};"
        elif op=="store": stmt=f"m[{ins[1]}] = r[{ins[2]}];"
        elif op=="load": stmt=f"r[{ins[1]}] = m[{ins[2]}];"
        elif op=="ret": stmt=f"return r[{ins[1]}];"
        elif op=="jmp": stmt=f"goto L{ins[1]};"
        elif op in ("eq","ne"):
            stmt=f"if (r[{ins[1]}] {'==' if op=='eq' else '!='} r[{ins[2]}]) goto L{ins[3]};"
        elif op in ("eqz","nez"):
            stmt=f"if (r[{ins[1]}] {'==' if op=='eqz' else '!='} 0) goto L{ins[2]};"
        else:
            left=f"r[{ins[2]}]"; right=f"r[{ins[3]}]"
            if op in ("shl","shr"): right=f"({right} & {bits-1}u)"
            # Unsigned integer semantics, explicit 32/64-bit domain.
            stmt=f"r[{ins[1]}] = ({t})({left} {BINARY[op]} {right});"
        lines.append("    "+stmt)
    lines.append("}")
    return "\n".join(lines)+"\n"


ARM64=tuple(f"x{i}" for i in range(8))
X86=("rdi","rsi","rdx","rcx","rax","r8","r9","r10")
ADAPTERS={"arm64":ARM64,"x86_64":X86}


def source_to_ir(source,isa,argc=0):
    """Strict 64-bit register source adapter, no addresses/loads/syscalls."""
    require(isa in ADAPTERS, "unsupported 64-bit source ISA")
    require(len(source.encode("utf-8"))<=16*1024,"source exceeds limit")
    names=ADAPTERS[isa]; code=[]; labels={}; fixups=[]
    # Scratch r7 reserved for translating immediates: it is unavailable to source.
    # r6 is available. ABI input positions are r0..r3 in each map.
    def register(token):
        require(token in names[:7],f"unsupported register {token}")
        return names.index(token)
    def operand(token,op):
        if token in names[:7]: return register(token)
        prefix="#" if isa=="arm64" else ""
        require(token.startswith(prefix),"invalid immediate prefix")
        txt=token[len(prefix):]
        require(re.fullmatch(r"(?:[0-9]{1,20}|0x[0-9a-f]{1,16})",txt) is not None,"invalid immediate")
        val=int(txt,16 if txt.startswith("0x") else 10)
        if op in ("shl","shr"):
            limit=63
        elif isa=="arm64":
            require(op in ("mov","add","sub"),"ARM64 logical immediates require separate encoding review")
            limit=65535 if op=="mov" else 4095
        else:
            limit=(1<<64)-1 if op=="mov" else (1<<31)-1
        require(val<=limit,"immediate outside conservative encoding subset")
        code.append(["const",7,val]); return 7
    for line_no,raw in enumerate(source.splitlines(),1):
        line=raw.strip().lower()
        if not line: continue
        try:
            if re.fullmatch(r"[a-z][a-z0-9_]{0,31}:", line):
                label=line[:-1]
                require(label not in labels,"duplicate label")
                labels[label]=len(code); continue
            if line=="ret":
                code.append(["ret",0 if isa=="arm64" else 4]); continue
            parts=line.split(None,1); require(len(parts)==2,"unsupported syntax")
            op,rest=parts; fields=[p.strip() for p in rest.split(",")]
            if isa=="arm64" and op in ("cbz","cbnz"):
                require(len(fields)==2,"wrong branch operands")
                code.append(["eqz" if op=="cbz" else "nez",register(fields[0]),None])
                fixups.append((len(code)-1,fields[1])); continue
            if op==("b" if isa=="arm64" else "jmp"):
                require(len(fields)==1,"wrong jump operands")
                code.append(["jmp",None]); fixups.append((len(code)-1,fields[0])); continue
            normalized={"orr":"or","eor":"xor","lsl":"shl","lsr":"shr","sal":"shl"}.get(op,op)
            allowed={"mov","add","sub","mul","and","orr","eor","lsl","lsr"} if isa=="arm64" else {"mov","add","sub","and","or","xor","shl","sal","shr"}
            require(op in allowed,"unsupported instruction/flags/ABI semantics")
            require(len(fields)==(2 if normalized=="mov" or isa=="x86_64" else 3),"wrong operand count")
            dest=register(fields[0])
            if normalized=="mov":
                source_register=operand(fields[1],"mov")
                code.append(["mov",dest,source_register])
            else:
                left=dest if isa=="x86_64" else register(fields[1])
                token=fields[-1]
                if isa=="x86_64" and normalized in ("shl","shr"):
                    require(token not in names,"variable x86 shifts outside subset")
                if isa=="arm64" and normalized=="mul":
                    require(token in names[:7],"ARM64 multiply requires register")
                right=operand(token,normalized)
                code.append([normalized,dest,left,right])
        except ElfError as e:
            raise ElfError(f"line {line_no}: {e}") from e
    for idx,label in fixups:
        require(label in labels,"unknown branch label")
        code[idx][-1]=labels[label]
    return validate({"schema":SCHEMA,"bits":64,"args":argc,"code":code})


def parse_json(text):
    def pairs(items):
        result={}
        for k,v in items:
            require(k not in result,"duplicate JSON key")
            result[k]=v
        return result
    return validate(json.loads(text,object_pairs_hook=pairs))


def output(program,source,out):
    generated=emit_c(program)
    out.mkdir(parents=True,exist_ok=False)
    (out/"portable.c").write_text(generated)
    (out/"program.json").write_text(json.dumps(program,indent=2)+"\n")
    receipt={"source_sha256":hashlib.sha256(source.encode()).hexdigest(),
             "generated_sha256":hashlib.sha256(generated.encode()).hexdigest(),
             "bits":program["bits"],"args":program["args"],"instructions":len(program["code"]),
             "status":"generated_unqualified","native_executed":False}
    (out/"conversion.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return receipt


def prog(bits,argc,code,version=1):
    require(version in (1,2),"unknown IR version")
    return {"schema":SCHEMA_V2 if version==2 else SCHEMA,"bits":bits,"args":argc,"code":code}


FIXTURES=(
    ("wide_wrap",prog(64,2,[["add",2,0,1],["ret",2]]),[2**64-1,3],2),
    ("narrow_wrap",prog(32,2,[["add",2,0,1],["ret",2]]),[2**32-1,3],2),
    ("narrow_memory",prog(32,2,[["store",1,0],["load",2,1],["xor",3,2,1],["ret",3]]),[0xf0,0x33],0xc3),
    ("narrow_branch",prog(32,2,[["eqz",0,3],["add",2,0,1],["jmp",4],["mov",2,1],["ret",2]]),[0,12],12),
    ("bitwise",prog(64,2,[["xor",2,0,1],["and",3,0,1],["or",4,2,3],["ret",4]]),[0xf000,0x00f0],0xf0f0),
    ("shift_mask",prog(64,2,[["shl",2,0,1],["ret",2]]),[3,65],6),
    ("logical_right",prog(64,2,[["shr",2,0,1],["ret",2]]),[2**63,63],1),
    ("mul",prog(64,2,[["mul",2,0,1],["ret",2]]),[2**63,3],2**63),
    ("memory",prog(64,2,[["store",3,0],["load",2,3],["sub",3,2,1],["ret",3]]),[11,17],2**64-6),
    ("branch_equal",prog(64,2,[["eq",0,1,3],["const",2,9],["jmp",4],["const",2,4],["ret",2]]),[7,7],4),
    ("branch_other",prog(64,2,[["eq",0,1,3],["const",2,9],["jmp",4],["const",2,4],["ret",2]]),[7,8],9),
    ("arm64_adapter",source_to_ir("add x0,x0,x1\ncbz x0,zero\nsub x0,x0,#1\nret\nzero:\nmov x0,#7\nret","arm64",2),[2**64-1,1],7),
    ("x86_adapter",source_to_ir("mov rax,rdi\nadd rax,rsi\nshr rax,1\nret","x86_64",2),[40,2],21),
)


def harness(program,args):
    bits=program["bits"]; t=f"uint{bits}_t"
    params=", ".join([t]*program["args"]) or "void"
    vals=", ".join(f"UINT{bits}_C({a})" for a in args)
    return f'#include <stdint.h>\n#include <inttypes.h>\n#include <stdio.h>\n{t} moonstone_portable({params});\nint main(void) {{ printf("%" PRIu{bits} "\\n",moonstone_portable({vals})); return 0; }}\n'


def qualify(out,cc="cc"):
    compiler=shutil.which(cc); require(compiler,"C compiler missing")
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for name,program,args,expected in FIXTURES:
        require(evaluate(program,args)==expected,"reference fixture mismatch")
        for optimization in ("O0","O2"):
            case=out/f"{name}-{optimization}"
            receipt=output(program,json.dumps(program),case)
            (case/"harness.c").write_text(harness(program,args))
            build=run_command([compiler,"-std=c11","-Wall","-Wextra","-Werror","-"+optimization,
                               "portable.c","harness.c","-o","fixture"],case)
            run=run_command([str((case/"fixture").resolve())],case) if build["exit_code"]==0 else None
            passed=bool(run and run["exit_code"]==0 and run["stdout"].strip()==str(expected))
            rows.append({"case":name,"optimization":optimization,"expected":expected,"passed":passed,
                         "build":build,"run":run,"conversion":receipt})
    summary={"kind":"moonstone_portir_qualification","synthetic_only":True,
             "passed":sum(r["passed"] for r in rows),"failed":sum(not r["passed"] for r in rows),"cases":rows}
    (out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(f"{summary['passed']}/{len(rows)} portable IR native rebuilds passed")
    return int(bool(summary["failed"]))


def cross_harness(bits,target):
    count=bits//8
    if target=="arm64":
        store="str x0, [sp]" if bits==64 else "str w0, [sp]"
        return f""".text
.global _start
_start:
    bl moonstone_fixture
    sub sp, sp, #16
    {store}
    mov x0, #1
    mov x1, sp
    mov x2, #{count}
    mov x8, #64
    svc #0
    mov x0, #0
    mov x8, #93
    svc #0
"""
    require(bits==32,"ARM32 cross qualification currently 32-bit only")
    return """.syntax unified
.arm
.arch armv7-a
.text
.global _start
_start:
    bl moonstone_fixture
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
"""


def qualify_cross(out):
    compiler=shutil.which("clang-21")
    linker=shutil.which("ld.lld-21") or shutil.which("ld.lld")
    qemus={"arm64":shutil.which("qemu-aarch64"),"arm32":shutil.which("qemu-arm")}
    require(compiler and linker and all(qemus.values()),"clang-21, lld-21 and QEMU user tools required")
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    for name,p,args,expected in FIXTURES:
        bits=p["bits"]
        for target,triple in (("arm64","aarch64-linux-gnu"),("arm32","armv7-linux-gnueabi")):
            if target=="arm32" and bits!=32: continue
            case=out/f"{name}-{target}";receipt=output(p,json.dumps(p),case)
            t=f"uint{bits}_t";params=", ".join([t]*p["args"]) or "void"
            vals=", ".join(f"UINT{bits}_C({a})" for a in args)
            (case/"fixture.c").write_text(f"#include <stdint.h>\n{t} moonstone_portable({params});\n{t} moonstone_fixture(void) {{ return moonstone_portable({vals}); }}\n")
            (case/"start.S").write_text(cross_harness(bits,target))
            build=run_command([compiler,"--target="+triple,"--ld-path="+linker,"-ffreestanding",
                               "-fno-stack-protector","-fno-builtin","-O2","-nostdlib","-static",
                               "-Wl,-e,_start","start.S","portable.c","fixture.c","-o","fixture"],case)
            run=None
            if build["exit_code"]==0:
                child=subprocess.run([qemus[target],str((case/"fixture").resolve())],
                                     cwd=case,capture_output=True,timeout=20)
                run={"exit_code":child.returncode,"stdout_hex":child.stdout.hex(),
                     "stderr":child.stderr.decode("utf-8","replace")}
            passed=bool(run and run["exit_code"]==0 and run["stdout_hex"]==expected.to_bytes(bits//8,"little").hex())
            rows.append({"case":name,"target":target,"bits":bits,"expected":expected,"passed":passed,
                         "build":build,"run":run,"conversion":receipt})
    summary={"kind":"moonstone_portir_cross_qualification","synthetic_only":True,
             "passed":sum(r["passed"] for r in rows),"failed":sum(not r["passed"] for r in rows),"cases":rows}
    (out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(f"{summary['passed']}/{len(rows)} portable IR cross rebuilds passed")
    return int(bool(summary["failed"]))


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    sub=ap.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("convert"); p.add_argument("--from",dest="isa",choices=("ir",*ADAPTERS),required=True)
    p.add_argument("--args",type=int,default=0); p.add_argument("--source",type=Path,required=True)
    p.add_argument("--out",type=Path,required=True)
    q=sub.add_parser("qualify"); q.add_argument("--out",type=Path,required=True)
    q.add_argument("--cross-out",type=Path)
    a=ap.parse_args()
    try:
        if a.cmd=="qualify":
            status=qualify(a.out.resolve())
            if a.cross_out is not None:
                status |= qualify_cross(a.cross_out.resolve())
            return status
        text=read_source(a.source)
        program=parse_json(text) if a.isa=="ir" else source_to_ir(text,a.isa,a.args)
        print(json.dumps(output(program,text,a.out),indent=2)); return 0
    except (OSError,ValueError,RecursionError,subprocess.TimeoutExpired) as e:
        print(f"error: {e}",file=sys.stderr); return 1


if __name__=="__main__":
    sys.exit(main())
