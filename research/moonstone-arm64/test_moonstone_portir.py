import json
import tempfile
import unittest
from pathlib import Path

import moonstone_portir as ir
import moonstone_repair as repair
from moonstone_lab import ElfError
from moonstone_workbench import workbench


class PortIR(unittest.TestCase):
    def test_fixtures(self):
        for name,p,args,expected in ir.FIXTURES:
            with self.subTest(name=name):
                self.assertEqual(ir.evaluate(p,args),expected)
                self.assertIn("moonstone_portable",ir.emit_c(p))

    def test_join_rejects_uninitialized_register(self):
        p=ir.prog(64,1,[["eqz",0,3],["const",1,5],["jmp",4],["const",2,6],["ret",1]])
        with self.assertRaisesRegex(ElfError,"uninitialized"):
            ir.validate(p)

    def test_join_rejects_uninitialized_memory(self):
        p=ir.prog(64,1,[["eqz",0,3],["store",0,0],["jmp",4],["const",1,6],["load",2,0],["ret",2]])
        with self.assertRaisesRegex(ElfError,"uninitialized memory"):
            ir.validate(p)

    def test_all_paths_initialized(self):
        p=ir.prog(64,1,[["eqz",0,3],["store",0,0],["jmp",5],["const",1,6],
                        ["store",0,1],["load",2,0],["ret",2]])
        self.assertEqual(ir.evaluate(p,[0]),6)
        self.assertEqual(ir.evaluate(p,[9]),9)

    def test_bounds_and_termination(self):
        invalid=[
            ir.prog(64,0,[["jmp",0]]),
            ir.prog(64,0,[["const",0,1]]),
            ir.prog(64,0,[["const",0,1],["ret",0],["ret",0]]),
            ir.prog(64,0,[["const",8,1],["ret",0]]),
            ir.prog(64,0,[["const",0,1],["store",16,0],["ret",0]]),
            ir.prog(32,0,[["const",0,2**32],["ret",0]]),
            ir.prog(64,0,[["const",0,True],["ret",0]]),
            ir.prog(64,0,[["call",0],["ret",0]]),
        ]
        for p in invalid:
            with self.subTest(p=p),self.assertRaises(ElfError):
                ir.validate(p)

    def test_bad_args(self):
        p=ir.prog(32,1,[["ret",0]])
        for args in ([],[True],[2**32],[-1]):
            with self.assertRaises(ElfError):
                ir.evaluate(p,args)

    def test_adapters_semantics(self):
        p=ir.source_to_ir("mov x2,#4\nlsl x0,x0,x2\neor x0,x0,x1\nret","arm64",2)
        self.assertEqual(ir.evaluate(p,[2,1]),33)
        p=ir.source_to_ir("mov rax,rdi\nsub rax,rsi\nret","x86_64",2)
        self.assertEqual(ir.evaluate(p,[1,2]),2**64-1)

    def test_adapters_reject_unsafe_or_misleading_source(self):
        bad=["mov x0,#1\nsvc #0\nret","mov x0,#1\nldr x0,[x1]\nret",
             "mov x0,#1\ncbz x0,missing\nret","loop:\nmov x0,#1\nb loop",
             "mov x0,#1\norr x0,x0,#5\nret","mov x7,#1\nmov x0,x7\nret",
             "mov x0,#65536\nret","mov x0,#1\nadds x0,x0,#1\nret"]
        for src in bad:
            with self.subTest(src=src),self.assertRaises(ElfError):
                ir.source_to_ir(src,"arm64")
        with self.assertRaises(ElfError):
            ir.source_to_ir("mov rax,1\nadd rax,4294967295\nret","x86_64")

    def test_strict_json_duplicate_keys(self):
        with self.assertRaises(ElfError):
            ir.parse_json('{"schema":"moonstone-portir-v1","bits":64,"bits":32,"args":0,"code":[["const",0,1],["ret",0]]}')

    def test_output_no_overwrite(self):
        p=ir.prog(64,0,[["const",0,4],["ret",0]])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"out"; r=ir.output(p,json.dumps(p),out)
            self.assertFalse(r["native_executed"])
            self.assertEqual(json.loads((out/"program.json").read_text()),p)
            with self.assertRaises(FileExistsError):
                ir.output(p,json.dumps(p),out)

    def test_scanner_routes_no_argument_wide_body(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"leaf.S").write_text("mov x0,#4\nret")
            result=workbench({"arm64":root})
            row=result["trees"]["arm64"]["source_entries"][0]
            self.assertEqual(row["conversion_route"],"portable64_ir_candidate")
            self.assertEqual(row["portable64_converter_source_isas"],["arm64"])


def program(op):
    return json.dumps(ir.prog(64,2,[[op,2,0,1],["ret",2]]),indent=2)+"\n"


