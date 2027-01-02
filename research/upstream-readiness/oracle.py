"""Original, fixed-fixture upstream ARM64 qualification. No automatic installs."""
from __future__ import annotations
import argparse, ctypes as C, hashlib, importlib.util, json, os, shutil, struct, subprocess
from pathlib import Path

BASE=0x400000
OFFSET=0x1000
ENTRY=BASE+OFFSET
# mov x0,6; mov x1,7; add x0,x0,x1; write uint64 on guest stack; exit(0).
WORDS=(0xd28000c0,0xd28000e1,0x8b010000,0xd10043ff,0xf90003e0,
       0xd2800020,0x910003e1,0xd2800102,0xd2800808,0xd4000001,
       0xd2800000,0xd2800ba8,0xd4000001)
EXPECTED=struct.pack("<Q",13)
MNEMONICS=({"mov","movz"},{"mov","movz"},{"add"},{"sub"},{"str"},{"mov","movz"},{"mov","add"},
           {"mov","movz"},{"mov","movz"},{"svc"},{"mov","movz"},{"mov","movz"},{"svc"})
def fixture():
    body=struct.pack("<"+"I"*len(WORDS),*WORDS)
    size=OFFSET+len(body)
    ident=b"\x7fELF\x02\x01\x01\0"+b"\0"*8
    eh=struct.pack("<16sHHIQQQIHHHHHH",ident,2,183,1,ENTRY,64,0,0,64,56,1,0,0,0)
    ph=struct.pack("<IIQQQQQQ",1,5,0,BASE,BASE,size,size,4096)
    return (eh+ph).ljust(OFFSET,b"\0")+body
def sha(data):return hashlib.sha256(data).hexdigest()
def fresh(path):
    p=Path(path).absolute()
    if p.parent.resolve()!=p.parent or not p.parent.is_dir():raise ValueError("safe existing output parent required")
    p.mkdir(mode=0o700);return p
def check_mnemonics(rows):
    return len(rows)==len(WORDS) and all(row["address"]==ENTRY+i*4 and row["size"]==4 and row["mnemonic"] in MNEMONICS[i] for i,row in enumerate(rows))
def llvm_decode(path):
    p=Path(path)
    if not p.is_absolute() or not p.is_file():raise ValueError("explicit absolute trusted installed LLVM library required")
    lib=C.CDLL(str(p.resolve(strict=True)))
    for suffix in ("TargetInfo","Target","TargetMC","Disassembler"):
        f=getattr(lib,"LLVMInitializeAArch64"+suffix);f.argtypes=[];f.restype=None;f()
    lib.LLVMCreateDisasm.argtypes=[C.c_char_p,C.c_void_p,C.c_int,C.c_void_p,C.c_void_p];lib.LLVMCreateDisasm.restype=C.c_void_p
    lib.LLVMDisasmInstruction.argtypes=[C.c_void_p,C.POINTER(C.c_uint8),C.c_uint64,C.c_uint64,C.c_char_p,C.c_size_t]
    lib.LLVMDisasmInstruction.restype=C.c_size_t
    lib.LLVMDisasmDispose.argtypes=[C.c_void_p];lib.LLVMDisasmDispose.restype=None
    ctx=lib.LLVMCreateDisasm(b"aarch64-linux-gnu",None,0,None,None)
    if not ctx:raise ValueError("LLVM disassembler unavailable")
    rows=[]
    try:
        for i,w in enumerate(WORDS):
            data=(C.c_uint8*4).from_buffer_copy(struct.pack("<I",w));buf=C.create_string_buffer(256)
            n=lib.LLVMDisasmInstruction(ctx,data,4,ENTRY+i*4,buf,256)
            parts=buf.value.decode("ascii","replace").strip().split(None,1)
            rows.append({"address":ENTRY+i*4,"size":n,"mnemonic":parts[0] if parts else "", "text":buf.value.decode("ascii","replace").strip()})
    finally:lib.LLVMDisasmDispose(ctx)
    return {"status":"PASS" if check_mnemonics(rows) else "FAIL","rows":rows,"scope":"instruction lengths/mnemonics only; no execution"}
