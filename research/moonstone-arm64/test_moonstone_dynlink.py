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
            plt=(),relr=(),packed=None,relro=False,initial=(),extra=(),property_note=None):
    # Each symbol: name, info, visibility, section, value, size.
    data=bytearray(0x4000); strings=bytearray(b"\0")
    def string(s):
        i=len(strings);strings.extend(s.encode()+b"\0");return i
    tags=[(m.DT_NEEDED,string(n)) for n in needed]+[(m.DT_SONAME,string(name))]
    symdata=bytes(m.SYMBOL.size)+b"".join(m.SYMBOL.pack(string(s),*fields) for s,*fields in symbols)
    count=1+len(symbols)
    data[0x600:0x600+len(strings)]=strings
    data[0x700:0x700+len(symdata)]=symdata
    h=struct.pack("<"+"I"*(3+count),1,count,int(count>1),*([0]*count))
    data[0x900:0x900+len(h)]=h
    tags.extend([(m.DT_STRTAB,0x600),(m.DT_STRSZ,len(strings)),(m.DT_SYMTAB,0x700),
                 (m.DT_SYMENT,m.SYMBOL.size),(m.DT_HASH,0x900)])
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
    header=ELF64.pack(ident,3,machine,1,0,ELF64.size,0,0,ELF64.size,PH64.size,len(ph),0,0,0)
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
            self.link(spec(extra=((0x6ffffef5,0),)))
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
