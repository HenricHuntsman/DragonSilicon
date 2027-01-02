import struct
import unittest
from unittest.mock import patch

import moonstone_dynlink as m
from moonstone_lab import ELF64, PH64, ElfError, EM_AARCH64, EM_X86_64

BASE=0x100000
PROVIDER=0x200000


def sleb(n):
    b=bytearray()
    while True:
        v=n&127;n>>=7
        done=(n==0 and not v&64) or (n==-1 and v&64)
        b.append(v if done else v|128)
        if done:return bytes(b)


def aps(*values):
    return b"APS2"+b"".join(sleb(v) for v in values)


def fixture(name="libconsumer.so",machine=EM_AARCH64,needed=(),symbols=(),rela=(),
            plt=(),relr=(),packed=None,relro=False,initial=(),extra=(),property_note=None,hash_style="sysv",gnu_override=None,with_sections=False,versions=None,defs=(),needs=()):
    # Each symbol: name, info, visibility, section, value, size.
    data=bytearray(0x4000); strings=bytearray(b"\0")
    def string(s):
        i=len(strings);strings.extend(s.encode()+b"\0");return i
    tags=[(m.DT_NEEDED,string(n)) for n in needed]+[(m.DT_SONAME,string(name))]
    symdata=bytes(m.SYMBOL.size)+b"".join(m.SYMBOL.pack(string(s),*fields) for s,*fields in symbols)
    count=1+len(symbols)
    if versions is not None:
        assert len(versions)==count
        struct.pack_into("<"+"H"*count,data,0x980,*versions)
        tags.append((m.DT_VERSYM,0x980))
    if defs:
        tags.extend([(m.DT_VERDEF,0xf00),(m.DT_VERDEFNUM,len(defs))])
        cursor=0xf00
        for i,(index,vname,flags) in enumerate(defs):
            struct.pack_into("<HHHHIII",data,cursor,1,flags,index,1,m.elf_hash(vname),20,
                             28 if i+1<len(defs) else 0)
            struct.pack_into("<II",data,cursor+20,string(vname),0)
            cursor+=28
    if needs:
        tags.extend([(m.DT_VERNEED,0xf80),(m.DT_VERNEEDNUM,len(needs))])
        cursor=0xf80
        for i,(filename,index,vname) in enumerate(needs):
            struct.pack_into("<HHIII",data,cursor,1,1,string(filename),16,32 if i+1<len(needs) else 0)
            struct.pack_into("<IHHII",data,cursor+16,m.elf_hash(vname),0,index,string(vname),0)
            cursor+=32
    data[0x600:0x600+len(strings)]=strings
    data[0x700:0x700+len(symdata)]=symdata
    h=struct.pack("<"+"I"*(3+count),1,count,int(count>1),*([0]*count))
    data[0x900:0x900+len(h)]=h
    tags.extend([(m.DT_STRTAB,0x600),(m.DT_STRSZ,len(strings)),(m.DT_SYMTAB,0x700),
                 (m.DT_SYMENT,m.SYMBOL.size)])
    if hash_style in ("sysv","both"):tags.append((m.DT_HASH,0x900))
    if hash_style in ("gnu","both"):
        exports=[i for i,(_,info,visibility,section,*_) in enumerate(symbols,1)
                 if section and info>>4 in (1,2) and visibility==0]
        first=exports[0] if exports else count
        assert not exports or exports==list(range(first,count))
        hashes=[m.gnu_hash(symbols[i-1][0]) for i in exports]
        bloom=0
        for v in hashes:bloom|=(1<<(v%64))|(1<<((v>>6)%64))
        gnu=struct.pack("<IIIIQI",1,first,1,6,bloom,first if exports else 0)
        gnu+=b"".join(struct.pack("<I",(v&~1)|int(i==len(hashes)-1)) for i,v in enumerate(hashes))
        if gnu_override is not None:gnu=gnu_override
        data[0xe00:0xe00+len(gnu)]=gnu
        tags.append((m.DT_GNU_HASH,0xe00))
    for records,offset,tagspec in ((rela,0xa00,(m.DT_RELA,m.DT_RELASZ,m.DT_RELAENT,m.RELA.size)),
                                  (plt,0xd00,(m.DT_JMPREL,m.DT_PLTSZ,m.DT_PLTREL,m.DT_RELA))):
        if records:
            r=b"".join(m.RELA.pack(*v) for v in records);data[offset:offset+len(r)]=r
            a,b,c,d=tagspec;tags.extend([(a,offset),(b,len(r)),(c,d)])
    if relr:
        r=struct.pack("<"+"Q"*len(relr),*relr);data[0xb00:0xb00+len(r)]=r
        tags.extend([(m.DT_RELR,0xb00),(m.DT_RELRSZ,len(r)),(m.DT_RELRENT,8)])
    if packed is not None:
        data[0xc00:0xc00+len(packed)]=packed
        tags.extend([(m.DT_ANDROID_RELA,0xc00),(m.DT_ANDROID_RELASZ,len(packed))])
    for a,v in initial:struct.pack_into("<Q",data,a,v)
    dyn=b"".join(m.DYN.pack(*t) for t in [*tags,*extra,(0,0)])
    assert len(dyn)<=0x200
    data[0x400:0x400+len(dyn)]=dyn
    ph=[(1,5,0,0,0,0x1000,0x1000,0x1000),(1,6,0x2000,0x2000,0,0x2000,0x2000,0x1000),
        (2,4,0x400,0x400,0,len(dyn),len(dyn),8)]
    if relro:ph.append((m.PT_RELRO,4,0x2000,0x2000,0,0x1000,0x1000,1))
    if property_note is not None:
        data[0x380:0x380+len(property_note)]=property_note
        ph.append((m.PT_GNU_PROPERTY,4,0x380,0x380,0,len(property_note),len(property_note),8))
    ident=b"\x7fELF\x02\x01\x01"+bytes(9)
    shoff=0x3500 if with_sections else 0
    if with_sections:
        data[shoff+m.SH64.size:shoff+2*m.SH64.size]=m.SH64.pack(0,11,2,0x700,0x700,
                                                                 len(symdata),0,0,8,m.SYMBOL.size)
    header=ELF64.pack(ident,3,machine,1,0,ELF64.size,shoff,0,ELF64.size,PH64.size,len(ph),
                      m.SH64.size if with_sections else 0,2 if with_sections else 0,0)
    table=header+b"".join(PH64.pack(*p) for p in ph);data[:len(table)]=table
    return bytes(data)


