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
        for w in (0x910003e0,0x8b080000,0x8b010008,0x2a210000,0x8b010400,
                  0xab010000,0x14000000,0x94000001,0xd4000001,0xf9400000,0xd65f0000,0x72c00000):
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

    def test_branch_fixups_expanded_ir(self):
        raw=words([0xb5000060,0x91001c00,0x14000002,0x91000800,m.RET])
        ir=m.lift(raw,1)
        self.assertEqual(ir["code"][0],["nez",0,4])
        self.assertEqual(ir["code"][3],["jmp",6])
        self.assertEqual(m.evaluate(ir,[3]),5)
    def test_branch_targets_invalid(self):
        for w in (0x14000000,0x17ffffff,0x14000003,0xb4000000,0xb4ffffe0,0xb4000060,
                  0x34000000,0xb400003f):
            with self.subTest(w=hex(w)),self.assertRaises(ElfError):
                m.lift(words([w,m.RET]),1)
    def test_branch_requires_all_paths_initialized(self):
        # CBZ bypasses initialization of x1.
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            m.lift(words([0xb4000040,0xd2800021,0x8b010000,m.RET]),1)
    def test_branch_unreachable_instruction(self):
        with self.assertRaisesRegex(ElfError,"unreachable"):
            m.lift(words([0x14000002,0xd2800000,m.RET]),1)

    def test_bad_stack_frames(self):
        for raw in (
            [0xd10023ff,0x910023ff,m.RET],
            [0xd10043ff,0xf9000be0,0x910043ff,m.RET],
            [0xd10043ff,0xf94003e0,0x910043ff,m.RET],
            [0xd10043ff,m.RET],
            [0xd10043ff,0xb4000040,0x910043ff,m.RET],
            [0xf90003e0,m.RET],
            [0xd10043ff,0x910043ff,0xf90003e0,m.RET],
        ):
            with self.subTest(raw=raw),self.assertRaises(ElfError):
                m.lift(words(raw),1)

    def test_stack_join_initialization(self):
        with self.assertRaisesRegex(ElfError,"uninitialized memory"):
            m.lift(words([0xd10043ff,0xb4000040,0xf90003e0,0xf94003e0,0x910043ff,m.RET]),1)

    def test_byte_initialization_and_frame_bounds(self):
        for raw in (
            [0xd10043ff,0xb90003e0,0xf94003e0,0x910043ff,m.RET],
            [0xd10043ff,0x390043e0,0x910043ff,m.RET],
            [0xd10043ff,0xf90003e0,0xb94013e0,0x910043ff,m.RET],
            [0xd10043ff,0xb4000040,0x390003e1,0x394003e0,0x910043ff,m.RET],
        ):
            with self.subTest(raw=raw),self.assertRaises(ElfError):
                m.lift(words(raw),2)

    def test_move_keep_requires_initialized_register(self):
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            m.lift(words([0xf2800000,m.RET]),0)

    def test_full_width_oracle_arguments(self):
        raw=words([0x8b070000,m.RET])
        elf=m.oracle_elf(raw,[0x1000200030004,0,0,0,0,0,0,9])
        insn=list(struct.iter_unpack("<I",elf[OFFSET:OFFSET+44]))
        self.assertEqual(insn[:4],[(0xd2800080,),(0xf2a00060,),(0xf2c00040,),(0xf2e00020,)])
        self.assertEqual(insn[-1],(0xd2800127,))