class Repair(unittest.TestCase):
    def test_reproduced_bug_fixed_and_original_untouched(self):
        before=program("sub"); after=program("add")
        cases=json.dumps([{"args":[4,3],"expected":7},{"args":[0,0],"expected":0}])
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); original=root/"original.json"; original.write_text(before)
            out=root/"review"
            r=repair.stage(original.read_text(),after,cases,repair.sha(before),out)
            self.assertEqual(r["status"],"candidate_fixed_vectors_review_required")
            self.assertEqual(r["baseline_failures"],1)
            self.assertEqual(r["candidate_failures"],0)
            self.assertFalse(r["automatic_apply"])
            self.assertEqual(original.read_text(),before)
            self.assertTrue((out/"candidate.c").exists())

    def test_rejected_regression_only_evidence(self):
        before=program("add"); after=program("sub")
        cases=json.dumps([{"args":[4,3],"expected":7}])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"review"
            r=repair.stage(before,after,cases,repair.sha(before),out)
            self.assertEqual(r["regressions"],1)
            self.assertEqual(r["status"],"candidate_rejected")
            self.assertFalse((out/"candidate.c").exists())

    def test_stale_hash_and_duplicate_vectors(self):
        before=program("sub"); after=program("add")
        cases=json.dumps([{"args":[4,3],"expected":7}])
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"review"
            with self.assertRaisesRegex(ElfError,"hash mismatch"):
                repair.stage(before,after,cases,"0"*64,out)
            self.assertFalse(out.exists())
            repeated=json.dumps([{"args":[4,3],"expected":7}]*2)
            with self.assertRaisesRegex(ElfError,"duplicate argument"):
                repair.stage(before,after,repeated,repair.sha(before),out)

    def test_no_reproduced_bug_not_claimed_fixed(self):
        before=program("sub"); after=program("add")
        with tempfile.TemporaryDirectory() as tmp:
            r=repair.stage(before,after,'[{"args":[4,0],"expected":4}]',repair.sha(before),Path(tmp)/"review")
            self.assertEqual(r["status"],"no_reproduced_defect_review_required")
            self.assertFalse(r["full_equivalence_verified"])




class PortIRV2(unittest.TestCase):
    def test_partial_store_preserves_neighbors(self):
        p=ir.prog(64,2,[["memstore",0,8,0],["memstore",2,2,1],
                        ["memload",0,0,8],["ret",0]],version=2)
        self.assertEqual(ir.evaluate(p,[0x1122334455667788,0xaabb]),0x11223344aabb7788)
        self.assertIn("(uint8_t)",ir.emit_c(p))

    def test_split_initialization(self):
        p=ir.prog(64,2,[["memstore",0,4,0],["memstore",4,4,1],
                        ["memload",0,0,8],["ret",0]],version=2)
        self.assertEqual(ir.evaluate(p,[0x89abcdef,0x12345678]),0x1234567889abcdef)

    def test_missing_and_join_bytes_rejected(self):
        for code in (
            [["memstore",0,4,0],["memload",0,0,8],["ret",0]],
            [["eqz",0,3],["memstore",0,8,0],["jmp",4],["memstore",0,4,0],
             ["memload",0,0,8],["ret",0]],
        ):
            with self.subTest(code=code),self.assertRaisesRegex(ElfError,"uninitialized memory"):
                ir.validate(ir.prog(64,1,code,version=2))

    def test_invalid_width_alignment_extent_and_schema(self):
        for off,width in ((127,2),(1,4),(-1,1),(128,1),(0,3),(0,True)):
            with self.subTest(off=off,width=width),self.assertRaises(ElfError):
                ir.validate(ir.prog(64,1,[["memstore",off,width,0],["ret",0]],version=2))
        with self.assertRaises(ElfError):
            ir.validate(ir.prog(64,1,[["memstore",0,1,0],["ret",0]]))
        with self.assertRaises(ElfError):
            ir.validate(ir.prog(32,1,[["ret",0]],version=2))
        with self.assertRaises(ElfError):
            ir.validate(ir.prog(64,1,[["store",0,0],["ret",0]],version=2))
        with self.assertRaises(ElfError):
            ir.validate(ir.prog(64,9,[["ret",0]],version=2))

    def test_w_register_result(self):
        p=ir.prog(64,1,[["insert16",0,0x1234,16,32],["ret",0]],version=2)
        self.assertEqual(ir.evaluate(p,[0xffffffffffaa5678]),0x12345678)
        self.assertEqual(ir.evaluate(ir.prog(64,1,[["low32",0,0],["ret",0]],version=2),
                                     [0xffff000012345678]),0x12345678)


if __name__=="__main__":
    unittest.main()
