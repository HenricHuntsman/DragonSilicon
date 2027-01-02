"""Mixed source/ELF sorting, provenance and architecture guard tests."""
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path

import moonstone_inventory as inventory
import moonstone_lab as lab
import moonstone_sort as sorter
from test_moonstone_alpha002 import fixture


def arm32_header(endian="<"):
    data = bytearray(52)
    data[:7] = b"\x7fELF\x01" + (b"\x01" if endian == "<" else b"\x02") + b"\x01"
    struct.pack_into(endian + "HHI", data, 16, 2, lab.EM_ARM, 1)
    return data


class SortTests(unittest.TestCase):
    def test_mixed_sources_and_actual_isa(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            google = root/"gb"; linux = root/"linuxsrc"
            google.mkdir(); linux.mkdir()
            for rel in ("Android.bp", "app/Main.kt", "arch/arm64/boot.S", "arch/arm/old.S"):
                p = google/rel
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_text("fixture source")
            (linux/"Makefile").write_text("test")
            (linux/"kernel.c").write_text("void f(void) {}")
            (google/"x86_64.so").write_bytes(fixture())
            (google/"arm64.bin").write_bytes(arm32_header())
            (linux/"arm64.c").write_bytes(fixture(lab.EM_X86_64))
            (linux/"be").write_bytes(arm32_header(">"))
            result = sorter.sort_trees({"googlebook": google, "linux": linux})
            self.assertEqual(result["target_groups"], {"arm64_translation_review": 1,
                "arm32_separate_runtime": 1, "x86_64_native_abi_review": 1,
                "x86_32_separate_abi_review": 0, "other_or_unsupported": 1})
            gb = result["trees"]["googlebook"]
            self.assertEqual(gb["source_kind_counts"], {"build configuration": 1, "Kotlin": 1, "assembly": 2})
            self.assertEqual(gb["source_path_hint_counts"], {"android": 1, "arm32": 1, "arm64": 1})
            self.assertEqual(result["trees"]["linux"]["source_kind_counts"], {"build configuration":1,"C":1})
            self.assertFalse(gb["origin_label_verified_os_abi"])
            self.assertFalse(result["executed"])

    def test_archive_and_opaque_payload(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with zipfile.ZipFile(root/"app.apk", "w") as z:
                z.writestr("lib/arm64-v8a/old.so", arm32_header())
                z.writestr("lib/x86_64/new.so", fixture())
            with zipfile.ZipFile(root/"nested.apex", "w") as z:
                z.writestr("apex_payload.img", b"opaque")
            result = sorter.sort_trees({"googlebook":root})
            self.assertEqual(result["target_groups"]["arm32_separate_runtime"],1)
            self.assertEqual(result["target_groups"]["arm64_translation_review"],1)
            self.assertFalse(result["all_payloads_inspected"])
            self.assertEqual(len(result["trees"]["googlebook"]["opaque_payloads"]),1)

    def test_metadata_skips_and_symlinks(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/".git").mkdir()
            (root/".git"/"hidden.c").write_text("hidden")
            (root/"code.c").write_text("test")
            (root/"link.py").symlink_to(root/"code.c")
            result = sorter.sort_trees({"shared":root})
            self.assertEqual(len(result["trees"]["shared"]["source_entries"]),1)
            self.assertIn(".git", result["trees"]["shared"]["skipped_directory_names"])

    def test_scan_limit_and_missing_roots(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"a.c").touch(); (root/"b.c").touch()
            self.assertFalse(sorter.sort_trees({"shared":root},1)["filesystem_scan_complete"])
            with self.assertRaises(lab.ElfError):
                sorter.sort_trees({"linux":root/"missing"})
            with self.assertRaises(lab.ElfError):
                sorter.sort_trees({"unrecognized":root})

    def test_machine_class_mismatch(self):
        data = bytearray(fixture()[:64])
        struct.pack_into("<H", data, 18, lab.EM_ARM)
        with self.assertRaises(lab.ElfError):
            inventory.elf_arch(data)

    def test_partition_target_matrix(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root/"a").write_bytes(arm32_header())
            result = inventory.inventory({"system_a":root})
            self.assertEqual(result["target_groups"]["arm32_separate_runtime"],1)
            self.assertEqual(result["partitions"]["system_a"]["target_groups"]["arm32_separate_runtime"],1)
            self.assertFalse(result["executed"])


if __name__ == "__main__":
    unittest.main()
