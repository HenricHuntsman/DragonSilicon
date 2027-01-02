#!/usr/bin/env python3
"""Bounded universal Mach-O object selection and source-only Alpha027 conversion."""
import argparse
import json
import struct
import sys
from pathlib import Path

from moonstone_lab import ElfError, require, sha
from moonstone_loader import MAX_INPUT, read_regular
from moonstone_macho import bridge as thin_bridge

ARM64 = 0x0100000c
X86_64 = 0x01000007
FAT32 = b"\xca\xfe\xba\xbe"
FAT64 = b"\xca\xfe\xba\xbf"
THIN = b"\xcf\xfa\xed\xfe"


def select(data):
    """Validate every slice extent, reject ambiguity, select baseline ARM64."""
    require(isinstance(data, bytes) and 4 <= len(data) <= MAX_INPUT,
            "invalid universal input extent")
    if data[:4] == THIN:
        require(len(data) >= 32 and struct.unpack_from("<II",data,4)==(ARM64,0),
                "thin object is not baseline ARM64")
        return data, {"container":"thin","slice_offset":0,"slice_size":len(data),
                      "slices":1}
    require(data[:4] in (FAT32,FAT64) and len(data)>=8,
            "unsupported universal magic or byte order")
    wide=data[:4]==FAT64
    fmt=">IIQQII" if wide else ">IIIII"
    stride=struct.calcsize(fmt)
    count=struct.unpack_from(">I",data,4)[0]
    require(1<=count<=32 and 8+count*stride<=len(data),"invalid universal table")
    table_end=8+count*stride
    seen=set()
    ranges=[]
    chosen=None
    for i in range(count):
        cpu,sub,offset,size,align,*reserved=struct.unpack_from(fmt,data,8+i*stride)
        require(not reserved or reserved==[0],"nonzero FAT64 reserved field")
        require(cpu in (ARM64,X86_64),"unsupported universal slice architecture")
        require((cpu,sub) not in seen,"duplicate universal architecture")
        seen.add((cpu,sub))
        require(2<=align<=30 and offset%(1<<align)==0,"invalid slice alignment")
        require(table_end<=offset<=len(data) and 32<=size<=len(data)-offset,
                "universal slice outside file")
        require(all(offset+size<=a or b<=offset for a,b in ranges),"overlapping universal slices")
        ranges.append((offset,offset+size))
        require(data[offset:offset+4]==THIN and
                struct.unpack_from("<II",data,offset+4)==(cpu,sub),"slice header mismatch")
        if (cpu,sub)==(ARM64,0):
            chosen=(offset,size)
    require(chosen is not None,"no baseline ARM64 slice")
    off,size=chosen
    return data[off:off+size],{"container":"fat64" if wide else "fat32",
                             "slice_offset":off,"slice_size":size,"slices":count}


def convert(source,argc,out):
    thin, receipt=select(source)
    program, detail=thin_bridge(thin,argc,out)
    receipt.update({"source_sha256":sha(source),"slice_sha256":sha(thin),
                    "text_absolute_offset":receipt["slice_offset"]+detail["text_offset"],
                    "text_sha256":detail["text_sha256"],"status":"generated_unqualified",
                    "native_executed":False,"darwin_runtime":False})
    (out/"universal-source.json").write_text(json.dumps(receipt,indent=2)+"\n")
    return program,receipt


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("object",type=Path)
    p.add_argument("--args",type=int,required=True)
    p.add_argument("--out",type=Path,required=True)
    a=p.parse_args()
    try:
        _,r=convert(read_regular(a.object),a.args,a.out)
        print(json.dumps(r,indent=2))
        return 0
    except (OSError,ElfError) as e:
        print(f"error: {e}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
