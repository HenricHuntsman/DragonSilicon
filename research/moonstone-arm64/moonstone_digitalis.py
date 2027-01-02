#!/usr/bin/env python3
"""Pinned, opt-in Digitalis/Berberis integration and Moonstone qualification.

No sync, install, mount, root, device or flash operations. No external guest input
is executable; only built-in synthetic fixtures. Static inspection is not boot.
"""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import struct
import subprocess
import xml.etree.ElementTree as ET

import moonstone_binary_ir as arm
from moonstone_lab import ELF64, PH64, BASE, ENTRY, OFFSET, words

LOCK_PATH = Path(__file__).with_name("digitalis-lock.json")
HEX = re.compile(r"[0-9a-f]{40}")
SHA256 = re.compile(r"[0-9a-f]{64}")
MACHINE = {"aarch64":183,"x86_64":62,"riscv64":243}
RUNNERS = {"digitalis":"berberis_program_runner_arm64","berberis":"berberis_program_runner_riscv64"}
MAX_FILE = 512*1024*1024

def require(value,msg):
    if not value: raise ValueError(msg)

def lock():
    obj=json.loads(LOCK_PATH.read_text())
    require(obj["schema"]==1,"unknown lock schema")
    require(len({p["path"] for p in obj["projects"]})==len(obj["projects"]),"duplicate project")
    for p in obj["projects"]:
        require(HEX.fullmatch(p["commit"]) and re.fullmatch(r"[A-Za-z0-9_]+",p["name"]),"invalid project pin")
        safe_relative(p["path"])
    for b in obj["blobs"]:
        safe_relative(b["path"]);require(HEX.fullmatch(b["sha"]),"invalid blob pin")
    require(len(set(obj["artifacts"]))==len(obj["artifacts"]),"duplicate artifact")
    for name in obj["artifacts"]:
        safe_relative(name);require(name.startswith("system/"),"artifact outside system")
    return obj

def safe_relative(path):
    pp=PurePosixPath(path)
    require(not pp.is_absolute() and pp.parts and ".." not in pp.parts and "\\" not in path and str(pp)==path,"unsafe relative path")
    return pp

def local_file(root,name):
    pp=safe_relative(name);require(root.is_dir() and root.resolve()==root.absolute(),"unsafe source root");current=root
    for part in pp.parts:
        current=current/part
        require(not current.is_symlink(),"symlink refused: "+name)
    require(current.is_file() and 0<current.stat().st_size<=MAX_FILE,"missing/empty/oversize file: "+name)
    return current

def sha(path,kind="sha256"):
    h=hashlib.new(kind);n=path.stat().st_size
    if kind=="sha1":h.update(b"blob "+str(n).encode()+b"\0")
    total=0
    with path.open("rb") as f:
        while b:=f.read(1024*1024):
            total+=len(b);require(total<=MAX_FILE,"file exceeds bound");h.update(b)
    require(total==n,"file changed while hashing")
    return h.hexdigest()

def elf_header(path):
    with path.open("rb") as f: data=f.read(64)
    require(len(data)==64 and data[:7]==b"\x7fELF\x02\x01\x01","not little-endian ELF64")
    etype,machine,version=struct.unpack_from("<HHI",data,16)
    require(etype in (2,3) and version==1 and struct.unpack_from("<H",data,52)[0]==64,"unsupported ELF")
    return machine,etype

def make_manifest(data):
    # AOSP-only base manifest, not a second overlay on Digitalis' own manifest.
    root=ET.Element("manifest")
    ET.SubElement(root,"remote",name="dragonhub-digitalis-pinned",fetch="https://github.com/DigitalisX64/")
    for p in data["projects"]:
        if "replaces" in p:
            ET.SubElement(root,"remove-project",name=p["replaces"],path=p["path"])
        ET.SubElement(root,"project",name=p["name"],path=p["path"],remote="dragonhub-digitalis-pinned",revision=p["commit"])
    ET.indent(root);return ET.tostring(root,encoding="unicode",xml_declaration=True)+"\n"

def capture(argv,cwd,timeout=10):
    try:
        p=subprocess.run([str(a) for a in argv],cwd=cwd,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                         check=False,timeout=timeout,env={k:v for k,v in os.environ.items() if k not in ("LD_PRELOAD","LD_AUDIT")})
        return p.returncode,p.stdout,p.stderr
    except (OSError,subprocess.TimeoutExpired) as e:
        return None,b"",str(e).encode()