def spec(machine=EM_AARCH64,**kwargs):
    relative,absolute,glob,jump=m.RELOC[machine]
    consumer=fixture(machine=machine,needed=["libprovider.so"],
        symbols=[("answer",0x11,0,0,0,0),("func",0x12,0,0,0,0)],
        rela=[(0x2000,relative,0x123),(0x2008,(1<<32)|absolute,4),(0x2010,(1<<32)|glob,0)],
        plt=[(0x2018,(2<<32)|jump,0)],**kwargs)
    provider=fixture("libprovider.so",machine,symbols=[("answer",0x11,0,1,0x3020,8),("func",0x12,0,1,0x300,4)])
    return {"libconsumer.so":(consumer,BASE),"libprovider.so":(provider,PROVIDER)}


class LinkTest(unittest.TestCase):
    def link(self,s):
        return m.link(s,"libconsumer.so")
    def test_both_archs(self):
        for machine in (EM_AARCH64,EM_X86_64):
            with self.subTest(machine=machine):
                objs,report=self.link(spec(machine,relro=True))
                image=objs["libconsumer.so"].image
                self.assertEqual(struct.unpack("<4Q",image.read(BASE+0x2000,32)),
                                 (BASE+0x123,PROVIDER+0x3024,PROVIDER+0x3020,PROVIDER+0x300))
                self.assertEqual(len(report["relocations"]),4)
                self.assertFalse(report["native_execution"])
                with self.assertRaises(ElfError):image.write_u64(BASE+0x2000,0)
                image.write_u64(BASE+0x3000,42)
    def test_relr_and_aps2(self):
        relative=m.RELOC[EM_AARCH64][0]
        packed=aps(2,0x2020,2,15,8,relative,5)
        s=spec(packed=packed,relr=(0x2040,3),initial=((0x2040,9),(0x2048,12)))
        objs,report=self.link(s)
        image=objs["libconsumer.so"].image
        self.assertEqual(struct.unpack("<2Q",image.read(BASE+0x2028,16)),(BASE+5,BASE+5))
        self.assertEqual(struct.unpack("<2Q",image.read(BASE+0x2040,16)),(BASE+9,BASE+12))
        self.assertEqual(len(report["relocations"]),8)
    def test_aps2_addend_reset(self):
        self.assertEqual(m.packed_rela(aps(3,0,2,8,8,1027,5,8,1027,-3,1,3,8,1027)),
                         [(8,1027,5),(16,1027,2),(24,1027,0)])
    def test_bad_aps2(self):
        for blob in (b"nope",aps(1,0,0,1),aps(1,0,1,4),aps(1,0,1,2),aps(0,0)+b"x",b"APS2"+b"\xff"*10):
            with self.subTest(blob=blob),self.assertRaises(ElfError):m.packed_rela(blob)
    def test_missing_dependency(self):
        s=spec();del s["libprovider.so"]
        with self.assertRaisesRegex(ElfError,"dependency not supplied"):self.link(s)
    def test_mixed_isa(self):
        s=spec();s["libprovider.so"]=spec(EM_X86_64)["libprovider.so"]
        with self.assertRaisesRegex(ElfError,"mixed ELF"):self.link(s)
    def test_overlap(self):
        s=spec();s["libprovider.so"]=(s["libprovider.so"][0],BASE)
        with self.assertRaisesRegex(ElfError,"overlapping"):self.link(s)
    def test_cycle(self):
        s=spec();s["libprovider.so"]=(fixture("libprovider.so",needed=["libconsumer.so"]),PROVIDER)
        with self.assertRaisesRegex(ElfError,"cycle"):self.link(s)
    def test_unreachable(self):
        s=spec();s["orphan.so"]=(fixture("orphan.so"),0x400000)
        with self.assertRaisesRegex(ElfError,"unreachable"):self.link(s)
    def test_weak_zero(self):
        s={"libconsumer.so":(fixture(symbols=[("weak",0x21,0,0,0,0)],rela=[(0x2000,(1<<32)|257,0)]),BASE)}
        o,r=self.link(s);self.assertEqual(o["libconsumer.so"].image.read(BASE+0x2000,8),bytes(8))
    def test_unresolved_strong(self):
        s={"libconsumer.so":(fixture(symbols=[("strong",0x11,0,0,0,0)],rela=[(0x2000,(1<<32)|257,0)]),BASE)}
        with self.assertRaisesRegex(ElfError,"unresolved"):self.link(s)
    def test_ambiguous(self):
        s=spec();s["libconsumer.so"]=(fixture(needed=["libprovider.so","other.so"],
            symbols=[("answer",0x11,0,0,0,0)],rela=[(0x2000,(1<<32)|257,0)]),BASE)
        s["other.so"]=(fixture("other.so",symbols=[("answer",0x11,0,1,0x3020,8)]),0x400000)
        with self.assertRaisesRegex(ElfError,"ambiguous"):self.link(s)
    def test_no_partial_writes(self):
        for bad in ((0x2008,999,0),(0x300,1027,0),(0x2000,1027,0)):
            s={"libconsumer.so":(fixture(rela=[(0x2000,1027,0),bad]),BASE)}
            with patch.object(m.GuestImage,"write_u64") as write,self.assertRaises(ElfError):
                self.link(s)
            write.assert_not_called()
    def test_duplicate_across_tables(self):
        with self.assertRaisesRegex(ElfError,"duplicate"):self.link(spec(relr=(0x2000,)))
    def test_memory_budget(self):
        with patch.object(m,"MAX_MEMORY",0x4000),self.assertRaisesRegex(ElfError,"mapping exceeds"):
            self.link(spec())
    def test_unknown_tag(self):
        with self.assertRaisesRegex(ElfError,"unsupported dynamic tag"):
            self.link(spec(extra=((12,0),)))
    def test_unsupported_x86_addend(self):
        s={"libconsumer.so":(fixture(machine=EM_X86_64,symbols=[("w",0x21,0,0,0,0)],
            rela=[(0x2000,(1<<32)|6,1)]),BASE)}
        with self.assertRaisesRegex(ElfError,"nonzero addend"):self.link(s)

    def test_gnu_properties(self):
        for machine,key,value in ((EM_AARCH64,0xc0000000,3),(EM_X86_64,0xc0000002,3)):
            note=struct.pack("<III4sIIII",4,16,5,b"GNU\0",key,4,value,0)
            _,report=self.link(spec(machine,property_note=note))
            self.assertEqual(report["objects"][0]["gnu_properties"],
                             [{"type":key,"bits":value,"enforced":False}])
            self.assertFalse(report["native_execution"])
    def test_bad_gnu_properties(self):
        for key,length,value,pad in ((0xc0000002,4,4,0),(0xc0000002,4,1,1),
                                      (0xdead,4,1,0),(0xc0000002,8,1,0)):
            note=struct.pack("<III4sIIII",4,16,5,b"GNU\0",key,length,value,pad)
            with self.assertRaisesRegex(ElfError,"unsupported GNU property"):
                self.link(spec(EM_X86_64,property_note=note))

    def test_gnu_and_dual_hash(self):
        for machine in (EM_AARCH64,EM_X86_64):
            for style in ("gnu","both"):
                s=spec(machine)
                s["libconsumer.so"]=(fixture(machine=machine,needed=["libprovider.so"],
                    symbols=[("answer",0x11,0,0,0,0)],
                    rela=[(0x2000,(1<<32)|m.RELOC[machine][2],0)],
                    hash_style=style,with_sections=True),BASE)
                s["libprovider.so"]=(fixture("libprovider.so",machine,
                    symbols=[("answer",0x11,0,1,0x3020,8)],hash_style=style),PROVIDER)
                objs,report=self.link(s)
                self.assertEqual(report["objects"][0]["hash_style"],style)
                self.assertEqual(struct.unpack("<Q",objs["libconsumer.so"].image.read(BASE+0x2000,8))[0],
                                 PROVIDER+0x3020)
    def test_gnu_empty_no_extent(self):
        with self.assertRaisesRegex(ElfError,"empty GNU hash"):
            self.link({"libconsumer.so":(fixture(hash_style="gnu"),BASE)})
    def test_gnu_bad_metadata(self):
        hashval=m.gnu_hash("answer")
        head=struct.pack("<IIIIQI",1,1,1,6,(1<<64)-1,1)
        for raw in (struct.pack("<IIIIQI",1,1,3,6,0,1),head+struct.pack("<I",(hashval^2)|1),
                    struct.pack("<IIIIQI",1,1,1,6,0,1)+struct.pack("<I",hashval|1),
                    struct.pack("<IIIIQI",1,1,1,6,(1<<64)-1,2)+struct.pack("<I",hashval|1)):
            with self.subTest(raw=raw),self.assertRaisesRegex(ElfError,"GNU hash"):
                self.link({"libconsumer.so":(fixture(symbols=[("answer",0x11,0,1,0x3000,8)],
                    hash_style="both",gnu_override=raw),BASE)})
    def test_gnu_empty_hash_cannot_hide_export(self):
        raw=struct.pack("<IIIIQI",1,1,1,6,0,0)
        with self.assertRaisesRegex(ElfError,"omitted from GNU hash"):
            self.link({"libconsumer.so":(fixture(symbols=[("answer",0x11,0,1,0x3000,8)],
                hash_style="both",gnu_override=raw),BASE)})
    def test_gnu_multiple_buckets(self):
        names=sorted(("answer","func","other"),key=lambda n:m.gnu_hash(n)%3)
        vals=[m.gnu_hash(n) for n in names]
        buckets=[0,0,0]
        for i,v in enumerate(vals,1):
            if not buckets[v%3]:buckets[v%3]=i
        packed=struct.pack("<IIIIQIII",3,1,1,6,(1<<64)-1,*buckets)
        packed+=b"".join(struct.pack("<I",(v&~1)|int(i==len(vals)-1 or v%3!=vals[i+1]%3))
                         for i,v in enumerate(vals))
        _,r=self.link({"libconsumer.so":(fixture(symbols=[(n,0x11,0,1,0x3000,8) for n in names],
                     hash_style="gnu",gnu_override=packed),BASE)})
        self.assertEqual(r["objects"][0]["hash_style"],"gnu")
    def test_relro_rounds_start_only(self):
        b=bytearray(fixture(relro=True))
        # RELRO begins 0x20 bytes inside LOAD page and ends on page boundary.
        m.PH64.pack_into(b,ELF64.size+3*m.PH64.size,m.PT_RELRO,4,0x2020,0x2020,0,0xfe0,0xfe0,1)
        objs,_=self.link({"libconsumer.so":(bytes(b),BASE)})
        with self.assertRaises(ElfError):objs["libconsumer.so"].image.write_u64(BASE+0x2000,0)
        objs["libconsumer.so"].image.write_u64(BASE+0x3000,42)
        m.PH64.pack_into(b,ELF64.size+3*m.PH64.size,m.PT_RELRO,4,0x2020,0x2020,0,0xfd0,0xfd0,1)
        with self.assertRaisesRegex(ElfError,"page-aligned end"):self.link({"libconsumer.so":(bytes(b),BASE)})

