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
from moonstone_lab import ElfError, EM_AARCH64, EM_X86_64, require, run_command


def qualify(out,cc,hash_style="sysv",relro=False,target="x86_64",nm_tool="nm",versioned=False):
    compiler=shutil.which(cc);require(compiler,"C compiler missing")
    require(platform.system()=="Linux" and platform.machine()=="x86_64",
            "this compiler-built ELF fixture requires a Linux x86-64 host")
    require(hash_style in ("sysv","gnu","both") and target in ("x86_64","aarch64"),"invalid qualification target")
    target_flags=[] if target=="x86_64" else ["--target=aarch64-linux-gnu","-fuse-ld=lld",
                    "-Wl,-z,separate-loadable-segments,-z,max-page-size=4096"]
    out.mkdir(parents=True,exist_ok=False)
    (out/"provider.c").write_text("long answer = 42; long func(void) { return answer; }\n")
    (out/"consumer.c").write_text("extern long answer; extern long func(void); long read_answer(void) { return answer + func(); }\n")
    if versioned:
        (out/"provider.map").write_text("MOONSTONE_1 { global: answer; func; local: *; };\n")
    builds=[]
    for name in ("provider","consumer"):
        lib=f"lib{name}.so"
        protection="-z,relro,-z,now" if relro else "-z,norelro"
        cmd=[compiler,*target_flags,"-fPIC","-shared","-nostdlib",
             f"-Wl,--hash-style={hash_style},{protection},-soname,"+lib,name+".c"]
        if versioned and name=="provider":cmd+=["-Wl,--version-script=provider.map"]
        if name=="consumer":cmd+=["-L.","-lprovider"]
        result=run_command(cmd+["-o",lib],out);builds.append(result)
        require(result["exit_code"]==0,"fixture build failed: "+result["stderr"])
    specs={f"lib{n}.so":((out/f"lib{n}.so").read_bytes(),bias)
           for n,bias in (("consumer",0x100000),("provider",0x200000))}
    # Independently extract the addresses from ELF tool output.
    nm=shutil.which(nm_tool);require(nm,"nm missing")
    dump=run_command([nm,"-D","--defined-only","libprovider.so"],out)
    require(dump["exit_code"]==0,"nm failed")
    addresses={line.split()[-1].split("@")[0]:int(line.split()[0],16)+0x200000
               for line in dump["stdout"].splitlines() if len(line.split())==3}
    require({"answer","func"}<=addresses.keys(),"fixture exports missing")
    objects,report=link(specs,"libconsumer.so")
    if versioned:
        require("MOONSTONE_1" in objects["libprovider.so"].version_definitions.values()
                and ("libprovider.so","MOONSTONE_1") in objects["libconsumer.so"].version_requirements.values()
                and all(r["version"]=="MOONSTONE_1" for r in report["relocations"] if r["object"]=="libconsumer.so"),
                "versioned dependency resolution not demonstrated")
    expected_machine=EM_X86_64 if target=="x86_64" else EM_AARCH64
    require(report["machine"]==expected_machine,"unexpected ELF target")
    require(all(o["hash_style"]==hash_style and o["relro_sealed"]==relro
                for o in report["objects"]),"unexpected hash style or RELRO state")
    require(struct.unpack("<q",objects["libprovider.so"].image.read(addresses["answer"],8))[0]==42,
            "provider data mismatch")
    actual={r["value"] for r in report["relocations"] if r["object"]=="libconsumer.so"}
    require(actual=={addresses["answer"],addresses["func"]} and
            all(r["provider"]=="libprovider.so" for r in report["relocations"]),"relocation values mismatch")
    for r in report["relocations"]:
        require(struct.unpack("<Q",objects[r["object"]].image.read(r["address"],8))[0]==r["value"],
                "mapped value mismatch")
    if relro:
        for r in report["relocations"]:
            region,_=objects[r["object"]].image.locate(r["address"],8)
            require(not region.flags&2,"fixture relocation target not sealed by RELRO")
    report.update({"passed":True,"compiler_builds":builds,"nm":dump,"expected_exports":addresses,
                   "target":target,"hash_style":hash_style,"relro":relro,"versioned":versioned})
    (out/"qualification.json").write_text(json.dumps(report,indent=2)+"\n")
    print(f"Real compiler-built ELF linkage passed: {len(report['relocations'])} relocations ({target}, {hash_style}, RELRO={relro})")
    return 0


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True);p.add_argument("--cc",default="cc")
    p.add_argument("--hash-style",choices=["sysv","gnu","both"],default="sysv")
    p.add_argument("--relro",action="store_true")
    p.add_argument("--target",choices=["x86_64","aarch64"],default="x86_64")
    p.add_argument("--nm",default="nm")
    p.add_argument("--versioned",action="store_true")
    a=p.parse_args()
    try:sys.exit(qualify(a.out,a.cc,a.hash_style,a.relro,a.target,a.nm,a.versioned))
    except (OSError,ElfError) as e:
        print(f"error: {e}",file=sys.stderr);sys.exit(1)
