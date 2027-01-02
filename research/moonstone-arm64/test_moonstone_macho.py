"""Original synthetic Mach-O fixtures; no downloaded binaries."""
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

from moonstone_lab import ElfError, words
from moonstone_macho import bridge, extract
from moonstone_portir import evaluate, harness

RAW = words([0x8b010000, 0xd65f03c0])


def fixture(raw=RAW):
    start = 32+72+80
    return (struct.pack("<8I",0xfeedfacf,0x0100000c,0,1,1,152,0,0)
            +struct.pack("<II16sQQQQIIII",25,152,b"",0,len(raw),start,len(raw),7,7,1,0)
            +struct.pack("<16s16sQQ8I",b"__text",b"__TEXT",0,len(raw),start,2,0,0,0x80000400,0,0,0)
            +raw)


def mutate(offset, value):
    data = bytearray(fixture())
    struct.pack_into("<I",data,offset,value)
    return bytes(data)


class MachOTests(unittest.TestCase):
    def test_extract(self):
        self.assertEqual(extract(fixture()),(RAW,184))

    def test_bad_inputs(self):
        for offset,value in [(0,0xcafebabe),(4,0x01000007),(8,2),(12,2),(16,0),(20,153),
                             (28,1),(32,0xff),(36,8),(32+64,2),(104+48,0),
                             (104+52,1),(104+56,1),(104+60,1),(104+64,0)]:
            with self.subTest(offset=offset,value=value), self.assertRaises(ElfError):
                extract(mutate(offset,value))

    def test_all_truncations(self):
        data=fixture()
        for end in range(len(data)):
            with self.subTest(end=end), self.assertRaises(ElfError):
                extract(data[:end])

    def test_convert(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            program,receipt=bridge(fixture(),2,out)
            self.assertEqual(evaluate(program,[9,33]),42)
            self.assertFalse(receipt["native_executed"])
            self.assertTrue((out/"portable.c").is_file())

    def test_unsupported_code(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            with self.assertRaises(ElfError):
                bridge(fixture(words([0xd4000001,0xd65f03c0])),0,out)
            self.assertFalse(out.exists())

    @unittest.skipUnless(shutil.which("cc"),"native C compiler required")
    def test_native_original_fixture(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"
            program,_=bridge(fixture(),2,out)
            for args,expected in [([0,0],0),([20,22],42),([2**64-1,1],0),([9,100],109)]:
                (out/"harness.c").write_text(harness(program,args))
                for opt in ("-O0","-O2"):
                    subprocess.run(["cc","-std=c11","-Wall","-Wextra","-Werror",opt,
                                    "portable.c","harness.c","-o","fixture"],cwd=out,check=True,timeout=20)
                    actual=subprocess.check_output(["./fixture"],cwd=out,timeout=5,text=True)
                    self.assertEqual(int(actual),expected)


if __name__=="__main__":
    unittest.main()
