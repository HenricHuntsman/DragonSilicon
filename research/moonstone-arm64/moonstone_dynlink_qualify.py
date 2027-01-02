#!/usr/bin/env python3
"""Build two trusted freestanding native Linux ELF DSOs; verify modeled linkage."""
import argparse
import json
import platform
import shutil
import struct
import sys
from pathlib import Path

from moonstone_dynlink import link
from moonstone_lab import ElfError, EM_X86_64, require, run_command


def qualify(out,cc):
    compiler=shutil.which(cc);require(compiler,"C compiler missing")
    require(platform.system()=="Linux" and platform.machine()=="x86_64",
            "this real ELF fixture requires Linux x86-64")
    out.mkdir(parents=True,exist_ok=False)
    (out/"provider.c").write_text("long answer = 42; long func(void) { return answer; }\n")
    (out/"consumer.c").write_text("extern long answer; extern long func(void); long read_answer(void) { return answer + func(); }\n")
    builds=[]
    for name in ("provider","consumer"):
        lib=f"lib{name}.so"
        cmd=[compiler,"-fPIC","-shared","-nostdlib",
             "-Wl,--hash-style=sysv,-z,norelro,-soname,"+lib,name+".c"]
        if name=="consumer":cmd+=["-L.","-lprovider"]
        result=run_command(cmd+["-o",lib],out);builds.append(result)
        require(result["exit_code"]==0,"fixture build failed: "+result["stderr"])
    specs={f"lib{n}.so":((out/f"lib{n}.so").read_bytes(),bias)
           for n,bias in (("consumer",0x100000),("provider",0x200000))}
    # Independently extract the addresses from ELF tool output.
    nm=shutil.which("nm");require(nm,"nm missing")
    dump=run_command([nm,"-D","--defined-only","libprovider.so"],out)
    require(dump["exit_code"]==0,"nm failed")
    addresses={line.split()[-1]:int(line.split()[0],16)+0x200000
               for line in dump["stdout"].splitlines() if len(line.split())==3}
    require({"answer","func"}<=addresses.keys(),"fixture exports missing")
    objects,report=link(specs,"libconsumer.so")
    require(report["machine"]==EM_X86_64,"unexpected ELF target")
    require(struct.unpack("<q",objects["libprovider.so"].image.read(addresses["answer"],8))[0]==42,
            "provider data mismatch")
    actual={r["value"] for r in report["relocations"] if r["object"]=="libconsumer.so"}
    require(actual=={addresses["answer"],addresses["func"]} and
            all(r["provider"]=="libprovider.so" for r in report["relocations"]),"relocation values mismatch")
    for r in report["relocations"]:
        require(struct.unpack("<Q",objects[r["object"]].image.read(r["address"],8))[0]==r["value"],
                "mapped value mismatch")
    report.update({"passed":True,"compiler_builds":builds,"nm":dump,"expected_exports":addresses})
    (out/"qualification.json").write_text(json.dumps(report,indent=2)+"\n")
    print(f"Real compiler-built ELF linkage passed: {len(report['relocations'])} relocations")
    return 0


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--cc",default="cc")
    a=p.parse_args()
    try:sys.exit(qualify(a.out,a.cc))
    except (OSError,ElfError) as e:
        print(f"error: {e}",file=sys.stderr);sys.exit(1)