def source_preflight(root,data):
    rows=[]
    for p in data["projects"]:
        target=root/p["path"]
        if not target.is_dir() or target.resolve()!=target.absolute():
            rows.append({"path":p["path"],"status":"BLOCKED_MISSING_OR_SYMLINK"});continue
        rc,actual,_=capture(["git","rev-parse","--show-toplevel"],target)
        rc2,head,_=capture(["git","rev-parse","HEAD"],target)
        rc3,dirty,_=capture(["git","status","--porcelain","--untracked-files=normal"],target,30)
        valid=rc==0 and Path(os.fsdecode(actual.strip()))==target.resolve() and rc2==0 and head.decode(errors="replace").strip()==p["commit"] and rc3==0 and not dirty.strip()
        rows.append({"path":p["path"],"status":"PIN_MATCH_CLEAN" if valid else "BLOCKED_PIN_OR_DIRTY","expected":p["commit"],"actual":head.decode(errors="replace").strip() if rc2==0 else None})
    blobs=[]
    impl=root/"frameworks/libs/binary_translation"
    for b in data["blobs"]:
        try:
            value=sha(local_file(impl,b["path"]),"sha1")
            blobs.append({"path":b["path"],"status":"MATCH" if value==b["sha"] else "MISMATCH","actual":value,"expected":b["sha"]})
        except (ValueError,OSError) as e:blobs.append({"path":b["path"],"status":"BLOCKED","error":str(e)})
    required=("build/make/core/envsetup.mk","art/Android.bp","bionic/Android.bp","frameworks/libs/native_bridge_support/native_bridge_support.mk")
    dependency_presence={p:(root/p).is_file() for p in required}
    ok=all(x["status"]=="PIN_MATCH_CLEAN" for x in rows) and all(x["status"]=="MATCH" for x in blobs) and all(dependency_presence.values())
    return {"status":"SOURCE_PINS_MATCH_ONLY" if ok else "BLOCKED_SOURCE_PREFLIGHT","projects":rows,"blobs":blobs,
            "dependency_presence":dependency_presence,"full_manifest_verified":False,"build_executed":False}

def artifact_audit(root,data):
    rows=[]
    readelf=shutil.which("readelf")
    for name in data["artifacts"]:
        try:
            p=local_file(root,name);digest=sha(p)
            if name.startswith("system/etc/"):
                row={"path":name,"status":"PRESENT_CONFIG_NOT_VALIDATED","sha256":digest}
            else:
                machine,etype=elf_header(p)
                expected=183 if name.startswith(("system/lib64/arm64/","system/bin/arm64/")) else 62
                row={"path":name,"status":"ARCH_MATCH" if machine==expected else "ARCH_MISMATCH","actual_machine":machine,"expected_machine":expected,"sha256":digest}
                if name.endswith(".so") and etype!=3:row["status"]="WRONG_ELF_TYPE"
                if name=="system/lib64/libberberis_arm64.so":
                    if not readelf:row["status"]="BLOCKED_READELF"
                    else:
                        rc,out,_=capture([readelf,"--wide","--dyn-syms",p],root,20)
                        # Defined, visible symbol only; do not load the shared object.
                        sym=any(len(s:=line.split())>=8 and s[-1].split("@")[0]=="NativeBridgeItf" and s[4] in ("GLOBAL","WEAK") and s[5]=="DEFAULT" and s[6]!="UND" for line in out.decode(errors="replace").splitlines())
                        if rc!=0 or not sym or etype!=3:row["status"]="BRIDGE_EXPORT_MISSING"
            rows.append(row)
        except (OSError,ValueError) as e:rows.append({"path":name,"status":"BLOCKED_ARTIFACT","error":str(e)})
    ok=all(r["status"] in ("ARCH_MATCH","PRESENT_CONFIG_NOT_VALIDATED") for r in rows)
    return {"status":"ARTIFACT_HEADERS_ONLY_PASS" if ok else "BLOCKED_ARTIFACT_AUDIT","rows":rows,"hashes_computed_not_trusted":True,"guest_executed":False,"boot_verified":False}

def riscv_fixture():
    # Original RV64I: a0=6+7; write u64(13) on stack; exit(0).
    def addi(rd,rs,imm):return ((imm&0xfff)<<20)|(rs<<15)|(rd<<7)|0x13
    body=words([addi(10,0,6),addi(11,0,7),(11<<20)|(10<<15)|(10<<7)|0x33,
                addi(2,2,-16),(10<<20)|(2<<15)|(3<<12)|0x23,
                addi(10,0,1),addi(11,2,0),addi(12,0,8),addi(17,0,64),0x73,
                addi(10,0,0),addi(17,0,93),0x73])
    size=OFFSET+len(body);ident=b"\x7fELF\x02\x01\x01\0"+bytes(8)
    eh=ELF64.pack(ident,2,243,1,ENTRY,64,0,0,64,56,1,0,0,0)
    ph=PH64.pack(1,5,0,BASE,BASE,size,size,4096)
    return (eh+ph).ljust(OFFSET,b"\0")+body

def fixture_rows(lane):
    if lane=="digitalis":
        for name,raw,args,expected in arm.FIXTURES:
            yield name,arm.oracle_elf(raw,args),expected
    elif lane=="berberis":yield "rv64i_add_write_exit",riscv_fixture(),13
    else:raise ValueError("unknown lane")

