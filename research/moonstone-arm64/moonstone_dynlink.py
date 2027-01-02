#!/usr/bin/env python3
"""Conservative, non-executing ELF64 linker for explicit AArch64 or x86-64 objects.

No filesystem library search, native mappings, interpreter, constructors, TLS,
symbol versioning, interposition, IFUNC or general Android namespace semantics.
"""
from __future__ import annotations

import argparse
import json
import re
import struct
import sys
from dataclasses import dataclass, field
from pathlib import Path

from moonstone_lab import ELF64, PH64, ELF_MAGIC, EM_AARCH64, EM_X86_64, ElfError, require, sha
from moonstone_loader import (GuestImage, Region, PAGE, PF_R, PF_W, PF_X, MAX_INPUT,
                              MAX_MEMORY, MAX_RELOCS, MAX_DYNAMIC, DYN, RELA,
                              checked_address, round_up, read_regular)

MAX_OBJECTS = 32
MAX_SYMBOLS = 16384
MAX_STRINGS = 256 * 1024
MAX_VA = 1 << 64
PT_LOAD, PT_DYNAMIC, PT_INTERP, PT_TLS = 1, 2, 3, 7
PT_RELRO, PT_STACK = 0x6474e552, 0x6474e551
PT_GNU_PROPERTY = 0x6474e553
DT_NEEDED, DT_HASH, DT_STRTAB, DT_SYMTAB, DT_RELA, DT_RELASZ, DT_RELAENT = 1, 4, 5, 6, 7, 8, 9
DT_STRSZ, DT_SYMENT, DT_SONAME, DT_PLTSZ, DT_PLTREL, DT_JMPREL = 10, 11, 14, 2, 20, 23
DT_RELR, DT_RELRSZ, DT_RELRENT = 36, 35, 37
DT_ANDROID_RELA, DT_ANDROID_RELASZ = 0x60000011, 0x60000012
DT_RELACOUNT, DT_FLAGS, DT_FLAGS_1 = 0x6ffffff9, 30, 0x6ffffffb
DT_GNU_HASH = 0x6ffffef5
SH64 = struct.Struct("<IIQQQQIIQQ")
SYMBOL = struct.Struct("<IBBHQQ")
RELOC = {EM_AARCH64: (1027, 257, 1025, 1026), EM_X86_64: (8, 1, 6, 7)}
ALLOWED = {DT_NEEDED, DT_HASH, DT_GNU_HASH, DT_STRTAB, DT_SYMTAB, DT_RELA, DT_RELASZ, DT_RELAENT,
           DT_STRSZ, DT_SYMENT, DT_SONAME, DT_PLTSZ, DT_PLTREL, DT_JMPREL,
           DT_RELR, DT_RELRSZ, DT_RELRENT, DT_ANDROID_RELA, DT_ANDROID_RELASZ,
           DT_RELACOUNT, DT_FLAGS, DT_FLAGS_1, 3, 24}  # PLTGOT, BIND_NOW


def valid_name(name):
    return isinstance(name, str) and re.fullmatch(r"[a-zA-Z0-9_.+-]{1,255}", name) is not None and name not in (".","..")


