#!/usr/bin/env python3
"""Build only the exact five pinned DragonBridge sources from a local checkout.

A separate external executable, not vendored into or linked with DragonSilicon.
No downloads, dependency installation, arbitrary user source, or shell execution.
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
from pathlib import Path

from moonstone_lab import ElfError, require
from moonstone_loader import read_regular

DRAGONBRIDGE_COMMIT="e5597cd39a972de6b49e0e146f4c74ecf5433f0c"
SOURCES={
    "main.cpp":"614e9c69928bc834ad9e05db17d36378e554d73a",
    "arm64.hpp":"01e4de532510f8d6559af03226291da052eab7c1",
    "interp.hpp":"a091b38ea76cd83973ccbab2636e73158321ba2c",
    "syscall.hpp":"b2a8a712c0eef0288154875ceba74450eed2d928",
    "elf.hpp":"b87263b08d925de1732abab458ac3459e431a879",
}


def git_blob(data):
    return hashlib.sha1(b"blob "+str(len(data)).encode()+b"\0"+data).hexdigest()


def verified_sources(root):
    source={}
    for name,expected in SOURCES.items():
        data=read_regular(root/"src"/name)
        require(git_blob(data)==expected,"DragonBridge source mismatch: "+name)
        source[name]=data
    return source


def build(root,out,cxx="c++"):
    compiler=shutil.which(cxx)
    require(compiler,"C++ compiler unavailable")
    sources=verified_sources(root)
    out.mkdir(parents=True,exist_ok=False)
    src=out/"src"
    src.mkdir()
    for name,data in sources.items():
        (src/name).write_bytes(data)
    binary=out/"dragonbridge"
    proc=subprocess.run([compiler,"-std=c++17","-O1","-Wall","-Wextra","-Isrc","src/main.cpp",
                         "-o","dragonbridge"],cwd=out,capture_output=True,text=True,timeout=120)
    (out/"build.log").write_text(proc.stdout+proc.stderr)
    receipt={"source_commit":DRAGONBRIDGE_COMMIT,"source_blobs":SOURCES,"exit_code":proc.returncode,
             "binary_sha256":hashlib.sha256(binary.read_bytes()).hexdigest() if proc.returncode==0 else None}
    (out/"build.json").write_text(json.dumps(receipt,indent=2)+"\n")
    require(proc.returncode==0,"DragonBridge compilation failed (see build.log)")
    return receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--source",required=True,type=Path)
    p.add_argument("--out",required=True,type=Path)
    p.add_argument("--cxx",default="c++")
    a=p.parse_args()
    try:
        print(json.dumps(build(a.source,a.out,a.cxx),indent=2))
        return 0
    except (OSError,ElfError,subprocess.TimeoutExpired) as e:
        print(f"error: {e}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
