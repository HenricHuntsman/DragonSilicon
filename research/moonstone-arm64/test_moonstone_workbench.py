import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import moonstone_convert as convert
import moonstone_workbench as wb
from moonstone_lab import ElfError
from test_moonstone_alpha002 import fixture
from test_moonstone_sort import arm32_header


class Converter(unittest.TestCase):
    def test_fixture_values(self):
        for isa, source, expected in convert.FIXTURES:
            with self.subTest(isa=isa, source=source):
                self.assertEqual(convert.evaluate(convert.parse(source, isa)), expected)

    def test_all_target_routes(self):
        for isa, source, expected in (convert.FIXTURES[i] for i in (1,2,3,5)):
            code = convert.parse(source, isa)
            for target in convert.TARGETS:
                result = convert.emit(code, target)
                self.assertIn("moonstone_converted", result)
                if target in ("arm32", "arm64"):
                    body = convert.emit_body(code, target) + ("bx lr" if target == "arm32" else "ret")
                    self.assertEqual(convert.evaluate(convert.parse(body, target)), expected)

    def test_aliased_subtraction_uses_scratch(self):
        code = convert.parse("mov w0, #5\nmov w1, #12\nsub w1, w0, w1\nmov w0, w1\nret", "arm64")
        self.assertIn("mov edi, eax\n    sub edi, ecx\n    mov ecx, edi",convert.emit(code,"x86_64"))
        self.assertEqual(convert.evaluate(code),convert.MASK-6)

    def test_invalid_sources_refused(self):
        invalid = ["mov w0, #1\nsvc #0\nret", "mov w0,#1\nldr w1,[x0]\nret",
                   ".include \"outside\"\nret", "add w0,w0,#1\nret", "mov w4,#1\nret",
                   "mov w0,#70000\nret", "mov w0,#1\nret\nmov w0,#2",
                   "mov w0,#1", "ret", "mov w0,#1\nloop: ret", "mov w0,#1; ret",
                   "mov w0,#1\nadd w0,w0,#4096\nret", "mov w0,#1\nbl target\nret"]
        for source in invalid:
            with self.subTest(source=source), self.assertRaises(ElfError):
                convert.parse(source,"arm64")

    def test_unsupported_target_immediates(self):
        code = convert.parse("mov eax, 4294967295\nret", "x86_64")
        for target in ("arm32","arm64"):
            with self.assertRaises(ElfError):
                convert.emit(code,target)

    def test_no_overwrite_and_receipts(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); source=root/"source.s"; source.write_text("mov w0,#7\nret")
            original=source.read_bytes()
            out=root/"generated"
            report=convert.convert(convert.read_source(source),"arm64","c",out)
            self.assertEqual(report["reference_result"],7)
            self.assertEqual(report["status"],"generated_unqualified")
            self.assertFalse(report["executed"])
            self.assertEqual(original,source.read_bytes())
            self.assertEqual(report, json.loads((out/"conversion.json").read_text()))
            with self.assertRaises(FileExistsError):
                convert.convert(convert.read_source(source),"arm64","c",out)
            self.assertEqual(original,source.read_bytes())

    def test_symlink_and_oversized_input_refused(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); p=root/"source"; p.write_text("X"*(convert.MAX_SOURCE+1))
            with self.assertRaises(ElfError):
                convert.read_source(p)
            link=root/"link"; link.symlink_to(p)
            with self.assertRaises(OSError):
                convert.read_source(link)

    def test_budget_and_register_validation(self):
        with self.assertRaises(ElfError):
            convert.parse("mov w0,#1\n"*257+"ret","arm64")
        with self.assertRaises(ElfError):
            convert.parse("mov r0,#256\nbx lr","arm32")
        with self.assertRaises(ElfError):
            convert.parse("mov eax, 4294967296\nret","x86_64")

    def test_unqualified_ir_rejected(self):
        bad = (convert.Instruction("mov", 0, convert.Operand("reg",1)),)
        with self.assertRaises(ElfError):
            convert.emit(bad,"c")


