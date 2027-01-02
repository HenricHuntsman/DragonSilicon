"""Alpha009 legacy compatibility/receipt checks; no arbitrary input execution."""
from __future__ import annotations

import hashlib
import io
import json
import os
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import moonstone_lab as lab
import moonstone_convert as convert
import moonstone_inventory as inv
import moonstone_loader as loader
import moonstone_portir as portir
import moonstone_repair as repair
import moonstone_host as host


def fixture():
    return lab.make_elf(lab.words(lab.FIXTURES["add"][0]))


def sha(data):
    return hashlib.sha256(data).hexdigest()


class SharedIdentity(unittest.TestCase):
    def test_i386_same_identity_both_scanners(self):
        header = bytearray(fixture()[:52])
        header[4] = 1
        struct.pack_into("<H", header, 18, lab.EM_386)
        self.assertEqual(lab.inspect_stream(io.BytesIO(header), len(header))["architecture"], "x86")
        self.assertEqual(inv.elf_arch(header)["architecture"], "x86")

    def test_both_reject_class_machine_mismatch(self):
        data = bytearray(fixture())
        data[4] = 1
        for fn in (lambda: lab.inspect_stream(io.BytesIO(data), len(data)), lambda: inv.elf_arch(data)):
            with self.assertRaisesRegex(lab.ElfError, "machine/class mismatch"):
                fn()

    def test_both_reject_truncated_unsupported_machine(self):
        data = bytearray(fixture()[:24])
        struct.pack_into("<H", data, 18, lab.EM_X86_64)
        for fn in (lambda: lab.inspect_stream(io.BytesIO(data), len(data)), lambda: inv.elf_arch(data)):
            with self.assertRaisesRegex(lab.ElfError, "truncated"):
                fn()