def capstone_decode():
    import capstone
    arch=getattr(capstone,"CS_ARCH_AARCH64",None)
    if arch is None:arch=capstone.CS_ARCH_ARM64
    cs=capstone.Cs(arch,capstone.CS_MODE_LITTLE_ENDIAN)
    rows=[{"address":i.address,"size":i.size,"mnemonic":i.mnemonic,"text":i.mnemonic+" "+i.op_str} for i in cs.disasm(fixture()[OFFSET:],ENTRY)]
    return {"status":"PASS" if check_mnemonics(rows) else "FAIL","rows":rows,"scope":"independent instruction decode only"}
def lief_inspect(path):
    import lief
    b=lief.parse(str(path))
    ok=b is not None and str(b.header.machine_type).split(".")[-1]=="AARCH64" and b.entrypoint==ENTRY and len(b.segments)==1
    return {"status":"PASS" if ok else "FAIL","scope":"generated ELF header/segment inspection only"}
def qemu_execute(path,tool):
    if not Path(tool).is_absolute():raise ValueError("absolute trusted executable path required")
    proc=subprocess.run([tool,str(path)],cwd=path.parent,capture_output=True,timeout=15,check=False)
    return {"status":"PASS" if proc.returncode==0 and proc.stdout==EXPECTED else "FAIL","returncode":proc.returncode,
            "stdout_hex":proc.stdout[:256].hex(),"expected_hex":EXPECTED.hex(),"stderr":proc.stderr[:1000].decode(errors="replace"),
            "scope":"one original Linux AArch64 syscall fixture, not whole OS or Mach-O"}
def run(out,approved=False,llvm=None):
    root=fresh(out);p=root/"original-aarch64.elf";p.write_bytes(fixture());p.chmod(0o700)
    qemu=shutil.which("qemu-aarch64") or shutil.which("qemu-aarch64-static")
    available={"llvm":bool(llvm),"capstone":importlib.util.find_spec("capstone") is not None,
               "lief":importlib.util.find_spec("lief") is not None,"qemu":bool(qemu)}
    r={"schema":"dragon-silicon-upstream-oracle-v1","fixture_sha256":sha(fixture()),"execution_approved":approved,"lanes":{}}
    for key,fn in [("llvm",lambda:llvm_decode(llvm)),("capstone",capstone_decode),("lief",lambda:lief_inspect(p)),("qemu",lambda:qemu_execute(p,qemu))]:
        if not approved:row={"status":"NOT_APPROVED"}
        elif not available[key]:row={"status":"BLOCKED_NOT_INSTALLED_OR_CONFIGURED"}
        else:
            try:row=fn()
            except (OSError,ValueError,AttributeError,ImportError,RuntimeError,subprocess.TimeoutExpired) as e:row={"status":"FAIL","error":str(e)[:1000]}
        r["lanes"][key]=row
    r["passed"]=sum(x["status"]=="PASS" for x in r["lanes"].values())
    r["failed"]=sum(x["status"]=="FAIL" for x in r["lanes"].values())
    r["blocked"]=sum(x["status"].startswith("BLOCKED") for x in r["lanes"].values())
    r["status"]="PASS_ALL_SCOPED_LANES" if r["passed"]==4 else "FAILED" if r["failed"] else "PARTIAL_OR_NOT_APPROVED"
    (root/"report.json").write_text(json.dumps(r,indent=2)+"\n")
    return r
def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--out",type=Path,required=True)
    p.add_argument("--approve-installed-tools",action="store_true",help="Allow trusted installed libraries/tools to execute only the fixed fixture.")
    p.add_argument("--llvm-library",type=Path)
    a=p.parse_args()
    r=run(a.out,a.approve_installed_tools,a.llvm_library);print(json.dumps(r,indent=2))
    return 0 if r["status"]=="PASS_ALL_SCOPED_LANES" else 1 if r["failed"] else 2
if __name__=="__main__":raise SystemExit(main())