def packed_rela(data):
    """Decode bounded Android APS2 RELA groups; no writes or execution."""
    require(data.startswith(b"APS2"), "invalid APS2 signature")
    require(len(data) <= MAX_INPUT, "APS2 byte budget exceeded")
    cursor = 4
    def signed():
        nonlocal cursor
        value = 0
        for i in range(10):
            require(cursor < len(data), "truncated APS2 SLEB128")
            byte = data[cursor]; cursor += 1
            value |= (byte & 127) << (7*i)
            if byte < 128:
                if byte & 64:
                    value -= 1 << (7*(i+1))
                require(-(1<<63) <= value < (1<<63), "APS2 SLEB128 overflow")
                return value
        raise ElfError("APS2 SLEB128 too long")
    count, offset = signed(), signed()
    require(0 <= count <= MAX_RELOCS and 0 <= offset < MAX_VA, "invalid APS2 header")
    result = []
    addend = 0
    while len(result) < count:
        size, flags = signed(), signed()
        require(0 < size <= count-len(result) and 0 <= flags <= 15 and
                not (flags & 4 and not flags & 8), "invalid APS2 group")
        delta = signed() if flags & 2 else None
        info = signed() if flags & 1 else None
        if flags & 8:
            if flags & 4:
                addend += signed()
        else:
            addend = 0
        for _ in range(size):
            offset += delta if delta is not None else signed()
            rinfo = info if info is not None else signed()
            if flags & 8 and not flags & 4:
                addend += signed()
            require(0 <= offset < MAX_VA and 0 <= rinfo < MAX_VA and
                    -(1<<63) <= addend < (1<<63), "APS2 relocation overflow")
            result.append((offset, rinfo, addend))
    require(cursor == len(data), "trailing APS2 bytes")
    return result


@dataclass
class Sym:
    name: str
    bind: int
    kind: int
    visibility: int
    defined: bool
    value: int
    size: int


@dataclass
class Obj:
    name: str
    machine: int
    source_hash: str
    image: GuestImage
    needed: list
    symbols: list
    tags: dict
    relro: tuple | None
    properties: list = field(default_factory=list)
    hash_style: str = ""

    def read(self, address, size):
        return self.image.read(checked_address(self.image.bias, address), size, PF_R, True)


def gnu_hash(name):
    value=5381
    for byte in name.encode("ascii"):
        value=(value*33+byte)&0xffffffff
    return value


