"""Offline test of the receipt gate, fixed ELF and existing reference process.

Native receipt fixtures in these tests are artificial; they are not native
execution evidence. CI separately invokes the Rust test and QEMU.
"""
import copy
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import moonstone_checked as c
from moonstone_lab import ElfError, sha
from moonstone_loader import PF_R, PF_W, PF_X, load_image


def mock_receipt(name):
    first, second, source = c.fixture(name)
    _, _, ret, status, stdout = c.CASES[name]
    pc = c.NATIVE_PC + len(first)
    resume = pc + 4

    def identity(entry, payload):
        return {"entry":entry, "address_space":7, "source_sha256":sha(payload),
                "native_sha256":"a"*64, "compiler_source_sha256":"b"*64,
                "native_bytes":64, "abi":"mocked", "target":"mocked",
                "memory_model":"checked-normal-wb-all-writers-reservations-lse-ordered-memory-v2"}

    return {"name":name, "source_sha256":sha(source),
            "first_block":identity(c.NATIVE_PC, first),
            "second_block":identity(resume, second),
            "first_svc_pc":pc, "resume_pc":resume, "last_svc_pc":resume+len(second),
            "service_return":ret, "exit":status, "loaded_value":65, "memory_value":65,
            "stdout_bytes":stdout, "native_svc_executed":False,
            "host_syscalls_forwarded":False}


class FixedFixture(unittest.TestCase):
    def test_position_relative_data_address_and_two_stops(self):
        for name in c.CASES:
            first, second, source = c.fixture(name)
            word = struct.unpack_from("<I", first)[0]
            imm21 = ((word >> 5) & 0x7ffff) << 2 | ((word >> 29) & 3)
            self.assertEqual(word & 31, 1)
            self.assertEqual(c.NATIVE_PC + imm21, c.NATIVE_DATA)
            self.assertEqual(c.ENTRY + imm21, c.DATA)
            self.assertEqual(first[-4:], struct.pack("<I",c.BRANCH_NEXT))
            self.assertEqual(second[-4:], struct.pack("<I",c.BRANCH_NEXT))
            self.assertEqual(source[len(first):len(first)+4],struct.pack("<I",c.SVC))
            self.assertEqual(source[-4:],struct.pack("<I",c.SVC))

    def test_checked_elf_rx_rw_and_reference_service(self):
        for name in c.CASES:
            with self.subTest(name=name):
                elf = c.fixture_elf(name)
                image = load_image(elf)
                self.assertEqual(image.read(c.ENTRY,len(c.fixture(name)[2]),PF_X),c.fixture(name)[2])
                self.assertEqual(image.read(c.DATA,8,PF_R|PF_W),bytes(8))
                with self.assertRaises(ElfError):
                    image.read(c.DATA,1,PF_X)
                with self.assertRaises(ElfError):
                    image.read(c.ENTRY,1,PF_W)
                result = c.reference_service(name,elf)
                self.assertEqual(result["service_return"], c.CASES[name][2])
                self.assertEqual(result["exit"], c.CASES[name][3])
                self.assertEqual(result["stdout_bytes"], c.CASES[name][4])
                self.assertFalse(result["native_execution"])

    def test_unknown_fixture_rejected(self):
        with self.assertRaises(ElfError):
            c.fixture("external")


class EvidenceGate(unittest.TestCase):
    def log(self, rows):
        return "\n".join(c.MARKER+json.dumps(r) for r in rows)

    def test_requires_exactly_three_unique_native_receipts(self):
        rows = [mock_receipt(n) for n in c.CASES]
        log = "test engine::moonstone ... " + self.log(rows)
        self.assertEqual(set(c.parse_receipts(log)),set(c.CASES))
        for bad in (rows[:2], rows+[rows[0]], rows+[{"name":"unexpected"}]):
            with self.assertRaises(ElfError):
                c.parse_receipts(self.log(bad))

    def test_log_limit(self):
        with patch.object(c,"MAX_LOG",3), self.assertRaises(ElfError):
            c.parse_receipts("xxxx")

    def test_all_receipts_validate(self):
        for name in c.CASES:
            c.check_native(name,mock_receipt(name))

    def test_wrong_identity_status_or_boundary_fails(self):
        row = mock_receipt("write")
        changes = [
            ("source_sha256","0"*64), ("first_svc_pc",0), ("resume_pc",0),
            ("last_svc_pc",0), ("service_return",True), ("exit",65),
            ("loaded_value",64), ("memory_value",0), ("stdout_bytes",[]),
            ("native_svc_executed",True), ("host_syscalls_forwarded",True),
        ]
        for field, value in changes:
            bad = {**row,field:value}
            with self.subTest(field=field), self.assertRaises(ElfError):
                c.check_native("write",bad)

    def test_wrong_block_profile_digest_or_resume_identity_fails(self):
        for field,value in (("entry",0),("address_space",0),("source_sha256","c"*64),
                            ("native_bytes",0),("native_sha256","bad"),
                            ("compiler_source_sha256","d"*64),
                            ("memory_model","raw"),("target","different"),("abi","different")):
            row=copy.deepcopy(mock_receipt("write"))
            row["second_block"][field]=value
            with self.subTest(field=field), self.assertRaises(ElfError):
                c.check_native("write",row)

    def test_mocked_qualification_checks_qemu_actual_output(self):
        native={n:mock_receipt(n) for n in c.CASES}
        def fake(cmd, cwd):
            name=Path(cmd[1]).stem
            return {"exit_code":c.CASES[name][3],
                    "stdout":bytes(c.CASES[name][4]).decode("ascii"),"stderr":""}
        with tempfile.TemporaryDirectory() as tmp, patch.object(c.shutil,"which",return_value="/fake/qemu"), \
                patch.object(c,"run_command",side_effect=fake):
            out=Path(tmp)/"qualified"
            report=c.qualify(native,"qemu",out)
            self.assertEqual(report["passed"],3)
            self.assertEqual(json.loads((out/"qualification.json").read_text()),report)
            self.assertFalse(report["android_compatible"])
        with tempfile.TemporaryDirectory() as tmp, patch.object(c.shutil,"which",return_value="/fake/qemu"), \
                patch.object(c,"run_command",return_value={"exit_code":0,"stdout":"","stderr":""}):
            report=c.qualify(native,"qemu",Path(tmp)/"failed")
            self.assertEqual(report["passed"],0)

    def test_invalid_native_receipt_does_not_run_qemu_for_case(self):
        native={n:mock_receipt(n) for n in c.CASES}
        native["write"]["memory_value"]=0
        with tempfile.TemporaryDirectory() as tmp, patch.object(c.shutil,"which",return_value="/fake/qemu"), \
                patch.object(c,"run_command",return_value={"exit_code":0,"stdout":"","stderr":""}) as run:
            result=c.qualify(native,"qemu",Path(tmp)/"failed")
            self.assertEqual(result["passed"],0)
            self.assertEqual(run.call_count,2)
            self.assertIn("load/store mismatch",result["cases"][0]["error"])


if __name__ == "__main__":
    unittest.main()
