#!/usr/bin/env python3
"""Qualification of original fixed ARM64 relocation fixture only.

Optional OSXCross emits a Darwin object; no SDK downloads, guest execution, or
arbitrary inputs. Linux-native C and a separately selected DragonBridge oracle.
"""
import argparse
import ctypes as C
import hashlib
import json
import shutil
import struct
import subprocess
import sys
from pathlib import Path

from moonstone_binary_ir import oracle_elf
from moonstone_lab import ElfError, require
from moonstone_macho_reloc import convert, normalize
from moonstone_portir import evaluate, harness
from test_moonstone_macho_reloc import fixture, PATCHED

ASM=""".text
.globl _entry
.globl _target
.p2align 2
_entry:
cbz x0, Ladd
b _target
Ladd:
add x0, x0, #7
_target:
ret
"""


def llvm_object(library,out):
    library=Path(library)
    require(library.is_absolute() and library.is_file(),"explicit installed LLVM library required")
    lib=C.CDLL(str(library))
    ptr=C.c_void_p; s=C.c_char_p; i=C.c_int
    def bind(name,result,args):
        f=getattr(lib,name); f.restype=result; f.argtypes=args; return f
    for suffix in ("TargetInfo","Target","TargetMC","AsmPrinter","AsmParser"):
        bind("LLVMInitializeAArch64"+suffix,None,[])()
    context=bind("LLVMContextCreate",ptr,[])()
    mod=ptr(); machine=None
    def check(status,msg):
        if status:
            reason=C.string_at(msg).decode(errors="replace") if msg.value else "LLVM error"
            if msg.value: bind("LLVMDisposeMessage",None,[ptr])(msg)
            raise ElfError(reason)
        if msg.value: bind("LLVMDisposeMessage",None,[ptr])(msg)
    try:
        ir=('module asm "'+ASM.replace("\n","\\0A")+'"\n').encode()
        buf=bind("LLVMCreateMemoryBufferWithMemoryRangeCopy",ptr,[s,C.c_size_t,s])(ir,len(ir),b"alpha028")
        msg=ptr()
        check(bind("LLVMParseIRInContext",i,[ptr,ptr,C.POINTER(ptr)])(context,buf,C.byref(mod),C.byref(msg)),msg)
        triple=b"arm64-apple-macosx11.0.0"; tgt=ptr(); msg=ptr()
        check(bind("LLVMGetTargetFromTriple",i,[s,C.POINTER(ptr),C.POINTER(ptr)])(triple,C.byref(tgt),C.byref(msg)),msg)
        machine=bind("LLVMCreateTargetMachine",ptr,[ptr,s,s,s,i,i,i])(tgt,triple,b"generic",b"",2,0,0)
        require(machine,"LLVM target machine unavailable")
        bind("LLVMSetTarget",None,[ptr,s])(mod,triple)
        msg=ptr()
        check(bind("LLVMTargetMachineEmitToFile",i,[ptr,ptr,s,i,C.POINTER(ptr)])(machine,mod,str(out).encode(),1,C.byref(msg)),msg)
    finally:
        if machine: bind("LLVMDisposeTargetMachine",None,[ptr])(machine)
        if mod.value: bind("LLVMDisposeModule",None,[ptr])(mod)
        bind("LLVMContextDispose",None,[ptr])(context)


def qualify(out,engine,llvm=None,osxcross=None):
    cc=shutil.which("cc"); require(cc,"native compiler required")
    out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    sources=[("synthetic",fixture())]
    if llvm:
        obj=out/"llvm.o"
        llvm_object(llvm,obj)
        sources.append(("llvm",obj.read_bytes()))
    if osxcross:
        tool=Path(osxcross).resolve(strict=True)
        asm=out/"original.s"
        asm.write_text(ASM)
        obj=out/"osxcross.o"
        subprocess.run([str(tool),"-c","-x","assembler",str(asm),"-o",str(obj)],check=True,timeout=60)
        sources.append(("osxcross",obj.read_bytes()))
    engine=engine.resolve(strict=True)
    rows=[]
    for name,source in sources:
        raw,_,relocs=normalize(source)
        require(raw==PATCHED and len(relocs)==1,"unexpected fixed fixture encoding")
        p=out/name
        prog,receipt=convert(source,1,p)
        for value in (0,1,9,65535):
            expected=value or 7
            require(evaluate(prog,[value])==expected,"IR mismatch")
            elf=p/"oracle.elf";elf.write_bytes(oracle_elf(raw,[value]))
            oracle=subprocess.run([str(engine),str(elf)],capture_output=True,timeout=15)
            ok=oracle.returncode==0 and oracle.stdout==struct.pack("<Q",expected)
            (p/"harness.c").write_text(harness(prog,[value]))
            for opt in ("-O0","-O2"):
                subprocess.run([cc,"-std=c11","-Wall","-Wextra","-Werror",opt,"portable.c","harness.c","-o","native"],cwd=p,check=True,timeout=30)
                native=subprocess.run([str(p/"native")],capture_output=True,text=True,timeout=10)
                rows.append({"source":name,"source_sha256":receipt["source_sha256"],"args":[value],
                             "expected":expected,"opt":opt,"native":native.returncode==0 and native.stdout.strip()==str(expected),
                             "dragonbridge":ok,"oracle_exit":oracle.returncode,"oracle_stdout_hex":oracle.stdout.hex()})
    summary={"source_count":len(sources),"native_passed":sum(r["native"] for r in rows),"native_total":len(rows),
             "dragonbridge_passed":sum(r["dragonbridge"] for r in rows[::2]),"dragonbridge_total":len(rows)//2,
             "llvm_requested":bool(llvm),"osxcross_requested":bool(osxcross),
             "dragonbridge_sha256":hashlib.sha256(engine.read_bytes()).hexdigest(),"rows":rows}
    (out/"qualification.json").write_text(json.dumps(summary,indent=2)+"\n")
    print(json.dumps({k:v for k,v in summary.items() if k!="rows"},indent=2))
    return int(not all(r["native"] and r["dragonbridge"] for r in rows))


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--dragonbridge",type=Path,required=True)
    p.add_argument("--llvm-library",type=Path)
    p.add_argument("--osxcross-cc",type=Path)
    a=p.parse_args()
    try:
        return qualify(a.out,a.dragonbridge,a.llvm_library,a.osxcross_cc)
    except (ElfError,OSError,subprocess.SubprocessError) as e:
        print(f"error: {e}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
