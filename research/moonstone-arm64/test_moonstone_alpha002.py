"""Offline loader and Android filesystem/ZIP inventory regression tests."""
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import moonstone_lab as lab
import moonstone_loader as loader
import moonstone_inventory as inventory


BASE = lab.BASE
DATA = BASE + 0x1000
RELOC = DATA + 0x100
TARGET = DATA + 0x200
BIAS = 0x200000


def fixture(machine=lab.EM_AARCH64):
    source = bytearray(lab.make_elf(lab.words(lab.FIXTURES["add"][0])))
    struct.pack_into("<H", source, 18, machine)
    return source


def pie(rels=None, extra_tags=(), flags=6, memsize=0x300, etype=3, phdr_flags=5):
    source = fixture()
    size = 0x1180
    source.extend(bytes(size - len(source)))
    struct.pack_into("<H", source, 16, etype)
    struct.pack_into("<H", source, 56, 3)
    first = lab.PH64.pack(lab.PT_LOAD, phdr_flags, 0, BASE, BASE, 0x200, 0x200, 4096)
    second = lab.PH64.pack(lab.PT_LOAD, flags, 0x1000, DATA, DATA, 0x180, memsize, 4096)
    if rels is None:
        rels = [(TARGET, loader.R_AARCH64_RELATIVE, BASE + 0x180)]
    records = b"".join(loader.RELA.pack(*r) for r in rels)
    tags = [(loader.DT_RELA, RELOC), (loader.DT_RELASZ, len(records)),
            (loader.DT_RELAENT, loader.RELA.size), (loader.DT_RELACOUNT, len(rels)),
            (loader.DT_FLAGS_1, loader.DF_1_PIE), *extra_tags, (0, 0)]
    dynamic = b"".join(loader.DYN.pack(*r) for r in tags)
    third = lab.PH64.pack(lab.PT_DYNAMIC, 6, 0x1000, DATA, DATA, len(dynamic), len(dynamic), 8)
    source[64:64+168] = first + second + third
    source[0x1000:0x1000+len(dynamic)] = dynamic
    source[0x1100:0x1100+len(records)] = records
    return source


class Loader(unittest.TestCase):
    def test_four_fixture_entry_bytes(self):
        for name, (words, _) in lab.FIXTURES.items():
            with self.subTest(name=name):
                body = lab.words(words)
                source = lab.make_elf(body)
                image = loader.load_image(source)
                self.assertEqual(image.read(image.entry, len(body), lab.PF_X), body)
                self.assertFalse(image.report(source)["native_execution"])

    def test_static_pie_bias_bss_and_relocation(self):
        source = pie()
        img = loader.load_image(source, BIAS)
        self.assertEqual(img.entry, lab.ENTRY + BIAS)
        self.assertEqual(img.relocated, 1)
        self.assertEqual(img.read(TARGET + BIAS, 8), struct.pack("<Q", BIAS+BASE+0x180))
        self.assertEqual(img.read(TARGET + BIAS + 8, 12), bytes(12))
        self.assertFalse(img.report(source)["android_compatible"])

    def test_zero_relative_relocations(self):
        img = loader.load_image(pie([]), BIAS)
        self.assertEqual(img.relocated, 0)

    def test_reject_non_arm(self):
        with self.assertRaisesRegex(lab.ElfError, "unsupported ARM64"):
            loader.load_image(fixture(lab.EM_X86_64))

    def test_exec_bias_rejected(self):
        with self.assertRaisesRegex(lab.ElfError, "ET_EXEC"):
            loader.load_image(fixture(), BIAS)

    def test_unaligned_bias_rejected(self):
        with self.assertRaisesRegex(lab.ElfError, "page-aligned"):
            loader.load_image(pie(), 1)

    def test_segment_bias_alignment(self):
        source = pie()
        struct.pack_into("<Q", source, 64+48, 0x200000)
        with self.assertRaisesRegex(lab.ElfError, "bias violates"):
            loader.load_image(source, 0x1000)

    def test_writable_exec_rejected(self):
        with self.assertRaisesRegex(lab.ElfError, "writable executable"):
            loader.load_image(pie(phdr_flags=7), BIAS)

    def test_memory_limit(self):
        with self.assertRaisesRegex(lab.ElfError, "memory limit"):
            loader.load_image(pie(memsize=loader.MAX_MEMORY), BIAS)

    def test_overlap_rejected(self):
        source = pie()
        # Extend the first LOAD's memory into the next LOAD.
        struct.pack_into("<Q", source, 64+40, 0x1001)
        with self.assertRaisesRegex(lab.ElfError, "overlapping"):
            loader.load_image(source, BIAS)

    def test_permission_boundary(self):
        img = loader.load_image(pie(), BIAS)
        with self.assertRaisesRegex(lab.ElfError, "permission"):
            img.write_u64(img.entry, 1)
        with self.assertRaisesRegex(lab.ElfError, "outside"):
            img.read(DATA + BIAS + 0x2fc, 8)
        with self.assertRaisesRegex(lab.ElfError, "outside"):
            img.read(TARGET + BIAS, 8, file_backed=True)

    def test_relocation_symbol_or_type_rejected(self):
        for info in (1026, (1 << 32) | loader.R_AARCH64_RELATIVE):
            with self.subTest(info=info), self.assertRaisesRegex(lab.ElfError, "relocation type"):
                loader.load_image(pie([(TARGET, info, 0)]), BIAS)

    def test_text_relocation_refused(self):
        with self.assertRaisesRegex(lab.ElfError, "permission"):
            loader.load_image(pie([(BASE+0x100, loader.R_AARCH64_RELATIVE, 0)]), BIAS)

    def test_duplicate_target_refused(self):
        record = (TARGET, loader.R_AARCH64_RELATIVE, 0)
        with self.assertRaisesRegex(lab.ElfError, "duplicate relocation"):
            loader.load_image(pie([record, record]), BIAS)

    def test_unsupported_dynamic_tag(self):
        with self.assertRaisesRegex(lab.ElfError, "unsupported dynamic tag"):
            loader.load_image(pie(extra_tags=[(1, 1)]), BIAS)  # DT_NEEDED

    def test_relocation_bias_overflow(self):
        with self.assertRaisesRegex(lab.ElfError, "overflow"):
            loader.load_image(pie([(TARGET, loader.R_AARCH64_RELATIVE, -BIAS-1)]), BIAS)

    def test_incorrect_relocation_offset(self):
        source = pie()
        struct.pack_into("<Q", source, 0x1008, DATA + 0x200)
        with self.assertRaisesRegex(lab.ElfError, "outside mapped"):
            loader.load_image(source, BIAS)

    def test_dynamic_offset_mismatch(self):
        source = pie()
        struct.pack_into("<Q", source, 64+2*56+8, 0x1010)
        with self.assertRaisesRegex(lab.ElfError, "not backed"):
            loader.load_image(source, BIAS)


