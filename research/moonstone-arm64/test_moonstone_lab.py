"""Offline ELF/parser and fixture-gate regression tests; no emulated execution."""
from __future__ import annotations

import io
import os
import struct
import tempfile
import unittest
from pathlib import Path

import moonstone_lab as lab


def sample():
    return bytearray(lab.make_elf(lab.words(lab.FIXTURES["add"][0])))


def inspect(data):
    return lab.inspect_stream(io.BytesIO(data), len(data))


class ElfFixtures(unittest.TestCase):
    def test_four_real_elf_containers(self):
        for name, (enc, expected) in lab.FIXTURES.items():
            with self.subTest(name=name):
                body = lab.words(enc)
                data = lab.make_elf(body)
                r = inspect(data)
                self.assertEqual(r["architecture"], "aarch64")
                self.assertEqual(r["entry_mapping"]["offset"], lab.OFFSET)
                self.assertEqual(data[lab.OFFSET:lab.OFFSET + len(body)], body)
                self.assertEqual(data[-8:], lab.EXIT_WRAPPER)
                self.assertFalse(r["execution_supported"])

    def test_x86_native_classified_separately(self):
        data = sample()
        struct.pack_into("<H", data, 18, lab.EM_X86_64)
        self.assertEqual(inspect(data)["status"], "already_x86_64")

    def test_arm32_not_accepted_as_arm64(self):
        data = sample()
        data[4] = 1
        struct.pack_into("<H", data, 18, lab.EM_ARM)
        self.assertEqual(inspect(data)["status"], "unsupported_format")

    def test_big_endian_not_loaded(self):
        data = sample()
        data[5] = 2
        struct.pack_into(">HHI", data, 16, 2, lab.EM_AARCH64, 1)
        self.assertEqual(inspect(data)["status"], "unsupported_format")

    def test_magic_and_truncation_rejected(self):
        for data in (b"", b"not ELF" * 8, sample()[:63]):
            with self.subTest(length=len(data)), self.assertRaises(lab.ElfError):
                inspect(data)

    def test_program_table_outside_file(self):
        data = sample()
        struct.pack_into("<Q", data, 32, len(data))
        with self.assertRaisesRegex(lab.ElfError, "table outside"):
            inspect(data)

    def test_program_header_count_bounded(self):
        data = sample()
        struct.pack_into("<H", data, 56, 65535)
        with self.assertRaisesRegex(lab.ElfError, "program header"):
            inspect(data)

    def test_load_file_range_bounded(self):
        data = sample()
        struct.pack_into("<Q", data, 64 + 8, 99999)
        with self.assertRaisesRegex(lab.ElfError, "file range"):
            inspect(data)

    def test_filesz_cannot_exceed_memsz(self):
        data = sample()
        struct.pack_into("<Q", data, 64 + 40, 8)
        with self.assertRaisesRegex(lab.ElfError, "memory extent"):
            inspect(data)

    def test_va_overflow_rejected(self):
        data = sample()
        struct.pack_into("<Q", data, 64 + 16, (1 << 64) - 16)
        with self.assertRaisesRegex(lab.ElfError, "memory extent"):
            inspect(data)

    def test_alignment_rejected(self):
        data = sample()
        struct.pack_into("<Q", data, 64 + 48, 3)
        with self.assertRaisesRegex(lab.ElfError, "alignment"):
            inspect(data)

    def test_entry_cannot_point_to_non_executable_segment(self):
        data = sample()
        struct.pack_into("<I", data, 64 + 4, 4)
        with self.assertRaisesRegex(lab.ElfError, "entry"):
            inspect(data)

    def test_unaligned_entry_rejected(self):
        data = sample()
        struct.pack_into("<Q", data, 24, lab.ENTRY + 1)
        with self.assertRaisesRegex(lab.ElfError, "unaligned"):
            inspect(data)

    def test_shared_object_has_no_execution_claim(self):
        data = sample()
        struct.pack_into("<H", data, 16, 3)
        struct.pack_into("<Q", data, 24, 0)
        r = inspect(data)
        self.assertIsNone(r["entry_mapping"])
        self.assertIn("dynamic relocations and load bias", r["blockers"])

    def with_headers(self, headers):
        data = sample()
        struct.pack_into("<H", data, 56, 1 + len(headers))
        for i, header in enumerate(headers):
            off = 64 + 56 * (i + 1)
            data[off:off + 56] = lab.PH64.pack(*header)
        return data

    def test_dynamic_tls_and_interpreter_are_blockers(self):
        # Build a larger layout: program header table must not overlap the payload.
        data = sample()
        data[256:256] = bytes(256)
        data += b"/system/bin/linker64\0"
        struct.pack_into("<H", data, 56, 4)
        struct.pack_into("<Q", data, 24, lab.ENTRY + 256)
        struct.pack_into("<Q", data, 64 + 32, len(data))
        struct.pack_into("<Q", data, 64 + 40, len(data))
        interp = b"/system/bin/linker64\0"
        headers = [(lab.PT_INTERP, 4, len(data) - len(interp), 0, 0, len(interp), len(interp), 1),
                   (lab.PT_DYNAMIC, 4, 0, 0, 0, 0, 0, 8),
                   (lab.PT_TLS, 4, 0, 0, 0, 0, 8, 8)]
        for i, header in enumerate(headers):
            off = 64 + 56 * (i + 1)
            data[off:off + 56] = lab.PH64.pack(*header)
        r = inspect(data)
        self.assertEqual(r["interpreter"], "/system/bin/linker64")
        self.assertTrue(r["dynamic"] and r["tls"])
        self.assertIn("guest TLS/thread pointer initialization", r["blockers"])
        self.assertFalse(r["execution_supported"])

    def test_ambiguous_exec_mapping_rejected(self):
        data = self.with_headers([lab.PH64.unpack_from(sample(), 64)])
        with self.assertRaisesRegex(lab.ElfError, "ambiguous"):
            inspect(data)

    def test_scan_distinguishes_elf_and_skips_symlinks(self):
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            (root / "a").write_bytes(sample())
            (root / "not-elf").write_text("sample")
            (root / "sym").symlink_to(root / "a")
            r = lab.scan(root, 10)
            self.assertEqual(r["architecture_counts"], {"aarch64": 1})
            self.assertTrue(r["complete"])
            self.assertFalse(r["executed"])
            self.assertTrue(lab.scan(root, 1)["truncated"])

    def test_file_sha_and_symlink_refusal(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "fixture"
            p.write_bytes(sample())
            self.assertEqual(lab.inspect_file(p)["sha256"], lab.sha(sample()))
            if hasattr(os, "O_NOFOLLOW"):
                q = p.with_name("link")
                q.symlink_to(p)
                with self.assertRaises(OSError):
                    lab.inspect_file(q)


class ReceiptGates(unittest.TestCase):
    def test_manifest_is_bound_to_source_and_native_bytes(self):
        src, native = b"\x00" * 8, b"\x90"
        manifest = {"kind": "raw_arm64_block_aot", "source_bytes": 4,
                    "source_sha256": lab.sha(src[:4]), "native_sha256": lab.sha(native),
                    "native_bytes": 1, "guest_base": lab.ENTRY, "verified": False}
        self.assertEqual(lab.check_native_manifest(manifest, native, src), 4)
        with self.assertRaisesRegex(lab.ElfError, "artifact mismatch"):
            lab.check_native_manifest(manifest, b"\x91", src)
        manifest["source_sha256"] = ""
        with self.assertRaisesRegex(lab.ElfError, "source digest"):
            lab.check_native_manifest(manifest, native, src)

    def test_run_stops_before_syscall_and_checks_register(self):
        body = lab.words(lab.FIXTURES["add"][0])
        report = {"kind": "native_block_run", "source_sha256": lab.sha(body),
                  "pc": lab.ENTRY + len(body), "outcome": {"reason": {"kind": "stop_address"},
                  "blocks_executed": 1}, "state": {"x": [42]}, "complete_binary_verified": False}
        lab.check_run(report, body, 42)
        report["outcome"]["reason"]["kind"] = "unsupported"
        with self.assertRaisesRegex(lab.ElfError, "stop reason"):
            lab.check_run(report, body, 42)
        report["outcome"]["reason"]["kind"] = "stop_address"
        report["state"]["x"] = [41]
        with self.assertRaisesRegex(lab.ElfError, "X0 mismatch"):
            lab.check_run(report, body, 42)


if __name__ == "__main__":
    unittest.main()
