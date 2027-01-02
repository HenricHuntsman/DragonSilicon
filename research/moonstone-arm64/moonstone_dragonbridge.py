#!/usr/bin/env python3
"""Qualify original fixed Mach-O fixtures against the separate DragonBridge interpreter.

Never execute arbitrary Mach-O inputs. DragonBridge is an explicit external
dependency, not vendored or linked into the DragonSilicon engine.
"""
import argparse
import hashlib
import json
import platform
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from moonstone_binary_ir import oracle_elf, FIXTURES, RET
from moonstone_lab import ElfError, require, words
from moonstone_portir import evaluate, harness
from moonstone_universal import ARM64, X86_64, convert


def object_fixture(raw,cpu=ARM64,subtype=0):
    start=184
    return (struct.pack("<8I",0xfeedfacf,cpu,subtype,1,1,152,0,0)
            +struct.pack("<II16sQQQQIIII",25,152,b"",0,len(raw),start,len(raw),7,7,1,0)
            +struct.pack("<16s16sQQ8I",b"__text",b"__TEXT",0,len(raw),start,2,0,0,0x80000400,0,0,0)
            +raw)


def fat_fixture(raw,wide=False):
    arm=object_fixture(raw)
    x86=object_fixture(b"\xc3\x90\x90\x90",X86_64,3)
    # Fixed independent slices; align 4096.
    b=bytearray(8192+len(x86))
    b[:8]=struct.pack(">II",0xcafebabf if wide else 0xcafebabe,2)
    fmt=">IIQQII" if wide else ">IIIII"
    for i,(cpu,sub,off,data) in enumerate(((ARM64,0,4096,arm),(X86_64,3,8192,x86))):
        fields=(cpu,sub,off,len(data),12)+( (0,) if wide else () )
        struct.pack_into(fmt,b,8+i*struct.calcsize(fmt),*fields)
        b[off:off+len(data)]=data
    return bytes(b)


def qualify(out,engine,cc="cc"):
    compiler=shutil.which(cc)
    require(compiler,"native C compiler unavailable")
    engine=Path(engine).resolve(strict=True)
    require(engine.is_file(),"DragonBridge executable required")
    out.mkdir(parents=True,exist_ok=False)
    rows=[]
    # Original add probe plus all previous bounded fixtures whose arguments
    # the synthetic ELF wrapper can represent. Every fixture is fixed source.
    probes=[("universal_add",words([0x8b010000,RET]),[20,22],42)]
    probes += [f for f in FIXTURES if all(0<=v<=65535 for v in f[2])]
    for name,raw,args,expected in probes:
        case=out/name
        program,receipt=convert(fat_fixture(raw,wide=True),len(args),case)
        require(evaluate(program,args)==expected,"portable IR mismatch: "+name)
        elf=case/"oracle.elf"
        elf.write_bytes(oracle_elf(raw,args))
        oracle=subprocess.run([str(engine),str(elf.resolve())],capture_output=True,timeout=15)
        oracle_ok=oracle.returncode==0 and oracle.stdout==struct.pack("<Q",expected)
        (case/"harness.c").write_text(harness(program,args))
        for opt in ("-O0","-O2"):
            build=subprocess.run([compiler,"-std=c11","-Wall","-Wextra","-Werror",opt,
                                  "portable.c","harness.c","-o","native"],cwd=case,
                                 capture_output=True,text=True,timeout=30)
            run=subprocess.run([str((case/"native").resolve())],capture_output=True,text=True,timeout=10) if build.returncode==0 else None
            native_ok=bool(run and run.returncode==0 and run.stdout.strip()==str(expected))
            rows.append({"fixture":name,"optimization":opt,"expected":expected,
                         "native_passed":native_ok,"dragonbridge_passed":oracle_ok,
                         "oracle_exit":oracle.returncode,"oracle_stdout_hex":oracle.stdout.hex(),
                         "oracle_stderr":oracle.stderr.decode(errors="replace")[:1000],
                         "build_exit":build.returncode,"build_stderr":build.stderr[:1000],
                         "passed":native_ok and oracle_ok,"source":receipt})
    summary={"host":platform.machine(),"host_os":platform.system(),"synthetic_only":True,
             "dragonbridge_sha256":hashlib.sha256(engine.read_bytes()).hexdigest(),
             "fixtures":len(probes),"native_passed":sum(r["native_passed"] for r in rows),
             "oracle_passed":sum(rows[i]["dragonbridge_passed"] for i in range(0,len(rows),2)),
             "passed":sum(r["passed"] for r in rows),"failed":sum(not r["passed"] for r in rows),
             "cases":rows}
    (out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k!="cases"},indent=2))
    return int(bool(summary["failed"]))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--dragonbridge",required=True,type=Path)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--cc",default="cc")
    a=p.parse_args()
    try:
        return qualify(a.out,a.dragonbridge,a.cc)
    except (OSError,ElfError,subprocess.TimeoutExpired) as e:
        print(f"error: {e}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
