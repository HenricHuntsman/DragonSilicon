import struct,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import oracle as o
class OracleTests(unittest.TestCase):
    def test_elf_fields(self):
        b=o.fixture();self.assertEqual(b[:7],b'\x7fELF\x02\x01\x01')
        self.assertEqual(struct.unpack_from("<H",b,18)[0],183)
        self.assertEqual(struct.unpack_from("<Q",b,24)[0],o.ENTRY)
        self.assertEqual(len(b),o.OFFSET+4*len(o.WORDS))
    def test_fixture_deterministic(self):self.assertEqual(o.sha(o.fixture()),o.sha(o.fixture()))
    def test_order_and_addresses(self):
        rows=[{"address":o.ENTRY+4*i,"size":4,"mnemonic":sorted(x)[0]} for i,x in enumerate(o.MNEMONICS)]
        self.assertTrue(o.check_mnemonics(rows));rows[1]["address"]+=4;self.assertFalse(o.check_mnemonics(rows))
    def test_unknown_mnemonic(self):
        rows=[{"address":o.ENTRY+4*i,"size":4,"mnemonic":"wrong"} for i in range(len(o.WORDS))]
        self.assertFalse(o.check_mnemonics(rows))
    def test_denied_does_not_load_or_run(self):
        with tempfile.TemporaryDirectory() as d,patch.object(o,"llvm_decode") as f,patch.object(o,"qemu_execute") as q:
            r=o.run(Path(d)/"out",False,Path("/not/trusted"));self.assertEqual(r["passed"],0);f.assert_not_called();q.assert_not_called()
    def test_missing_not_pass(self):
        with tempfile.TemporaryDirectory() as d,patch.object(o.shutil,"which",return_value=None),patch.object(o.importlib.util,"find_spec",return_value=None):
            r=o.run(Path(d)/"out",True);self.assertEqual(r["blocked"],4);self.assertEqual(r["passed"],0)
    def test_qemu_wrong_stdout(self):
        with tempfile.TemporaryDirectory() as d,patch.object(o.subprocess,"run") as f:
            f.return_value.returncode=0;f.return_value.stdout=b"wrong";f.return_value.stderr=b""
            self.assertEqual(o.qemu_execute(Path(d)/"fixture","/trusted/qemu")["status"],"FAIL")
    def test_qemu_expected_stdout_requires_zero(self):
        with tempfile.TemporaryDirectory() as d,patch.object(o.subprocess,"run") as f:
            f.return_value.returncode=1;f.return_value.stdout=o.EXPECTED;f.return_value.stderr=b""
            self.assertEqual(o.qemu_execute(Path(d)/"fixture","/trusted/qemu")["status"],"FAIL")
    def test_fresh_output(self):
        with tempfile.TemporaryDirectory() as d:
            with self.assertRaises(FileExistsError):o.run(Path(d),False)
if __name__=="__main__":unittest.main()