def section_symbol_count(source, obj):
    """For empty GNU hash, require an independently bounded SHT_DYNSYM extent.

    A GNU hash with no buckets can omit undefined symbols from its count.
    A fully stripped, GNU-only object with no reliable extent is refused.
    """
    _,_,_,_,_,_,shoff,_,_,_,_,shentsize,shnum,_=ELF64.unpack_from(source)
    require(0<shnum<=16384 and shentsize==SH64.size and
            ELF64.size<=shoff<=len(source)-shnum*SH64.size,
            "empty GNU hash needs bounded DYNSYM section or SysV hash")
    matches=[]
    for i in range(shnum):
        _,typ,flags,va,off,size,_,_,_,entsize=SH64.unpack_from(source,shoff+i*SH64.size)
        if typ==11 and va==obj.tags[DT_SYMTAB]:
            require(flags&2 and entsize==SYMBOL.size and size%SYMBOL.size==0 and
                    0<size<=MAX_SYMBOLS*SYMBOL.size and off<=len(source)-size and
                    source[off:off+size]==obj.read(va,size),"inconsistent DYNSYM section")
            matches.append(size//SYMBOL.size)
    require(len(matches)==1,"empty GNU hash needs unique DYNSYM section")
    return matches[0]


def gnu_extent(obj,source,sysv_count):
    base=obj.tags[DT_GNU_HASH]
    nb,first,bloom_count,shift=struct.unpack("<IIII",obj.read(base,16))
    require(base%8==0 and 0<nb<=MAX_SYMBOLS and 0<first<=MAX_SYMBOLS and
            0<bloom_count<=MAX_SYMBOLS and bloom_count&(bloom_count-1)==0 and shift<32,
            "invalid GNU hash header")
    blooms=struct.unpack("<"+"Q"*bloom_count,obj.read(base+16,8*bloom_count))
    buckets=struct.unpack("<"+"I"*nb,obj.read(base+16+8*bloom_count,4*nb))
    chain_base=base+16+8*bloom_count+4*nb
    starts=sorted((index,bucket) for bucket,index in enumerate(buckets) if index)
    if not starts:
        count=sysv_count if sysv_count is not None else section_symbol_count(source,obj)
        require(first<=count,"empty GNU hash symbol offset exceeds table")
        return count,(first,blooms,shift,nb,{})
    require(starts[0][0]==first,"GNU hash chain gap at first symbol")
    chains={}
    cursor=first
    for start,bucket in starts:
        require(start==cursor,"overlapping or noncontiguous GNU hash buckets")
        while True:
            require(cursor<MAX_SYMBOLS and (sysv_count is None or cursor<sysv_count),
                    "GNU hash chain exceeds symbol budget")
            word=struct.unpack("<I",obj.read(chain_base+4*(cursor-first),4))[0]
            chains[cursor]=(bucket,word)
            cursor+=1
            if word&1:break
    require(sysv_count is None or cursor==sysv_count,"GNU/SysV symbol count mismatch")
    return cursor,(first,blooms,shift,nb,chains)


def validate_gnu(symbols,metadata):
    first,blooms,shift,nb,chains=metadata
    for i,sym in enumerate(symbols):
        exported=sym.defined and sym.bind in (1,2) and sym.visibility==0
        if i not in chains:
            require(not exported,"visible definition omitted from GNU hash")
            continue
        require(i>=first and exported,"non-exported symbol in GNU hash chain")
        bucket,word=chains[i]
        h=gnu_hash(sym.name)
        bits=(1<<(h%64))|(1<<((h>>shift)%64))
        require(h%nb==bucket and h&~1==word&~1 and
                blooms[(h//64)%len(blooms)]&bits==bits,
                "GNU hash chain or bloom disagrees with symbol")


def parse_object(name, source, bias, memory_budget=MAX_MEMORY):
    require(valid_name(name) and isinstance(source, bytes) and ELF64.size <= len(source) <= MAX_INPUT,
            "invalid object name or input size")
    require(type(bias) is int and 0 <= bias < MAX_VA and bias % PAGE == 0, "invalid load bias")
    ident, etype, machine, version, entry, phoff, _, flags, ehsize, phentsize, phnum, *_ = ELF64.unpack_from(source)
    require(ident[:7] == ELF_MAGIC + b"\x02\x01\x01" and etype == 3 and machine in RELOC and
            version == 1 and flags == 0 and ehsize == ELF64.size and phentsize == PH64.size and
            0 < phnum <= 256 and ELF64.size <= phoff <= len(source)-phnum*PH64.size,
            "unsupported ELF64 object header")
    headers = [PH64.unpack_from(source, phoff+i*PH64.size) for i in range(phnum)]
    regions, ranges, loads = [], [], []
    for typ, prot, off, va, _, filesz, memsz, align in sorted(headers, key=lambda h:h[3]):
        require(typ not in (PT_INTERP,PT_TLS), "interpreter or TLS requires full runtime")
        require(typ in (0,PT_LOAD,PT_DYNAMIC,PT_RELRO,PT_STACK,4,6,0x6474e550,PT_GNU_PROPERTY),
                "unsupported program header")
        if typ == PT_STACK:
            require(not prot & PF_X, "executable stack refused")
        if typ != PT_LOAD:
            continue
        require(memsz > 0 and filesz <= memsz <= MAX_MEMORY and off <= len(source) and
                filesz <= len(source)-off and prot & ~7 == 0 and not (prot & PF_W and prot & PF_X),
                "invalid LOAD or writable executable segment")
        require(align in (0,1) or align & (align-1) == 0 and va%align == off%align and bias%align == 0,
                "invalid LOAD alignment")
        require(va % PAGE == off % PAGE, "LOAD page offset mismatch")
        start = checked_address(bias,va)
        end = start + memsz
        require(end <= MAX_VA and sum(len(r.data) for r in regions)+memsz <= memory_budget,
                "object mapping exceeds limit")
        lo,hi = start & -PAGE,round_up(end)
        require(not ranges or lo >= ranges[-1][1], "overlapping LOAD pages")
        ranges.append((lo,hi))
        data = bytearray(memsz); data[:filesz] = source[off:off+filesz]
        regions.append(Region(start,prot,filesz,data)); loads.append((off,va,filesz))
    require(regions, "object has no LOAD segments")
    image = GuestImage(regions, checked_address(bias,entry) if entry else 0, bias)
    if entry:
        image.locate(image.entry, 4 if machine == EM_AARCH64 else 1, PF_X, True)
    if machine == EM_AARCH64:
        require(entry % 4 == 0, "unaligned ARM64 entry")
    dynamics = [h for h in headers if h[0]==PT_DYNAMIC]
    require(len(dynamics)==1, "exactly one dynamic table required")
    _,_,off,va,_,size,memsz,_ = dynamics[0]
    require(0 < size <= memsz and size%DYN.size==0 and size//DYN.size<=MAX_DYNAMIC and
            sum(lva<=va and va+size<=lva+lsz and loff+va-lva==off for loff,lva,lsz in loads)==1,
            "invalid dynamic mapping")
    tags, needed_offsets = {}, []
    terminated=False
    for tag,val in DYN.iter_unpack(image.read(checked_address(bias,va),size,PF_R,True)):
        if tag==0:
            terminated=True; break
        require(tag in ALLOWED, f"unsupported dynamic tag {tag:#x}")
        if tag==DT_NEEDED:
            needed_offsets.append(val); continue
        require(tag not in tags,"duplicate dynamic tag")
        tags[tag]=val
    require(terminated and tags.get(DT_FLAGS,0)&~8==0 and tags.get(DT_FLAGS_1,0)&~0x08000001==0,
            "unsupported flags or missing dynamic terminator")
    obj=Obj(name,machine,sha(source),image,[],[],tags,None)
    # GNU property notes describe runtime ISA/security contracts. This
    # non-executing reference linker records recognized contracts rather than
    # claiming CET/BTI/PAC enforcement or native eligibility.
    props=[h for h in headers if h[0]==PT_GNU_PROPERTY]
    require(len(props)<=1,"duplicate GNU property program header")
    if props:
        _,prot,off,va,_,size,memsz,align=props[0]
        require(prot==PF_R and align==8 and off%8==0 and va%8==0 and
                16<=size==memsz<=4096 and size%8==0 and
                sum(lva<=va and va+size<=lva+lsz and loff+va-lva==off
                    for loff,lva,lsz in loads)==1,"invalid GNU property mapping")
        note=obj.read(va,size)
        namesz,descsz,typ=struct.unpack_from("<III",note)
        require(namesz==4 and typ==5 and note[12:16]==b"GNU\0" and
                descsz==size-16 and descsz>0,"invalid GNU property note")
        masks=({0xc0000002:3,0xc0008002:15,0xc0010002:15}
               if machine==EM_X86_64 else {0xc0000000:7})
        cursor=16; last=-1
        while cursor<len(note):
            require(cursor+16<=len(note),"truncated GNU property")
            key,length,value,pad=struct.unpack_from("<IIII",note,cursor)
            require(key>last and key in masks and length==4 and
                    value&~masks[key]==0 and pad==0,"unsupported GNU property")
            obj.properties.append({"type":key,"bits":value,"enforced":False})
            last=key;cursor+=16
    fields={DT_STRTAB,DT_STRSZ,DT_SYMTAB,DT_SYMENT}
    require(fields.issubset(tags) and tags[DT_SYMENT]==SYMBOL.size and
            0 < tags[DT_STRSZ] <= MAX_STRINGS and (DT_HASH in tags or DT_GNU_HASH in tags),
            "bounded dynamic hash and symbol/string tables required")
    strings=obj.read(tags[DT_STRTAB],tags[DT_STRSZ])
    require(strings[0]==0 and strings[-1]==0,"invalid ELF string table")
    def string(index):
        require(0<=index<len(strings),"string index outside table")
        end=strings.find(b"\0",index)
        require(end>=index and end-index<=255,"invalid symbol/name length")
        try:
            return strings[index:end].decode("ascii")
        except UnicodeDecodeError as exc:
            raise ElfError("non-ASCII symbol or library name") from exc
    obj.needed=[string(i) for i in needed_offsets]
    require(len(obj.needed)<=MAX_OBJECTS and len(set(obj.needed))==len(obj.needed) and
            all(valid_name(n) for n in obj.needed),"invalid or duplicate dependencies")
    if DT_SONAME in tags:
        require(string(tags[DT_SONAME])==name,"SONAME does not match supplied name")
    count=None
    if DT_HASH in tags:
        buckets,count=struct.unpack("<II",obj.read(tags[DT_HASH],8))
        require(0 < buckets <= MAX_SYMBOLS and 0 < count <= MAX_SYMBOLS,"SysV hash extent exceeds limit")
        indices=struct.unpack("<"+"I"*(buckets+count),obj.read(tags[DT_HASH]+8,4*(buckets+count)))
        require(all(i<count for i in indices),"invalid SysV hash index")
    metadata=None
    if DT_GNU_HASH in tags:
        count,metadata=gnu_extent(obj,source,count)
    obj.hash_style="both" if DT_HASH in tags and metadata is not None else ("gnu" if metadata is not None else "sysv")
    for i,(idx,info,other,section,value,ssize) in enumerate(SYMBOL.iter_unpack(
            obj.read(tags[DT_SYMTAB],count*SYMBOL.size))):
        if i==0:
            require((idx,info,other,section,value,ssize)==(0,0,0,0,0,0),"invalid null symbol")
            obj.symbols.append(Sym("",0,0,0,False,0,0)); continue
        bind,kind=info>>4,info&15
        require(bind in (0,1,2) and kind in (0,1,2) and other in (0,2) and section<0xff00,
                "unsupported symbol binding/type/visibility/section")
        symname=string(idx)
        require(symname and (section!=0 or bind in (1,2) and value==0 and other==0),
                "invalid defined or external symbol")
        if section:
            image.locate(checked_address(bias,value),max(ssize,1),PF_X if kind==2 else PF_R)
        obj.symbols.append(Sym(symname,bind,kind,other,bool(section),value,ssize))
    if metadata is not None:validate_gnu(obj.symbols,metadata)
    relro=[h for h in headers if h[0]==PT_RELRO]
    require(len(relro)<=1,"multiple RELRO ranges")
    if relro:
        _,_,_,v,_,_,n,_=relro[0]
        start=checked_address(bias,v)
        require(n>0 and (start+n)%PAGE==0,"RELRO requires page-aligned end")
        region,_=image.locate(start,n,PF_W)
        # Model all bytes mapped in the protected first page, even when the
        # segment itself starts inside that page. No native mprotect is used.
        seal=max(region.address,start&-PAGE)
        obj.relro=(seal,start+n-seal)
    return obj


def link(specs, root):
    require(isinstance(specs, dict) and 0<len(specs)<=MAX_OBJECTS and root in specs and
            sum(len(src) for src,_ in specs.values())<=MAX_INPUT,"invalid object set or input budget")
    objects={}
    remaining=MAX_MEMORY
    for name,(src,bias) in specs.items():
        o=parse_object(name,src,bias,remaining)
        remaining-=sum(len(r.data) for r in o.image.regions)
        objects[name]=o
    require(len({o.machine for o in objects.values()})==1,"mixed ELF architectures refused")
    regions=sorted((r.address&-PAGE,round_up(r.end)) for o in objects.values() for r in o.image.regions)
    require(all(regions[i][1]<=regions[i+1][0] for i in range(len(regions)-1)) and
            sum(len(r.data) for o in objects.values() for r in o.image.regions)<=MAX_MEMORY,
            "overlapping objects or total mapping budget exceeded")
    # Memoize bounded closure to avoid repeated traversal on diamond graphs.
    memo={}
    def scope(name, trail=()):
        require(name in objects,"dependency not supplied: "+name)
        require(name not in trail,"dependency cycle requires full linker")
        if name not in memo:
            members={name}
            for dep in objects[name].needed:
                members.update(scope(dep,trail+(name,)))
            memo[name]=members
        return memo[name]
    require(scope(root)==set(objects),"unreachable supplied object")
    exports={}
    for name,o in objects.items():
        byname={}
        for sym in o.symbols:
            if sym.defined and sym.bind in (1,2) and sym.visibility==0:
                byname.setdefault(sym.name,[]).append(sym)
        exports[name]=byname
    def resolve(o,sym):
        if sym.defined:
            # No interposition: reject other visible definitions in this scope.
            if sym.bind in (1,2) and sym.visibility==0:
                matches=[(n,s) for n in scope(o.name) for s in exports[n].get(sym.name,[])]
                require(len(matches)==1,"ambiguous defined symbol: "+sym.name)
            return checked_address(o.image.bias,sym.value),o.name
        candidates=[(n,s) for n in scope(o.name) for s in exports[n].get(sym.name,[])]
        strong=[c for c in candidates if c[1].bind==1]
        chosen=strong or candidates
        if not chosen and sym.bind==2:
            return 0,None
        require(len(chosen)==1,"unresolved or ambiguous symbol: "+sym.name)
        n,s=chosen[0]
        require(sym.kind==0 or s.kind==0 or sym.kind==s.kind,"symbol type mismatch")
        return checked_address(objects[n].image.bias,s.value),n

    writes=[]; seen=set()
    for o in objects.values():
        tags=o.tags
        relative,absolute,glob,jump=RELOC[o.machine]
        def stage(target,info,addend,table):
            address=checked_address(o.image.bias,target); index=info>>32; kind=info&0xffffffff
            require(address%8==0 and address not in seen and len(writes)<MAX_RELOCS,
                    "unaligned, duplicate or excessive relocation")
            region,_=o.image.locate(address,8,PF_W)
            require(not region.flags&PF_X,"text relocation refused")
            require(table!="plt" or kind==jump,"non-JUMP_SLOT in PLT table")
            provider=None
            if kind==relative:
                require(index==0,"relative relocation has symbol")
                value=checked_address(o.image.bias,addend)
            else:
                require(kind in (absolute,glob,jump) and 0<index<len(o.symbols),
                        "unsupported relocation or symbol index")
                sym=o.symbols[index]
                if kind==jump:
                    require(sym.kind in (0,2),"JUMP_SLOT requires a function symbol")
                value,provider=resolve(o,sym)
                if o.machine==EM_X86_64 and kind in (glob,jump):
                    require(addend==0,"x86-64 GLOB_DAT/JUMP_SLOT nonzero addend refused")
                value=checked_address(value,addend)
            seen.add(address); writes.append((o,address,value,table,provider))
        def metadata(required):
            present=set(required)&tags.keys()
            require(not present or present==set(required),"incomplete relocation metadata")
            return bool(present)
        if metadata((DT_RELA,DT_RELASZ,DT_RELAENT)):
            size=tags[DT_RELASZ]
            require(tags[DT_RELAENT]==RELA.size and size%RELA.size==0 and size//RELA.size<=MAX_RELOCS,
                    "invalid RELA size")
            records=list(RELA.iter_unpack(o.read(tags[DT_RELA],size))) if size else []
            count=tags.get(DT_RELACOUNT,0)
            require(count<=len(records) and all(info==relative for _,info,_ in records[:count]),
                    "invalid relative relocation prefix")
            for target,info,addend in records:
                stage(target,info,addend,"rela")
        else:
            require(DT_RELACOUNT not in tags,"relative count without RELA")
        if metadata((DT_JMPREL,DT_PLTSZ,DT_PLTREL)):
            size=tags[DT_PLTSZ]
            require(tags[DT_PLTREL]==DT_RELA and size%RELA.size==0 and size//RELA.size<=MAX_RELOCS,
                    "unsupported PLT relocation table")
            if size:
                for target,info,addend in RELA.iter_unpack(o.read(tags[DT_JMPREL],size)):
                    stage(target,info,addend,"plt")
        if metadata((DT_ANDROID_RELA,DT_ANDROID_RELASZ)):
            for target,info,addend in packed_rela(o.read(tags[DT_ANDROID_RELA],tags[DT_ANDROID_RELASZ])):
                stage(target,info,addend,"aps2")
        if metadata((DT_RELR,DT_RELRSZ,DT_RELRENT)):
            size=tags[DT_RELRSZ]
            require(tags[DT_RELRENT]==8 and size%8==0 and size//8<=MAX_RELOCS,"invalid RELR table")
            cursor=None
            if size:
                for (word,) in struct.iter_unpack("<Q",o.read(tags[DT_RELR],size)):
                    if word&1:
                        require(cursor is not None and cursor+63*8<MAX_VA,"invalid RELR bitmap")
                        targets=[cursor+8*i for i in range(63) if word&(2<<i)]
                        cursor+=63*8
                    else:
                        require(word%8==0 and (cursor is None or word>=cursor),"invalid RELR direct entry")
                        targets=[word];cursor=word+8
                    for target in targets:
                        address=checked_address(o.image.bias,target)
                        addend=struct.unpack("<Q",o.image.read(address,8))[0]
                        stage(target,relative,addend,"relr")
    # Validation is complete before any relocation or RELRO mutation.
    for o,address,value,_,_ in writes:
        o.image.write_u64(address,value)
    for o in objects.values():
        if o.relro:
            start,n=o.relro; end=start+n
            region,_=o.image.locate(start,n,PF_W)
            replacement=[]
            for lo,hi,flags in ((region.address,start,region.flags),(start,end,region.flags&~PF_W),
                               (end,region.end,region.flags)):
                if lo<hi:
                    off=lo-region.address
                    replacement.append(Region(lo,flags,max(0,min(hi-lo,region.file_size-off)),
                                              region.data[off:off+hi-lo]))
            i=o.image.regions.index(region);o.image.regions[i:i+1]=replacement
    report={"kind":"moonstone_reference_dynamic_link","machine":objects[root].machine,"root":root,
            "objects":[{"name":o.name,"source_sha256":o.source_hash,"needed":o.needed,
                        "bias":o.image.bias,"relro_sealed":bool(o.relro),
                        "gnu_properties":o.properties,"hash_style":o.hash_style,
                        "segments":[{"address":r.address,"end":r.end,"flags":r.flags,
                                     "sha256":sha(r.data)} for r in o.image.regions]} for o in objects.values()],
            "relocations":[{"object":o.name,"address":a,"value":v,"table":t,"provider":p}
                           for o,a,v,t,p in writes],
            "native_execution":False,"android_compatible":False,"full_dynamic_linker":False}
    return objects,report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root",required=True)
    ap.add_argument("--object",action="append",required=True,metavar="NAME=BIAS=FILE")
    args=ap.parse_args()
    try:
        specs={}
        for spec in args.object:
            name,bias,path=spec.split("=",2)
            require(name not in specs and len(specs)<MAX_OBJECTS,"duplicate or excessive object")
            src=read_regular(Path(path))
            require(sum(len(s) for s,_ in specs.values())+len(src)<=MAX_INPUT,"input budget exceeded")
            specs[name]=(src,int(bias,0))
        _,report=link(specs,args.root)
        print(json.dumps(report,indent=2))
        return 0
    except (OSError,ValueError) as exc:
        print(f"error: {exc}",file=sys.stderr);return 1


if __name__=="__main__":
    sys.exit(main())
