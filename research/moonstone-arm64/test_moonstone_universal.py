"""Universal parser regressions and original portable output qualification."""
import struct
import tempfile
import unittest
from pathlib import Path

from moonstone_dragonbridge import fat_fixture, object_fixture
from moonstone_lab import ElfError, words
from moonstone_portir import evaluate
from moonstone_universal import convert, select

RAW=words([0x8b010000,0xd65f03c0])


def mutate(data,fmt,offset,value):
    result=bytearray(data)
    struct.pack_into(fmt,result,offset,value)
    return bytes(result)


class UniversalTests(unittest.TestCase):
    def test_thin(self):
        obj=object_fixture(RAW)
        self.assertEqual(select(obj)[0],obj)

    def test_fat_variants(self):
        for wide in (False,True):
            data=fat_fixture(RAW,wide)
            obj,r=select(data)
            self.assertEqual(obj,object_fixture(RAW))
            self.assertEqual(r["container"],"fat64" if wide else "fat32")
            self.assertEqual(r["slice_offset"],4096)
            self.assertEqual(r["slices"],2)

    def test_reverse_order(self):
        data=fat_fixture(RAW)
        result=data[:8]+data[28:48]+data[8:28]+data[48:]
        self.assertEqual(select(result)[0],object_fixture(RAW))

    def test_malformed(self):
        data=fat_fixture(RAW)
        for off,val in [(4,0),(4,33),(8,0x01000007),(12,2),(16,0),(16,4097),
                        (20,0),(20,0xffffffff),(24,31),(28,0x0100000c),(32,0),
                        (36,4096),(40,0xffffffff),(44,1),(4096,0)]:
            with self.subTest(offset=off,val=val),self.assertRaises(ElfError):
                select(mutate(data,">I",off,val))
        with self.assertRaises(ElfError):
            select(mutate(fat_fixture(RAW,True),">I",36,1))

    def test_truncated(self):
        data=fat_fixture(RAW)
        for n in (0,3,7,8,15,47,48,4096,4097,8192,len(data)-1):
            with self.subTest(n=n),self.assertRaises(ElfError):
                select(data[:n])

    def test_header_mismatch(self):
        data=fat_fixture(RAW)
        with self.assertRaises(ElfError):
            select(mutate(data,"<I",8192+4,0x0100000c))

    def test_bad_thin(self):
        for data in (b"\xcf\xfa\xed\xfe",object_fixture(RAW,0x01000007,3),
                     object_fixture(RAW,0x0100000c,2)):
            with self.assertRaises(ElfError):
                select(data)

    def test_convert_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"fresh"
            prog,r=convert(fat_fixture(RAW,True),2,path)
            self.assertEqual(evaluate(prog,[20,22]),42)
            self.assertEqual(r["text_absolute_offset"],4280)
            self.assertFalse(r["native_executed"])
            self.assertTrue((path/"universal-source.json").exists())

    def test_unsupported_slice_code(self):
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)/"fresh"
            with self.assertRaises(ElfError):
                convert(fat_fixture(words([0xd4000001,0xd65f03c0])),0,path)
            self.assertFalse(path.exists())


if __name__=="__main__":
    unittest.main()
