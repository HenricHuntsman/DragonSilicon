"""Original independent semantic tests for Alpha025 bounded integer lifts."""
import unittest
from moonstone_lab import ElfError, words
from moonstone_binary_ir import lift, evaluate, RET, MASK


class Alpha025(unittest.TestCase):
    def test_every_ubfm_encoding(self):
        # Bit-by-bit oracle: no shared masks or shift lowering from lifter.
        value = 0x9e3779b97f4a7c15
        for r in range(64):
            for s in range(64):
                with self.subTest(r=r,s=s):
                    exp = 0
                    if s >= r:
                        pairs = ((i,i-r) for i in range(r,s+1))
                    else:
                        pairs = ((i,i+64-r) for i in range(s+1))
                    for src,dst in pairs:
                        if value & (1 << src):
                            exp |= 1 << dst
                    raw = words([0xd3400000|(r<<16)|(s<<10), RET])
                    self.assertEqual(evaluate(lift(raw,1),[value]),exp)

    def test_movk_every_halfword(self):
        for lane in range(4):
            for v in (0,1,0x8000,0xffff,0x1234):
                with self.subTest(lane=lane,v=v):
                    seed = 0x0123456789abcdef
                    expected = int.from_bytes(
                        seed.to_bytes(8,"little")[:2*lane]+v.to_bytes(2,"little")+
                        seed.to_bytes(8,"little")[2*lane+2:],"little")
                    code = words([0xf2800000|(lane<<21)|(v<<5),RET])
                    self.assertEqual(evaluate(lift(code,1),[seed]),expected)

    def test_movk_requires_initialized_value(self):
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            lift(words([0xf2800020,RET]),0)

    def test_variable_shifts_all_counts(self):
        for count in range(130):
            a=0x8000000000000001
            for word,expected in [(0x9ac12000,(a*(2**(count%64)))&MASK),
                                  (0x9ac12400,a//(2**(count%64)))]:
                with self.subTest(count=count,word=word):
                    self.assertEqual(evaluate(lift(words([word,RET]),2),[a,count]),expected)

    def test_tbz_tbnz_all_bits(self):
        for bit in range(64):
            for nz in (False,True):
                for bit_value in (0,1):
                    with self.subTest(bit=bit,nz=nz,bit_value=bit_value):
                        opcode=0x36000000|((bit>>5)<<31)|((bit&31)<<19)|(nz<<24)|(3<<5)
                        raw=words([opcode,0xd2800120,RET,0xd2800540,RET])
                        expected=42 if bool(bit_value)==nz else 9
                        self.assertEqual(evaluate(lift(raw,1),[bit_value<<bit]),expected)

    def test_bit_branch_after_expanded_movk(self):
        # TBZ on X0 jumps over a four-IR-op MOVK; target must be fixed up.
        raw=words([0x36000040,0xf2a00020,RET])
        self.assertEqual(evaluate(lift(raw,1),[0]),0)
        self.assertEqual(evaluate(lift(raw,1),[1]),65537)

    def test_refuses_unsupported_registers(self):
        for w in (0xf280001f,0xd34000e0,0x9ac72000,0x3600007f):
            with self.subTest(w=w),self.assertRaises(ElfError):
                lift(words([w,RET,RET,RET]),1)

    def test_refuses_other_hint_and_32bit_encodings(self):
        for w in (0xd503245f,0xd503203f,0x72800000,0x53007c00,0x1ac12000):
            with self.subTest(w=w),self.assertRaises(ElfError):
                lift(words([w,RET]),2)

    def test_bit_branch_targets_and_stack_restoration(self):
        for body in ([0x36000000,RET],[0x36ffffe0,RET],
                     [0x36000060,RET],
                     [0xd10043ff,0x36000040,0x910043ff,RET]):
            with self.subTest(body=body),self.assertRaises(ElfError):
                lift(words(body),1)

    def test_coherent_stack_bit_branch(self):
        raw=words([0xd10043ff,0xf90003e0,0x36000040,0xf90003e1,
                   0xf94003e0,0x910043ff,RET])
        self.assertEqual(evaluate(lift(raw,2),[0,13]),0)
        self.assertEqual(evaluate(lift(raw,2),[1,13]),13)

    def test_rejects_budget_after_expansion(self):
        with self.assertRaisesRegex(ElfError,"budget"):
            lift(words([0xf2800000]*64+[RET]),1)

    def test_uninitialized_bit_test(self):
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            lift(words([0x36000060,0xd2800120,RET,0xd2800540,RET]),0)
