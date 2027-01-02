import tempfile
import unittest
from pathlib import Path

from moonstone_reviewed_ignored import exact_pass, verify_output


class ReviewedTest(unittest.TestCase):
    def test_zero_tests_not_passed(self):
        name="a::b"
        self.assertFalse(exact_pass(name,{"exit_code":0,"stdout":"test result: ok. 0 passed; 0 failed; 0 ignored;"}))
        self.assertTrue(exact_pass(name,{"exit_code":0,"stdout":f"test {name} ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored;"}))
        self.assertFalse(exact_pass(name,{"exit_code":1,"stdout":f"test {name} ... ok\ntest result: ok. 1 passed; 0 failed; 0 ignored;"}))
    def test_validate_outputs(self):
        self.assertTrue(verify_output("census","runs 1 allocated 2 clean 0 rejected 0 plain 1",None))
        self.assertFalse(verify_output("census","runs 0 allocated 0 clean 0 rejected 0 plain 0",None))
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/"density"
            p.write_text("1000 1 16 89c0 1000:0\n")
            self.assertTrue(verify_output("density","",p))
            p.write_text("1000 1 refused None\n")
            self.assertFalse(verify_output("density","",p))
            p.write_text("\n".join(f"{n} 9090" for n in ("link","cell","probe","stamped","lookup")))
            self.assertTrue(verify_output("chain","",p))