class VersionTest(unittest.TestCase):
    def pair(self, wanted="V1", versioned=True, hidden=True, file="libprovider.so"):
        provider=fixture("libprovider.so",
            symbols=[("answer",0x11,0,1,0x3020,8),("answer",0x11,0,1,0x3028,8)],
            versions=(0,0x8002 if hidden else 2,3),defs=((2,"V1",0),(3,"V2",0)),
            hash_style="gnu")
        kwargs=dict(versions=(0,2),needs=((file,2,wanted),)) if versioned else {}
        consumer=fixture(needed=["libprovider.so"],symbols=[("answer",0x11,0,0,0,0)],
                         rela=[(0x2000,(1<<32)|257,0)],**kwargs)
        return {"libconsumer.so":(consumer,BASE),"libprovider.so":(provider,PROVIDER)}

    def test_exact_hidden_and_default(self):
        for wanted,versioned,expected in (("V1",True,0x3020),("V2",True,0x3028),("V1",False,0x3028)):
            _,r=m.link(self.pair(wanted,versioned),"libconsumer.so")
            self.assertEqual(r["relocations"][0]["value"],PROVIDER+expected)
            self.assertEqual(r["relocations"][0]["version"],wanted if versioned else None)

    def test_wrong_version_or_file(self):
        for fixture_set in (self.pair("missing"),self.pair(file="other.so")):
            with self.assertRaises(ElfError):
                m.link(fixture_set,"libconsumer.so")

    def test_ambiguous_default(self):
        with self.assertRaisesRegex(ElfError,"ambiguous"):
            m.link(self.pair(versioned=False,hidden=False),"libconsumer.so")

    def test_malformed_metadata_no_writes(self):
        for obj,off,fmt,value in (
            ("libconsumer.so",0xf80,"<H",2), # need revision
            ("libconsumer.so",0xf90,"<I",0), # need hash
            ("libconsumer.so",0x982,"<H",4), # unknown version index
            ("libconsumer.so",0xf8c,"<I",4), # nonterminal final link
            ("libprovider.so",0xf10,"<I",4), # overlapping definition
            ("libprovider.so",0xf08,"<I",0), # definition hash
            ("libprovider.so",0x982,"<H",0), # local index for global
        ):
            specs=self.pair()
            source,bias=specs[obj];data=bytearray(source)
            struct.pack_into(fmt,data,off,value);specs[obj]=(bytes(data),bias)
            with self.subTest(obj=obj,offset=hex(off)),patch.object(m.GuestImage,"write_u64") as write,self.assertRaises(ElfError):
                m.link(specs,"libconsumer.so")
            write.assert_not_called()

    def test_incomplete_version_tags(self):
        for tags in (((m.DT_VERDEF,0xf00),),((m.DT_VERNEEDNUM,1),),((m.DT_VERDEF,0xf00),(m.DT_VERDEFNUM,1))):
            with self.subTest(tags=tags),self.assertRaises(ElfError):
                m.parse_object("libconsumer.so",fixture(extra=tags),BASE)
