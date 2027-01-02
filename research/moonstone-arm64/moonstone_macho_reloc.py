#!/usr/bin/env python3
"""Alpha028: resolve a narrow, checked Mach-O ARM64 BRANCH26 relocation subset.

Only zero-addend B (not BL) to a defined nonweak symbol in the same text section.
Never executes input. Does not implement a full Mach-O linker or dyld.
"""
import argparse
import json
import struct
import sys
from pathlib import Path

from moonstone_lab import ElfError, require, sha
from moonstone_loader import read_regular
from moonstone_macho import extract
from moonstone_binary_ir import convert as lift
from moonstone_universal import select
from moonstone_portir import MAX_OPS


def normalize(data):
    require(len(data) >= 32 and struct.unpack_from("<4I",data)==(0xfeedfacf,0x0100000c,0,1),
            "only baseline thin ARM64 MH_OBJECT supported")
    count,extent,_,reserved=struct.unpack_from("<4I",data,16)
    end=32+extent
    require(reserved==0 and 0<count<=128 and end<=len(data),"invalid header extent")
    pos=32; seen=set(); text=None; symbols=None; segment=None
    for _ in range(count):
        require(pos+8<=end,"truncated command")
        cmd,size=struct.unpack_from("<II",data,pos)
        require(size>=8 and size%8==0 and pos+size<=end and cmd not in seen,"invalid or duplicate command")
        seen.add(cmd)
        if cmd==0x19:
            require(size>=72,"invalid segment")
            _,_,off,length,_,_,nsects,_=struct.unpack_from("<QQQQIIII",data,pos+24)
            require(nsects<=128 and size==72+80*nsects and end<=off<=len(data) and length<=len(data)-off,
                    "invalid segment extent")
            segment=(off,off+length)
            for index in range(nsects):
                at=pos+72+80*index
                name,seg,addr,n,start,align,rel,nr,attrs,*_=struct.unpack_from("<16s16sQQ8I",data,at)
                if name==b"__text".ljust(16,b"\0") and seg==b"__TEXT".ljust(16,b"\0"):
                    require(text is None and attrs&0x80000400 and attrs&255==0,
                            "invalid text")
                    require(0<n<=MAX_OPS*4 and n%4==0 and 2<=align<=15 and start%(1<<align)==0
                            and addr%4==0 and addr+n<=1<<64 and off<=start and start+n<=off+length,"invalid text extent")
                    text=(at,index+1,addr,n,start,rel,nr)
        elif cmd==2:
            require(size==24,"invalid symbol command")
            symbols=struct.unpack_from("<4I",data,pos+8)
        elif cmd==0xb:
            require(size==80,"invalid dynamic symbol command")
        elif cmd==0x32:
            require(size>=24 and size==24+8*struct.unpack_from("<I",data,pos+20)[0],"invalid build command")
        else:
            raise ElfError("unsupported load command")
        pos+=size
    require(pos==end and text is not None,"missing text")
    at,sec,addr,n,start,rel,nr=text
    if not nr:
        raw,off=extract(data)
        return raw,off,[]
    require(symbols is not None and segment is not None and 0<nr<=n//4,"invalid relocation count or absent symbols")
    sym,nsym,strings,nstr=symbols
    require(0<nsym<=4096 and 0<nstr<=1024*1024,"symbol table budget exceeded")
    ranges=[(0,end),segment]
    for off,size in ((rel,8*nr),(sym,16*nsym),(strings,nstr)):
        require(end<=off<=len(data) and size<=len(data)-off and
                all(off+size<=a or b<=off for a,b in ranges),"overlapping or truncated relocation metadata")
        ranges.append((off,off+size))
    patched=bytearray(data)
    rows=[]; used=set()
    for i in range(nr):
        loc,bits=struct.unpack_from("<II",data,rel+8*i)
        require(loc%4==0 and loc+4<=n and loc not in used,"invalid or duplicate relocation site")
        used.add(loc)
        require(bits>>24==0x2d,"only external PC-relative length-4 BRANCH26 supported")
        slot=bits&0xffffff
        require(slot<nsym,"invalid relocation symbol index")
        strx,kind,section,desc,value=struct.unpack_from("<IBBHQ",data,sym+16*slot)
        require(kind in (0x0e,0x0f) and section==sec and desc==0,
                "symbol must be nonweak defined in selected text")
        require(0<strx<nstr and data.find(b"\0",strings+strx,strings+nstr)>=0,"invalid symbol name")
        target=value-addr
        require(0<=target<n and target%4==0,"symbol target outside text")
        word=struct.unpack_from("<I",data,start+loc)[0]
        require(word==0x14000000,"only zero-addend B relocation supported (no BL)")
        delta=target-loc
        require(0<delta<(1<<27),"only forward branch target supported")
        patched_word=word|((delta//4)&0x3ffffff)
        struct.pack_into("<I",patched,start+loc,patched_word)
        rows.append({"type":"ARM64_RELOC_BRANCH26","text_offset":loc,"symbol_index":slot,
                     "target_offset":target,"before":f"{word:08x}","after":f"{patched_word:08x}"})
    # Reuse all existing section guards, after changing only the consumed
    # relocation fields in a private copy. Original input is immutable.
    struct.pack_into("<II",patched,at+56,0,0)
    raw,offset=extract(bytes(patched))
    return raw,offset,rows


def convert(source,argc,out):
    thin,slice_info=select(source)
    raw,off,rows=normalize(thin)
    program,_=lift(raw,argc,out)
    receipt={**slice_info,"source_sha256":sha(source),"slice_sha256":sha(thin),
             "original_text_sha256":sha(thin[off:off+len(raw)]),"patched_text_sha256":sha(raw),
             "text_absolute_offset":slice_info["slice_offset"]+off,
             "relocations":rows,"native_executed":False,"darwin_runtime":False,
             "scope":"forward zero-addend B to text-defined symbol; checked integer leaf"}
    (out/"relocation-source.json").write_text(json.dumps(receipt,indent=2)+"\n")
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
