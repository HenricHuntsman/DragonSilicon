"""Coverage accounting and build-routing regression fixtures (no real assets)."""
import os
import struct
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

import moonstone_inventory as inv
import moonstone_sort as sorter
import moonstone_workbench as wb
from moonstone_lab import ElfError
from test_moonstone_alpha002 import fixture
from test_moonstone_sort import arm32_header
from test_moonstone_elfmeta import dynamic_elf


def x86_header():
    data = arm32_header()
    struct.pack_into("<H", data, 18, inv.EM_386)
    return data


def typed_elf(kind):
    data = fixture()
    struct.pack_into("<H", data, 16, kind)
    return data


class Coverage(unittest.TestCase):
    def test_every_observed_file_accounted_for(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            (root/"src.c").write_text("int x;")
            (root/"unknown").write_bytes(b"plain")
            (root/"disk.img").write_bytes(b"opaque")
            (root/"native").write_bytes(fixture())
            (root/"broken").write_bytes(b"\x7fELF")
            (root/"link").symlink_to(root/"native")
            os.mkfifo(root/"pipe")
            (root/".git").mkdir()
            (root/".git"/"unvisited.c").write_text("test")
            (root/"dirlink").symlink_to(root/".git", target_is_directory=True)
            report = sorter.sort_trees({"shared":root})["trees"]["shared"]
            coverage = report["coverage"]
            self.assertEqual(coverage["file_outcomes"], {
                "file_error":1, "opaque_file":1, "symlink_file":1,
                "elf_header_identified":1, "special_file":1,
                "source_classified":1, "unclassified_regular_file":1})
            self.assertEqual(report["files_seen"],sum(coverage["file_outcomes"].values()))
            self.assertEqual(coverage["directory_skips"], {
                "configured_directory_exclusion":1, "symlink_directory":1})
            self.assertFalse(report["filesystem_scan_complete"])
            self.assertFalse(coverage["unvisited_descendant_counts_known"])
            self.assertEqual(report["opaque_payload_count"],1)

    def test_archive_accounting_and_abi_mismatch(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with zipfile.ZipFile(root/"app.apk","w") as z:
                z.writestr("lib/",b"")
                z.writestr("lib/x86/libnative.so",x86_header())
                z.writestr("lib/arm64-v8a/wrong.so",x86_header())
                z.writestr("lib/arm64-v8a/not-elf.so",b"not elf")
                z.writestr("classes.dex",b"dex")
                z.writestr("res/icon.png",b"fixture")
            report = wb.workbench({"googlebook":root})["trees"]["googlebook"]
            coverage = report["coverage"]
            self.assertEqual(coverage["archive_entries_seen"],6)
            self.assertEqual(sum(coverage["archive_entry_outcomes"].values()),6)
            self.assertEqual(coverage["archive_abi_mismatches"],1)
            self.assertEqual(report["target_groups"]["x86_32_separate_abi_review"],2)
            self.assertEqual(report["review_queue"]["archive_abi_mismatches"],1)
            self.assertEqual(report["route_counts"]["archive_abi_mismatch_review"],1)
            self.assertEqual(report["route_counts"]["x86_32_binary_abi_review"],1)
            self.assertEqual(report["opaque_payload_count"],1)
            self.assertFalse(report["all_payloads_inspected"])

    def test_archive_limit_includes_non_native_entries(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            with zipfile.ZipFile(root/"app.apk","w") as z:
                for i in range(5):
                    z.writestr(f"res/{i}",b"x")
            with patch.object(inv,"MAX_ARCHIVE_ENTRIES",2):
                result = inv.scan_partition(root)
            self.assertTrue(result["truncated"])
            self.assertEqual(result["coverage"]["archive_entries_seen"],2)
            self.assertEqual(result["coverage"]["limits_hit"],["archive_scan_limit"])
            self.assertEqual(result["coverage"]["file_outcomes"],{"archive_partially_scanned":1})

    def test_example_cap_preserves_counts(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for i in range(5):
                (root/f"{i}.img").touch()
            with patch.object(inv,"MAX_EXAMPLES",2):
                result = inv.scan_partition(root)
            self.assertEqual(result["opaque_payload_count"],5)
            self.assertEqual(len(result["opaque_payloads"]),2)
            self.assertEqual(result["coverage"]["file_outcomes"]["opaque_file"],5)
            self.assertEqual(len(result["coverage"]["examples_by_reason"]["opaque_file"]),2)

    def test_missing_partitions_not_complete(self):
        with tempfile.TemporaryDirectory() as temp:
            report=inv.inventory({"system_a":Path(temp)})
            self.assertTrue(report["filesystem_scan_complete"])
            self.assertFalse(report["all_expected_partitions_present"])
            self.assertFalse(report["partition_coverage_complete"])
            self.assertEqual(len(report["missing_partitions"]),6)

    def test_archive_error_accounts_attempt(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            with zipfile.ZipFile(root/"bad.apk","w") as z:
                z.writestr("lib/arm64-v8a/a.so",b"\x7fELF")
            result=inv.scan_partition(root)
            self.assertFalse(result["filesystem_scan_complete"])
            self.assertEqual(result["coverage"]["archive_entry_outcomes"],{"archive_native_member_error":1})
            self.assertEqual(result["coverage"]["file_outcomes"],{"file_error":1})
            self.assertEqual(result["entries"],[])

    def test_directory_limit_reason(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"a").mkdir(); (root/"b").mkdir()
            with patch.object(inv,"MAX_DIRECTORY_ENTRIES",1):
                report=inv.scan_partition(root)
            self.assertTrue(report["truncated"])
            self.assertEqual(report["coverage"]["limits_hit"],["directory_entry_limit"])
            self.assertEqual(report["coverage"]["directory_entries_seen"],1)

    def test_file_limit_reason(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"a").touch(); (root/"b").touch()
            report=inv.scan_partition(root,1)
            self.assertEqual(report["coverage"]["limits_hit"],["file_limit"])
            self.assertEqual(report["files_seen"],1)


class WorkRouting(unittest.TestCase):
    def test_sort_x86_family_distinguishes_explicit_32bit(self):
        self.assertEqual(sorter.classify_source("arch/x86/start.S")["path_target_hints"],["x86_family"])
        self.assertEqual(sorter.classify_source("arch/i686/start.S")["path_target_hints"],["x86_32"])
        arch=inv.elf_arch(x86_header())
        self.assertEqual(arch["architecture"],"x86")
        mislabeled=fixture()
        struct.pack_into("<H",mislabeled,18,inv.EM_386)
        with self.assertRaisesRegex(ElfError,"machine/class mismatch"):
            inv.elf_arch(mislabeled[:64])

    def test_modules_objects_core_and_unknown_never_process_candidates(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            for name,kind in (("driver.ko",1),("module.o",1),("crash.core",4),("unknown",0),("app",2)):
                (root/name).write_bytes(typed_elf(kind))
            report=wb.workbench({"linux":root})["trees"]["linux"]
            self.assertEqual(report["route_counts"],{
                "arm64_binary_translation_review":1,"kernel_module_native_rebuild_review":1,
                "relocatable_object_rebuild_review":1,"core_dump_diagnostic_only":1,
                "unsupported_elf_type_review":1})
            self.assertEqual(report["dependency_closure_plan"]["dependency_first_candidates"],["app"])
            self.assertEqual(report["review_queue"]["dependency_plan_blocked"],4)
            self.assertFalse(report["review_queue"]["native_runtime_verified"])

    def test_only_shared_provider_without_interp_can_satisfy_needed(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"app").write_bytes(dynamic_elf())
            # A name match from an executable must not hide the missing DSO.
            (root/"libdep.so").write_bytes(typed_elf(2))
            report=wb.workbench({"googlebook":root})["trees"]["googlebook"]
            app=next(r for r in report["entries"] if r["path"]=="app")
            self.assertEqual(app["loader_metadata"]["dependency_candidate_hints"][0]["candidate_count"],0)
            self.assertEqual(report["dependency_closure_plan"]["blocked"]["app"][0]["reason"],"missing_candidate")

    def test_module_name_not_shared_provider(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            (root/"app").write_bytes(dynamic_elf())
            data=dynamic_elf()
            struct.pack_into("<I",data,64+2*56,0)
            (root/"pretend.ko").write_bytes(data)
            report=wb.workbench({"linux":root})["trees"]["linux"]
            self.assertEqual(report["dependency_closure_plan"]["blocked"]["pretend.ko"][0]["reason"],
                             "kernel_module_native_rebuild_required")
            self.assertEqual(report["route_counts"]["kernel_module_native_rebuild_review"],1)


if __name__ == "__main__":
    unittest.main()
