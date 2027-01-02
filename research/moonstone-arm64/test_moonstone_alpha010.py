"""Tests of the exact reconciliation register; not Rust execution claims."""
import csv
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import moonstone_legacy_audit as audit

A, B, C = "a" * 40, "b" * 40, "c" * 40


class LegacyRegister(unittest.TestCase):
    def row(self):
        return {"path":"crates/example/src/lib.rs","alpha009_blob":A,"recovery_blob":B,
                "alpha010_blob":C,"disposition":"modernized_candidate","lane":"test",
                "reason":"exact source review"}

    def read(self, rows, count):
        with tempfile.TemporaryDirectory() as root:
            path=Path(root)/"register.csv"
            with path.open("w", newline="") as stream:
                writer=csv.DictWriter(stream,fieldnames=list(self.row()))
                writer.writeheader()
                writer.writerows(rows)
            return audit.read_register(path,expected_count=count)

    def test_real_register_all_45(self):
        rows=audit.read_register(audit.REGISTER)
        self.assertEqual(len(rows),45)
        self.assertEqual(sum(r["disposition"]=="modernized_candidate" for r in rows),10)

    def test_duplicate_rejected(self):
        with self.assertRaisesRegex(ValueError,"duplicate"):
            self.read([self.row(),self.row()],2)

    def test_missing_or_wrong_count_rejected(self):
        with self.assertRaisesRegex(ValueError,"count"):
            self.read([self.row()],2)

    def test_retained_path_cannot_claim_changed_identity(self):
        with self.assertRaisesRegex(ValueError,"conflicts"):
            self.read([self.row() | {"disposition":"retained_current"}],1)

    def test_path_escape_rejected(self):
        with self.assertRaisesRegex(ValueError,"path"):
            self.read([self.row() | {"path":"crates/../escape.rs"}],1)

    def test_identity_mismatch_fails_without_execution_claim(self):
        receipt=audit.audit(".",[self.row()],reader=lambda *_:B)
        self.assertEqual(receipt["identity_checks_passed"],0)
        self.assertFalse(receipt["native_execution_verified"])
        self.assertFalse(receipt["os_boot_verified"])

    def test_identity_match_is_still_not_execution(self):
        receipt=audit.audit(".",[self.row()],reader=lambda *_:C)
        self.assertEqual(receipt["identity_checks_passed"],1)
        self.assertEqual(receipt["failures"],[])
        self.assertFalse(receipt["native_execution_verified"])


if __name__=="__main__":
    unittest.main()
