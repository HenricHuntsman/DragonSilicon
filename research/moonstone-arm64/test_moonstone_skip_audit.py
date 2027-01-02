import tempfile
import unittest
from pathlib import Path

from moonstone_skip_audit import scan, compiled_listing, category


class SkipAuditTest(unittest.TestCase):
    def test_source_annotation_and_category(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"a.rs").write_text('''// #[ignore]
#[test]
#[ignore = "external oracle"]
fn apple_oracle() {}
#[ignore = "slow benchmark"]
fn perf() {}
#[cfg_attr(target_os = "macos", ignore)]
fn conditional() {}
#[ignore]
fn unspecified() {}
''')
            report=scan(root,["a.rs"])
            self.assertEqual(len(report["source_candidates"]),4)
            self.assertEqual(report["source_counts"],{"external_or_platform_prerequisite":1,
                             "opt_in_or_resource_intensive":1,"unclassified_review_required":2})
            self.assertEqual([r["candidate_name"] for r in report["source_candidates"]],
                             ["apple_oracle","perf","conditional","unspecified"])
            self.assertTrue(report["source_candidates"][2]["conditional"])
    def test_compiled_listing(self):
        report=compiled_listing("Running unittests (target/foo)\nfoo::bar: test\nfoo::perf: benchmark\n1 test, 1 benchmark\n")
        self.assertEqual(report["compiled_rows"],2)
        self.assertEqual(report["compiled_ignored"][0]["status"],"listed_ignored_not_executed")
        self.assertEqual(report["compiled_ignored"][0]["test_binary"],"Running unittests (target/foo)")
    def test_missing_file_and_invalid_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(len(scan(root,["missing.rs"])["source_files_skipped"]),1)
            with self.assertRaises(ValueError):scan(root,["../outside.rs"])

    def test_isolation_child_is_separate(self):
        self.assertEqual(category("isolation: child"),"isolated_child_fixture")