class InputChecks(unittest.TestCase):
    def test_checked_input_has_no_unconditional_posix_flags(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp)/"src.S"
            p.write_bytes(b"mov w0,#7\r\nret\r\n")
            with patch.object(os,"O_NOFOLLOW",0,create=True), patch.object(os,"O_NONBLOCK",0,create=True):
                self.assertEqual(convert.read_source(p).encode(), p.read_bytes())
                self.assertEqual(loader.read_regular(p), p.read_bytes())
                self.assertEqual(lab.read_bounded(p,len(p.read_bytes())), p.read_bytes())

    def test_symlink_rejected_even_without_flag(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source"; p.write_bytes(b"abc")
            link=Path(tmp)/"link"
            try:
                link.symlink_to(p)
            except (OSError, NotImplementedError):
                self.skipTest("host does not permit symlink fixture creation")
            with patch.object(os,"O_NOFOLLOW",0,create=True):
                with self.assertRaises(OSError):
                    lab.read_bounded(link,3)

    def test_mutation_detected_before_return(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"source";p.write_bytes(b"abc")
            with self.assertRaisesRegex(lab.ElfError,"changed or replaced"):
                with lab.checked_regular(p) as (stream, _):
                    self.assertEqual(stream.read(),b"abc")
                    with p.open("ab") as out: out.write(b"d")

    def test_descriptor_path_replacement_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"input";p.write_bytes(b"abc")
            alternate=Path(tmp)/"other";alternate.write_bytes(b"abc")
            try:
                with self.assertRaisesRegex(lab.ElfError,"changed or replaced"):
                    with lab.checked_regular(p):
                        alternate.replace(p)
            except PermissionError:
                self.skipTest("host disallows replacement of an open file")

    def test_size_limit_and_directory_refused(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"input";p.write_bytes(b"abc")
            with self.assertRaises(lab.ElfError):lab.read_bounded(p,2)
            with self.assertRaises(OSError):lab.read_bounded(Path(tmp),10)

    def test_growing_stream_hash_fails(self):
        data=fixture()
        with self.assertRaisesRegex(lab.ElfError,"grew"):
            lab.inspect_open(io.BytesIO(data+b"x"), SimpleNamespace(st_size=len(data)))

    def test_stream_hash_exact_bytes(self):
        data=fixture()
        receipt=lab.inspect_open(io.BytesIO(data),SimpleNamespace(st_size=len(data)))
        self.assertEqual(receipt["sha256"],sha(data))

    def test_inventory_drops_rows_on_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"fixture";p.write_bytes(fixture())
            def mutate(stream, size, arch):
                with p.open("ab") as out:out.write(b"x")
                return {"status":"inspected_program_headers"}
            report=inv.scan_partition(Path(tmp),binary_inspector=mutate)
            self.assertEqual(report["entries"],[])
            self.assertEqual(report["coverage"]["file_outcomes"],{"file_error":1})
            self.assertFalse(report["filesystem_scan_complete"])


class ScannerAndReceipts(unittest.TestCase):
    def test_legacy_scanner_counts_all_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"good").write_bytes(fixture())
            (root/"text").write_bytes(b"text")
            (root/"broken").write_bytes(b"\x7fELF")
            report=lab.scan(root,10)
            self.assertEqual(report["files_seen"],3)
            self.assertEqual(report["coverage"]["file_outcomes"],
                             {"elf_header_inspected":1,"not_elf":1,"file_error":1})
            self.assertEqual(report["error_count"],1)
            self.assertFalse(report["complete"])
            self.assertFalse(report["all_payloads_inspected"])

    def test_legacy_directory_limit_exposed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/"a").mkdir();(root/"b").mkdir()
            with patch.object(lab,"MAX_SCAN_DIRS",1):
                report=lab.scan(root,10)
            self.assertEqual(report["coverage"]["limits_hit"],["directory_entry_limit"])
            self.assertTrue(report["truncated"])

    def test_limits_reject_invalid_boolean_and_out_of_range(self):
        with tempfile.TemporaryDirectory() as tmp:
            for value in (True,0,-1,200001):
                for scanner in (lab.scan,inv.scan_partition):
                    with self.assertRaises(lab.ElfError):scanner(Path(tmp),value)

    def test_conversion_receipt_hash_is_file_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result"
            text="mov w0,#7\r\nret\r\n"
            result=convert.convert(text,"arm64","c",out)
            self.assertEqual(result["source_sha256"],sha(text.encode()))
            self.assertEqual(result["output_sha256"],sha((out/result["output"]).read_bytes()))

    def test_portable_receipt_hash_is_file_bytes(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result"
            text="mov x0,#7\r\nret\r\n"
            result=portir.output(portir.source_to_ir(text,"arm64"),text,out)
            self.assertEqual(result["generated_sha256"],sha((out/"portable.c").read_bytes()))

    def test_repair_receipt_exact_candidate(self):
        with tempfile.TemporaryDirectory() as tmp:
            out=Path(tmp)/"result"
            old=json.dumps(portir.prog(64,0,[["const",0,1],["ret",0]]))
            new=json.dumps(portir.prog(64,0,[["const",0,2],["ret",0]]),indent=2).replace("\n","\r\n")
            result=repair.stage(old,new,json.dumps([{"args":[],"expected":2}]),repair.sha(old),out)
            self.assertEqual(result["candidate_sha256"],sha((out/"candidate.json").read_bytes()))
            self.assertFalse(result["automatic_apply"])


class HostChecks(unittest.TestCase):
    def test_machine_names_are_normalised_without_guessing(self):
        for raw,expected in (("AMD64","x86_64"),("arm64","aarch64"),("i686","x86"),
                             ("riscv64","other_or_unknown")):
            self.assertEqual(host.normalise_machine(raw),expected)

    def test_rosetta_status_is_observed_not_inferred(self):
        with patch.object(host.subprocess,"run") as run:
            self.assertEqual(host.rosetta_status("Linux"),"not_applicable")
            run.assert_not_called()
            run.return_value=SimpleNamespace(returncode=0,stdout="1\n")
            self.assertEqual(host.rosetta_status("Darwin"),"translated")
            run.return_value=SimpleNamespace(returncode=0,stdout="0\n")
            self.assertEqual(host.rosetta_status("Darwin"),"not_translated")
            run.return_value=SimpleNamespace(returncode=1,stdout="")
            self.assertEqual(host.rosetta_status("Darwin"),"unknown")
            run.side_effect=subprocess.TimeoutExpired("sysctl",3)
            self.assertEqual(host.rosetta_status("Darwin"),"unknown")

    def test_presence_never_becomes_qualification(self):
        with patch.object(host.shutil,"which",return_value="/example/tool"), patch.object(host,"rosetta_status",return_value="unknown"):
            receipt=host.snapshot()
            self.assertTrue(all(receipt["tool_path_presence"].values()))
            self.assertFalse(receipt["toolchain_execution_verified"])
            self.assertFalse(receipt["native_guest_execution_verified"])
            self.assertFalse(receipt["physical_device_qualified"])


if __name__=="__main__":
    unittest.main()