def external_lane(lane,runner,expected_hash,approved,out):
    out.mkdir()
    cases=list(fixture_rows(lane))
    # Produce benign guest fixtures, never execute them unmediated.
    for name,payload,_ in cases:
        p=out/(name+".elf");p.write_bytes(payload);p.chmod(0o700)
    result={"lane":lane,"guest":"aarch64" if lane=="digitalis" else "riscv64",
            "expected_cases":len(cases),"status":"BLOCKED_RUNNER_MISSING","rows":[],"external_executed":False}
    if runner is None:return result
    if not approved:result["status"]="BLOCKED_NOT_APPROVED";return result
    try:
        require(platform.system()=="Linux" and platform.machine()=="x86_64","requires Linux x86-64 host")
        require(runner.is_absolute() and runner.name==RUNNERS[lane] and runner.is_file() and not runner.is_symlink(),"explicit trusted runner path required")
        require(expected_hash and SHA256.fullmatch(expected_hash) and sha(runner)==expected_hash,"trusted runner hash mismatch")
        require(elf_header(runner)[0]==62 and os.access(runner,os.X_OK),"runner not native x86-64 executable")
    except (ValueError,OSError) as e:result.update(status="BLOCKED_RUNNER_IDENTITY",error=str(e));return result
    result["runner_sha256"]=expected_hash
    for name,payload,expected in cases:
        p=out/(name+".elf")
        rc,stdout,stderr=capture([runner,p.resolve()],out,15)
        result["external_executed"]=True
        passed=rc==0 and stdout==struct.pack("<Q",expected)
        result["rows"].append({"case":name,"passed":passed,"returncode":rc,"stdout_hex":stdout[:64].hex(),"expected_hex":struct.pack("<Q",expected).hex(),"stderr":stderr[:1000].decode(errors="replace"),"fixture_sha256":hashlib.sha256(payload).hexdigest()})
    result["status"]="SCOPED_EXTERNAL_PASS" if all(x["passed"] for x in result["rows"]) else "SCOPED_EXTERNAL_FAIL"
    return result

def new_output(path):
    p=path.absolute();require(p.parent.is_dir() and p.parent.resolve()==p.parent,"safe existing output parent required");p.mkdir(mode=0o700);return p

def qualify(out,digitalis=None,digitalis_hash=None,berberis=None,berberis_hash=None,approved=False):
    root=new_output(out)
    rc=arm.qualify(root/"native",cc="cc") if shutil.which("cc") and platform.machine()=="x86_64" and platform.system()=="Linux" else None
    control=json.loads((root/"native"/"qualification.json").read_text()) if rc is not None else None
    lanes=[external_lane("digitalis",digitalis,digitalis_hash,approved,root/"digitalis"),
           external_lane("berberis",berberis,berberis_hash,approved,root/"berberis")]
    result={"schema":1,"scope":"original static fixtures only; external runner identity hash is not build provenance","host":platform.machine(),
      "native_control":{"status":"PASS" if rc==0 else "BLOCKED" if rc is None else "FAIL","passed":control["passed"] if control else 0,"failed":control["failed"] if control else 0},
      "lanes":lanes,"art_jni_qualified":False,"moonstone_boot_verified":False,
      "status":"SCOPED_PASS" if rc==0 and all(x["status"]=="SCOPED_EXTERNAL_PASS" for x in lanes) else "FAILED" if rc not in (0,None) or any(x["status"]=="SCOPED_EXTERNAL_FAIL" for x in lanes) else "INCOMPLETE"}
    (root/"report.json").write_text(json.dumps(result,indent=2)+"\n");return result

def main():
    p=argparse.ArgumentParser(description=__doc__);s=p.add_subparsers(dest="action",required=True)
    s.add_parser("manifest")
    q=s.add_parser("preflight");q.add_argument("--aosp-root",type=Path,required=True)
    q=s.add_parser("audit");q.add_argument("--bundle",type=Path,required=True)
    q=s.add_parser("qualify");q.add_argument("--out",type=Path,required=True);q.add_argument("--approve-external-runners",action="store_true")
    for lane in RUNNERS:q.add_argument("--"+lane+"-runner",type=Path);q.add_argument("--"+lane+"-sha256")
    a=p.parse_args();data=lock()
    try:
        if a.action=="manifest":print(make_manifest(data),end="");return 0
        if a.action=="preflight":r=source_preflight(a.aosp_root.absolute(),data)
        elif a.action=="audit":r=artifact_audit(a.bundle.absolute(),data)
        else:r=qualify(a.out,a.digitalis_runner,a.digitalis_sha256,a.berberis_runner,a.berberis_sha256,a.approve_external_runners)
        print(json.dumps(r,indent=2))
        return 0 if r["status"] in ("SOURCE_PINS_MATCH_ONLY","ARTIFACT_HEADERS_ONLY_PASS","SCOPED_PASS") else 1 if r["status"]=="FAILED" else 2
    except (OSError,ValueError,subprocess.TimeoutExpired) as e:p.exit(2,str(e)+"\n")

if __name__=="__main__":raise SystemExit(main())
