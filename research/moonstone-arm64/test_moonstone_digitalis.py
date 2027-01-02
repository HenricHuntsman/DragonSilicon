import hashlib
import json
from pathlib import Path
import struct
import tempfile
import unittest
from unittest.mock import patch
import xml.etree.ElementTree as ET

import moonstone_digitalis as m

class DigitalisTests(unittest.TestCase):
    def test_lock_counts(self):
        d=m.lock();self.assertEqual(len(d["projects"]),4);self.assertEqual(len(d["artifacts"]),74)
        self.assertEqual(d["aosp_berberis_reference"]["guest"],"riscv64")
    def test_manifest_pins(self):
        root=ET.fromstring(m.make_manifest(m.lock()))
        self.assertEqual(len(root.findall("project")),4)
        self.assertEqual(len(root.findall("remove-project")),2)
        self.assertTrue(all(len(x.attrib["revision"])==40 for x in root.findall("project")))
        self.assertEqual(root.find("remote").attrib["fetch"],"https://github.com/DigitalisX64/")
    def test_relative(self):
        for value in ("../x","/x","a/../b","a//b","a\\b","a/./b",""):
            with self.subTest(value=value),self.assertRaises(ValueError):m.safe_relative(value)
    def test_blob(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t).resolve()/"file";p.write_bytes(b"abc")
            self.assertEqual(m.sha(p,"sha1"),hashlib.sha1(b"blob 3\0abc").hexdigest())
    def test_symlink(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t).resolve();(p/"target").write_text("hello");(p/"link").symlink_to(p/"target")
            with self.assertRaises(ValueError):m.local_file(p,"link")
    def test_symlink_parent(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t).resolve();(p/"target").mkdir();(p/"target"/"file").write_text("hello");(p/"link").symlink_to(p/"target",target_is_directory=True)
            with self.assertRaises(ValueError):m.local_file(p,"link/file")
    def test_aarch64_fixture_contract(self):
        rows=list(m.fixture_rows("digitalis"));self.assertEqual(len(rows),33)
        for _,b,v in rows:
            self.assertEqual(struct.unpack_from("<H",b,18)[0],183)
            self.assertEqual(b[:4],b"\x7fELF")
            self.assertTrue(0<=v<2**64)
    def test_berberis_fixture_contract(self):
        name,b,expected=next(m.fixture_rows("berberis"))
        self.assertEqual(expected,13);self.assertEqual(struct.unpack_from("<H",b,18)[0],243)
        self.assertEqual(len(b)-m.OFFSET,13*4)
        self.assertEqual(struct.unpack_from("<I",b,len(b)-4)[0],0x73)
    def test_blocked_missing(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t).resolve()/"out"
            r=m.external_lane("digitalis",None,None,False,d)
            self.assertEqual(r["status"],"BLOCKED_RUNNER_MISSING")
            self.assertFalse(r["external_executed"]);self.assertEqual(len(list(d.glob("*.elf"))),33)
    def test_not_approved(self):
        with tempfile.TemporaryDirectory() as t,patch.object(m,"capture") as run:
            r=m.external_lane("berberis",Path("/not-trusted"),"0"*64,False,Path(t).resolve()/"out")
            self.assertEqual(r["status"],"BLOCKED_NOT_APPROVED");run.assert_not_called()
    def test_wrong_runner_name(self):
        with tempfile.TemporaryDirectory() as t,patch.object(m,"capture") as run:
            r=m.external_lane("digitalis",Path("/bin/true"),"0"*64,True,Path(t).resolve()/"out")
            self.assertEqual(r["status"],"BLOCKED_RUNNER_IDENTITY");run.assert_not_called()
    def test_wrong_hash(self):
        with tempfile.TemporaryDirectory() as t:
            d=Path(t).resolve();p=d/m.RUNNERS["digitalis"];p.write_bytes(b"fake")
            with patch.object(m.platform,"system",return_value="Linux"),patch.object(m.platform,"machine",return_value="x86_64"),patch.object(m,"capture") as run:
                r=m.external_lane("digitalis",p,"0"*64,True,d/"out")
                self.assertEqual(r["status"],"BLOCKED_RUNNER_IDENTITY");run.assert_not_called()
    def test_empty_preflight(self):
        with tempfile.TemporaryDirectory() as t:
            r=m.source_preflight(Path(t).resolve(),m.lock());self.assertEqual(r["status"],"BLOCKED_SOURCE_PREFLIGHT");self.assertFalse(r["build_executed"])
    def test_empty_bundle(self):
        with tempfile.TemporaryDirectory() as t:
            r=m.artifact_audit(Path(t).resolve(),m.lock());self.assertEqual(r["status"],"BLOCKED_ARTIFACT_AUDIT");self.assertEqual(len(r["rows"]),74)
    def test_wrong_arch(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();name="system/bin/berberis_program_runner_arm64";p=root/name;p.parent.mkdir(parents=True);p.write_bytes(m.riscv_fixture())
            result=m.artifact_audit(root,{"artifacts":[name]})
            self.assertEqual(result["rows"][0]["status"],"ARCH_MISMATCH")
    def test_guest_library_executable_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();name="system/lib64/arm64/libc.so";p=root/name;p.parent.mkdir(parents=True);p.write_bytes(next(m.fixture_rows("digitalis"))[1])
            result=m.artifact_audit(root,{"artifacts":[name]});self.assertEqual(result["rows"][0]["status"],"WRONG_ELF_TYPE")
    def test_out_existing(self):
        with tempfile.TemporaryDirectory() as t,self.assertRaises(FileExistsError):m.new_output(Path(t).resolve())
    def test_mock_exact_external_execution_requires_stdout(self):
        # This is contract coverage, not actual Digitalis or Berberis execution.
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve();runner=root/m.RUNNERS["berberis"];runner.write_bytes(m.riscv_fixture());runner.chmod(0o700)
            with patch.object(m.platform,"system",return_value="Linux"),patch.object(m.platform,"machine",return_value="x86_64"),patch.object(m,"elf_header",return_value=(62,2)),patch.object(m,"capture",return_value=(0,struct.pack("<Q",13),b"")) as run:
                r=m.external_lane("berberis",runner,m.sha(runner),True,root/"out")
                self.assertEqual(r["status"],"SCOPED_EXTERNAL_PASS");self.assertEqual(run.call_count,1)
            with patch.object(m.platform,"system",return_value="Linux"),patch.object(m.platform,"machine",return_value="x86_64"),patch.object(m,"elf_header",return_value=(62,2)),patch.object(m,"capture",return_value=(0,b"13",b"")):
                r=m.external_lane("berberis",runner,m.sha(runner),True,root/"out2")
                self.assertEqual(r["status"],"SCOPED_EXTERNAL_FAIL")

if __name__=="__main__":unittest.main()