class Inventory(unittest.TestCase):
    def test_architecture_classification(self):
        self.assertEqual(inventory.elf_arch(fixture()[:64])["disposition"], "translation_candidate")
        self.assertEqual(inventory.elf_arch(fixture(lab.EM_X86_64)[:64])["disposition"], "already_x86_64")
        self.assertIsNone(inventory.elf_arch(b"plain text"))
        with self.assertRaises(lab.ElfError):
            inventory.elf_arch(b"\x7fELF")

    def test_mixed_partition_and_mislabeled_apk_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"arm.so").write_bytes(fixture())
            (root/"native").write_bytes(fixture(lab.EM_X86_64))
            (root/"link").symlink_to(root/"arm.so")
            with zipfile.ZipFile(root/"app.apk", "w") as z:
                z.writestr("lib/x86_64/mislabel.so", fixture())
                z.writestr("lib/arm64-v8a/mislabel.so", fixture(lab.EM_X86_64))
                z.writestr("../escape.so", fixture())
            with zipfile.ZipFile(root/"module.apex", "w") as z:
                z.writestr("apex_payload.img", b"opaque")
            result = inventory.inventory({"system_a": root})
            self.assertEqual(result["architecture_counts"], {"aarch64": 3, "x86_64": 2})
            self.assertEqual(result["translation_candidates"], 3)
            self.assertEqual(result["opaque_payloads"], 1)
            self.assertFalse(result["all_payloads_inspected"])
            self.assertTrue(result["filesystem_scan_complete"])
            self.assertFalse((root.parent/"escape.so").exists())
            self.assertEqual(len(result["missing_partitions"]), 6)

    def test_bounds_and_bad_archives(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"bad.apk").write_bytes(b"not zip")
            (root/"z").write_bytes(fixture())
            report = inventory.scan_partition(root, 1)
            self.assertTrue(report["truncated"])
            self.assertFalse(report["filesystem_scan_complete"])
            self.assertEqual(len(report["errors"]), 1)

    def test_seven_partition_report(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            roots = {}
            for name in inventory.PARTITIONS:
                roots[name] = root/name
                roots[name].mkdir()
                (roots[name]/"native").write_bytes(fixture(lab.EM_X86_64))
            report = inventory.inventory(roots)
            self.assertEqual(report["missing_partitions"], [])
            self.assertEqual(report["architecture_counts"], {"x86_64": 7})
            self.assertTrue(report["filesystem_scan_complete"])
            self.assertFalse(report["executed"])


if __name__ == "__main__":
    unittest.main()
