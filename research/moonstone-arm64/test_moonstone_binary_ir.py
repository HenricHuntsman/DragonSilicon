import struct
import tempfile
import unittest
from unittest.mock import patch
from types import SimpleNamespace
from pathlib import Path

import moonstone_binary_ir as m
from moonstone_lab import ElfError, OFFSET, words

class BinaryLiftTest(unittest.TestCase):
    def test_fixtures(self):
        for n,raw,args,expected in m.FIXTURES:
            with self.subTest(n=n):
                self.assertEqual(m.evaluate(m.lift(raw,len(args)),args),expected)
    def test_uninitialized(self):
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            m.lift(words([0x8b010000,m.RET]),1)
    def test_disallowed_registers_and_opcodes(self):
        for w in (0x910003e0,0x8b070000,0x8b010007,0x2a010000,0x8b010400,
                  0xab010000,0x14000001,0xd4000001,0xf9400000,0xd65f0000,0xf2800000):
            with self.subTest(w=hex(w)),self.assertRaises(ElfError):
                m.lift(words([w,m.RET]),2)
    def test_extent(self):
        for b in (b"",b"\x00",words([0xd2800000]),words([m.RET,m.RET]),words([m.RET]*257)):
            with self.subTest(b=b[:8]),self.assertRaises(ElfError):m.lift(b,1)
    def test_budget(self):
        with self.assertRaisesRegex(ElfError,"budget"):
            m.lift(words([0x91000400]*128+[m.RET]),1)
    def test_wrapper(self):
        raw=words([0x8b010000,m.RET])
        elf=m.oracle_elf(raw,[1,2])
        word=struct.unpack_from("<I",elf,OFFSET+8)[0]
        self.assertEqual(word,0x9400000b)
        self.assertEqual(elf[OFFSET+8+11*4:OFFSET+8+11*4+len(raw)],raw)
    def test_convert_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"converted"
            _,receipt=m.convert(words([0xd2800540,m.RET]),0,p)
            self.assertFalse(receipt["native_executed"])
            self.assertIn("42",(p/"portable.c").read_text())
            self.assertEqual(receipt["input_bytes"],8)
    def test_requested_oracle_missing(self):
        with tempfile.TemporaryDirectory() as tmp, self.assertRaisesRegex(ElfError,"oracle missing"):
            m.qualify(Path(tmp)/"out",qemu="moonstone-no-such-qemu")
    def test_oracle_executable(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"guest.elf"
            def run(cmd,**kwargs):
                self.assertTrue(p.stat().st_mode & 0o100)
                self.assertEqual(Path(cmd[1]),p)
                return SimpleNamespace(returncode=0,stdout=struct.pack("<Q",42),stderr=b"")
            with patch.object(m.subprocess,"run",side_effect=run):
                self.assertTrue(m.run_oracle("qemu",p,words([0xd2800540,m.RET]),[],42)["passed"])
