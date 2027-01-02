"""Bounded direct-file ELF loader/dependency metadata inspection (no execution)."""
from __future__ import annotations

import hashlib
import struct

from moonstone_inventory import elf_arch
from moonstone_lab import ElfError, require

PT_LOAD, PT_DYNAMIC, PT_INTERP, PT_TLS, PT_GNU_RELRO = 1, 2, 3, 7, 0x6474e552
DT_NULL, DT_NEEDED, DT_STRTAB, DT_STRSZ, DT_SONAME, DT_RPATH, DT_RUNPATH = 0,1,5,10,14,15,29
MAX_PH = 256
MAX_DYNAMIC = 4096
MAX_STRINGS = 256*1024
MAX_INTERP = 4096
MAX_TLS_TEMPLATE = 1024*1024
DT_RELA, DT_RELASZ, DT_RELAENT = 7,8,9
DT_RELRSZ, DT_RELR, DT_RELRENT = 35,36,37
DT_ANDROID_REL, DT_ANDROID_RELSZ = 0x6000000f,0x60000010
DT_ANDROID_RELA, DT_ANDROID_RELASZ = 0x60000011,0x60000012
MAX_TOTAL_BYTES = 64*1024*1024


class MetadataInspector:
    def __init__(self):
        self.bytes_read = 0

    def read(self, stream, size, offset, length):
        require(0 <= offset <= size and 0 <= length <= size-offset,
                "ELF metadata range outside file")
        require(self.bytes_read + length <= MAX_TOTAL_BYTES, "ELF metadata total budget exhausted")
        stream.seek(offset)
        data = stream.read(length)
        self.bytes_read += len(data)
        require(len(data) == length, "short ELF metadata read")
        return data

    def __call__(self, f, size, arch):
        try:
            return self.inspect(f, size, arch)
        except (ElfError, struct.error, UnicodeError, OSError) as exc:
            return {"status": "unresolved", "reason": str(exc), "dependency_graph_complete": False}

    def inspect(self, f, size, arch):
        read = lambda off, count: self.read(f, size, off, count)
        wide = arch["elf_class"] == 64
        endian = "<" if arch["byte_order"] == "little" else ">"
        header = read(0, 64 if wide else 52)
        require(elf_arch(header) == arch, "ELF identity mismatch")
        if wide:
            etype, _, _, _, phoff, _, _, ehsize, phentsize, phnum, _, _, _ = struct.unpack_from(
                endian+"HHIQQQIHHHHHH",header,16)
            pformat = endian+"IIQQQQQQ"
            dformat = endian+"qQ"
        else:
            etype, _, _, _, phoff, _, _, ehsize, phentsize, phnum, _, _, _ = struct.unpack_from(
                endian+"HHIIIIIHHHHHH",header,16)
            pformat = endian+"IIIIIIII"
            dformat = endian+"iI"
        require(ehsize == len(header), "invalid ELF header size")
        require(phnum <= MAX_PH, "program header count exceeds limit or uses extension")
        require(phnum == 0 or (phentsize == struct.calcsize(pformat) and phoff >= ehsize),
                "unsupported program header layout")
        result = {"status": "inspected_program_headers", "elf_type": {1:"relocatable",2:"executable",3:"shared_or_pie"}.get(etype,"other"),
                  "interpreter": None, "needed": [], "soname": None, "rpath": None, "runpath": None,
                  "has_tls": False, "has_relro": False, "has_dynamic": False,
                  "tls_template": None, "relocation_table_hints": {},
                  "dependency_graph_complete": False}
        segments = []
        tls_segments = []
        if phnum:
            data=read(phoff,phnum*phentsize)
            for i in range(phnum):
                raw=struct.unpack_from(pformat,data,i*phentsize)
                if wide:
                    typ, _, off, va, _, filesz, memsz, align=raw
                else:
                    typ, off, va, _, filesz, memsz, _, align=raw
                if typ in (PT_LOAD,PT_DYNAMIC,PT_INTERP,PT_TLS):
                    require(off <= size and filesz <= size-off, "segment outside file")
                if typ == PT_LOAD:
                    require(filesz <= memsz, "invalid file-backed load extent")
                segments.append((typ,off,va,filesz))
                if typ==PT_TLS:
                    tls_segments.append((off,va,filesz,memsz,align))
        result["has_tls"] = any(s[0]==PT_TLS for s in segments)
        result["has_relro"] = any(s[0]==PT_GNU_RELRO for s in segments)
        require(len(tls_segments)<=1,"multiple TLS templates")
        if tls_segments:
            off,va,filesz,memsz,align=tls_segments[0]
            require(filesz<=memsz<=MAX_TLS_TEMPLATE,"TLS template extent exceeds inspection policy")
            require(align in (0,1) or (align & (align-1)==0 and va%align==off%align),
                    "invalid TLS alignment")
            if filesz:
                backing=[s for s in segments if s[0]==PT_LOAD and s[2]<=va and
                         va-s[2]<=s[3] and filesz<=s[3]-(va-s[2]) and s[1]+va-s[2]==off]
                require(len(backing)==1,"TLS template not uniquely file-backed by LOAD")
            raw=read(off,filesz)
            result["tls_template"]={"file_offset":off,"virtual_address":va,
                "initialized_bytes":filesz,"memory_bytes":memsz,"zero_fill_bytes":memsz-filesz,
                "alignment":max(align,1),"initialized_sha256":hashlib.sha256(raw).hexdigest(),
                "thread_runtime_implemented":False}
        interps = [s for s in segments if s[0]==PT_INTERP]
        require(len(interps)<=1, "multiple interpreters")
        if interps:
            _,offset,_,length=interps[0]
            require(1 < length <= MAX_INTERP, "interpreter exceeds limit")
            raw=read(offset,length)
            require(raw.endswith(b"\0") and b"\0" not in raw[:-1], "invalid interpreter string")
            result["interpreter"]=raw[:-1].decode("utf-8")
        dynamics=[s for s in segments if s[0]==PT_DYNAMIC]
        require(len(dynamics)<=1,"multiple dynamic segments")
        if not dynamics:
            # ET_REL may have section-based dependencies; do not claim complete.
            return result
        result["has_dynamic"]=True
        _,offset,_,length=dynamics[0]
        stride=struct.calcsize(dformat)
        require(length>0 and length%stride==0 and length//stride<=MAX_DYNAMIC,"dynamic table exceeds limit")
        entries=[]
        for tag,val in struct.iter_unpack(dformat,read(offset,length)):
            if tag==DT_NULL:
                break
            entries.append((tag,val))
        else:
            raise ElfError("dynamic table not terminated")
        def single(tag):
            values=[v for t,v in entries if t==tag]
            require(len(values)<=1,"duplicate singleton dynamic tag")
            return values[0] if values else None
        for label, trio in (
                ("rela",(DT_RELA,DT_RELASZ,DT_RELAENT)),
                ("relr",(DT_RELR,DT_RELRSZ,DT_RELRENT)),
                ("android_packed_rel",(DT_ANDROID_REL,DT_ANDROID_RELSZ)),
                ("android_packed_rela",(DT_ANDROID_RELA,DT_ANDROID_RELASZ))):
            fields=[single(tag) for tag in trio]
            if any(v is not None for v in fields):
                result["relocation_table_hints"][label]={
                    "address":fields[0],"bytes":fields[1],
                    "entry_bytes":fields[2] if len(fields)==3 else None,
                    "all_tags_present":all(v is not None for v in fields),
                    "entries_validated":False}
        if not any(t in (DT_NEEDED,DT_SONAME,DT_RPATH,DT_RUNPATH) for t,_ in entries):
            return result
        addr,length=single(DT_STRTAB),single(DT_STRSZ)
        require(addr is not None and length is not None and 0<length<=MAX_STRINGS,"invalid dynamic strings")
        offsets=[off+(addr-va) for typ,off,va,filesz in segments
                 if typ==PT_LOAD and va<=addr and addr-va<=filesz and length<=filesz-(addr-va)]
        require(len(offsets)==1,"dynamic strings not uniquely file-backed")
        strings=read(offsets[0],length)
        def string(index):
            require(0<=index<len(strings),"dynamic string offset out of bounds")
            end=strings.find(b"\0",index)
            require(end>=index and end-index<=MAX_INTERP,"unterminated or oversized dynamic string")
            return strings[index:end].decode("utf-8")
        result["needed"]=[string(v) for t,v in entries if t==DT_NEEDED]
        for tag,key in ((DT_SONAME,"soname"),(DT_RPATH,"rpath"),(DT_RUNPATH,"runpath")):
            index=single(tag)
            if index is not None:
                result[key]=string(index)
        return result