class Workbench(unittest.TestCase):
    def test_area_and_dependency_routes(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            files={"kernel/arch/arm64/cpu.S":"mov w0,#1\nret", "drivers/dev.c":
                   '#include "dev.h"\n#include <stdio.h>\n#if __aarch64__\nasm("nop");\n#endif',
                   "drivers/dev.h":"#pragma once", "apps/main.py":"import os\nfrom . import local\n",
                   "tests/broken.py":"def f(\n", "Android.bp":"cc_library {}",
                   "lib/lib.c":'#include "missing.h"\n', "app/native.so":None}
            for rel,data in files.items():
                p=root/rel; p.parent.mkdir(parents=True,exist_ok=True)
                if data is None: p.write_bytes(fixture())
                else: p.write_text(data)
            (root/"legacy").write_bytes(arm32_header())
            r=wb.workbench({"googlebook":root})
            rows={row["path"]:row for row in r["trees"]["googlebook"]["source_entries"]}
            self.assertEqual(rows["kernel/arch/arm64/cpu.S"]["area"],"kernel_or_arch")
            self.assertEqual(rows["kernel/arch/arm64/cpu.S"]["strict_converter_source_isas"],["arm64"])
            self.assertEqual(rows["drivers/dev.c"]["area"],"driver_or_hal")
            self.assertEqual(rows["drivers/dev.c"]["conversion_route"],"architecture_porting_review")
            self.assertIn("arm64",rows["drivers/dev.c"]["content_target_hints"])
            self.assertEqual(rows["drivers/dev.c"]["dependency_hints"][0]["candidates"],["drivers/dev.h"])
            self.assertEqual(rows["lib/lib.c"]["dependency_hints"][0]["resolution"],"not_found_in_scanned_source_entries")
            self.assertEqual(rows["apps/main.py"]["syntax"],"python_ast_parsed")
            self.assertEqual(rows["tests/broken.py"]["syntax"],"python_parse_failed")
            self.assertEqual(r["trees"]["googlebook"]["route_counts"]["arm64_binary_translation_review"],1)
            self.assertEqual(r["trees"]["googlebook"]["route_counts"]["arm32_binary_runtime_review"],1)
            self.assertFalse(r["dependency_graph_complete"])
            self.assertFalse(r["sources_changed"])
            self.assertFalse(r["executed"])

    def test_budget_and_undecodable_source(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); (root/"a.py").write_bytes(b"\xff")
            (root/"b.c").write_bytes(b"x"*100)
            with patch.object(wb,"MAX_READ",10):
                r=wb.workbench({"shared":root})
            self.assertFalse(r["source_content_complete_within_classified_entries"])
            rows=r["trees"]["shared"]["source_entries"]
            self.assertEqual(rows[0]["findings"],["non_utf8_content"])
            self.assertEqual(rows[1]["findings"],["content_budget_or_file_limit"])

    def test_ambiguous_include_and_no_auto_repair(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for rel in ("one/config.h","two/config.h","src/main.c"):
                p=root/rel; p.parent.mkdir(parents=True,exist_ok=True)
                p.write_text('#include "config.h"\n' if rel.endswith(".c") else "// test")
            result=wb.workbench({"linux":root})
            row=next(r for r in result["trees"]["linux"]["source_entries"] if r["path"]=="src/main.c")
            self.assertEqual(row["dependency_hints"][0]["resolution"],"ambiguous_tree_candidates")
            self.assertFalse(result["sources_changed"])

    def test_unrecognized_assembly_not_rewritten(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp); p=root/"unsupported.S"; p.write_text("ldr x0,[x1]\nret")
            result=wb.workbench({"arm64":root})
            row=result["trees"]["arm64"]["source_entries"][0]
            self.assertEqual(row["conversion_route"],"assembly_manual_review")
            self.assertEqual(p.read_text(),"ldr x0,[x1]\nret")


if __name__ == "__main__":
    unittest.main()
