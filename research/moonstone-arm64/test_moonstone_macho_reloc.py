import struct
import tempfile
import unittest
from pathlib import Path

from moonstone_lab import ElfError, words
from moonstone_macho_reloc import normalize, convert
from moonstone_portir import evaluate
from moonstone_dragonbridge import object_fixture

# CBZ x0,+8; B _target (placeholder); ADD x0,x0,#7; RET
RAW=words([0xb4000040,0x14000000,0x91001c00,0xd65f03c0])
PATCHED=words([0xb4000040,0x14000002,0x91001c00,0xd65f03c0])

def fixture():
    text=208
    reloc=text+len(RAW)
    sym=reloc+8
    strings=sym+16
    name=b"\0_target\0"
    return (struct.pack("<8I",0xfeedfacf,0x0100000c,0,1,2,176,0,0)
            +struct.pack("<II16sQQQQIIII",25,152,b"",0,len(RAW),text,len(RAW),7,7,1,0)
            +struct.pack("<16s16sQQ8I",b"__text",b"__TEXT",0,len(RAW),text,2,reloc,1,0x80000400,0,0,0)
            +struct.pack("<6I",2,24,sym,1,strings,len(name))
            +RAW+struct.pack("<II",4,0x2d000000)+struct.pack("<IBBHQ",1,0x0f,1,0,12)+name)

def mutate(off,fmt,val):
    b=bytearray(fixture())
    struct.pack_into(fmt,b,off,val)
    return bytes(b)


class RelocTests(unittest.TestCase):
    def test_normalize(self):
        source=fixture()
        raw,off,rows=normalize(source)
        self.assertEqual((raw,off),(PATCHED,208))
        self.assertEqual(rows[0]["target_offset"],12)
        self.assertEqual(source,fixture())

    def test_convert(self):
        with tempfile.TemporaryDirectory() as p:
            pr,r=convert(fixture(),1,Path(p)/"out")
            self.assertEqual(evaluate(pr,[0]),7)
            self.assertEqual(evaluate(pr,[9]),9)
            self.assertNotEqual(r["original_text_sha256"],r["patched_text_sha256"])
            self.assertFalse(r["native_executed"])

    def test_without_relocation(self):
        raw=words([0xd65f03c0])
        self.assertEqual(normalize(object_fixture(raw)),(raw,184,[]))

    def test_invalid_fields(self):
        for off,fmt,val in [(160,"<I",208),(164,"<I",2),(192,"<I",208),
                            (196,"<I",0),(200,"<I",232),(204,"<I",0),
                            (224,"<I",2),(224,"<I",16),(228,"<I",0x2c000000),
                            (228,"<I",0x2d000001),(232,"<I",0),(236,"<B",1),
                            (237,"<B",2),(238,"<H",0x80),(240,"<Q",16),
                            (240,"<Q",0),(240,"<Q",10),(212,"<I",0x94000000),
                            (212,"<I",0x14000001)]:
            with self.subTest(off=off,val=val),self.assertRaises(ElfError):
                normalize(mutate(off,fmt,val))

    def test_fat_relocated(self):
        thin=fixture()
        data=bytearray(4096+len(thin))
        struct.pack_into(">7I",data,0,0xcafebabe,1,0x0100000c,0,4096,len(thin),12)
        data[4096:]=thin
        with tempfile.TemporaryDirectory() as p:
            pr,r=convert(bytes(data),1,Path(p)/"out")
            self.assertEqual(evaluate(pr,[0]),7)
            self.assertEqual(r["text_absolute_offset"],4304)
            self.assertEqual(len(r["relocations"]),1)

    def test_truncated(self):
        data=fixture()
        for n in range(len(data)):
            with self.subTest(n=n),self.assertRaises(ElfError):
                normalize(data[:n])
