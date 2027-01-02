"""Regression coverage for isolated native syscall contracts and standard RELR."""
import io
import json
import struct
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import moonstone_lab as lab
import moonstone_loader as loader
import moonstone_native as native
import moonstone_process as process
from moonstone_elfmeta import MetadataInspector
from moonstone_inventory import elf_arch
from test_moonstone_alpha002 import pie, BIAS, DATA, BASE
from test_moonstone_alpha004 import report
from test_moonstone_elfmeta import dynamic_elf

TABLE=DATA+0x140
FIRST=DATA+0x160


def relr_fixture(entries, *, relas=(), extra_tags=(), flags=6, memsize=0x600,
                 entsize=8, table_size=None, implicit=None):
    tags=[(loader.DT_RELR,TABLE),(loader.DT_RELRSZ, len(entries)*8 if table_size is None else table_size),
          (loader.DT_RELRENT,entsize),*extra_tags]
    source=pie(list(relas),extra_tags=tags,flags=flags,memsize=memsize)
    for i,v in enumerate(entries):
        struct.pack_into("<Q",source,0x1140+i*8,v)
    for address,value in (implicit or {}).items():
        struct.pack_into("<Q",source,0x1000+address-DATA,value)
    return source


class Relr(unittest.TestCase):
    def test_direct_and_bitmap_implicit_addends(self):
        src=relr_fixture([FIRST,1|(1<<1)|(1<<3)],
                         implicit={FIRST:BASE+0x100,FIRST+8:BASE+0x120,FIRST+24:0})
        img=loader.load_image(src,BIAS)
        for addr,value in ((FIRST,BASE+0x100),(FIRST+8,BASE+0x120),(FIRST+24,0)):
            self.assertEqual(struct.unpack("<Q",img.read(addr+BIAS,8))[0],BIAS+value)
        self.assertEqual(img.relocated,3)
        self.assertEqual(img.report(src)["relr_relocations"],3)
        self.assertEqual(img.report(src)["rela_relocations"],0)
        self.assertEqual(img.read(FIRST+16+BIAS,8),bytes(8))

    def test_mixed_relocations_and_bss(self):
        src=relr_fixture([DATA+0x200,3],relas=[(FIRST,loader.R_AARCH64_RELATIVE,BASE)])
        img=loader.load_image(src,BIAS)
        self.assertEqual(img.relocated,3)
        self.assertEqual(img.rela_relocated,1)
        self.assertEqual(img.relr_relocated,2)
        self.assertEqual(img.read(DATA+0x200+BIAS,16),struct.pack("<QQ",BIAS,BIAS))

    def test_consecutive_bitmaps(self):
        src=relr_fixture([DATA+0x200,3,3],memsize=0x600)
        img=loader.load_image(src,BIAS)
        for addr in (DATA+0x200, DATA+0x208, DATA+0x400):
            self.assertEqual(img.read(addr+BIAS,8),struct.pack("<Q",BIAS))

    def test_rejected_patterns(self):
        cases=[
            (relr_fixture([3]),"without direct"),
            (relr_fixture([FIRST+2]),"unaligned"),
            (relr_fixture([FIRST,FIRST]),"backward"),
            (relr_fixture([FIRST,3],entsize=4),"invalid RELR"),
            (relr_fixture([FIRST],table_size=7),"invalid RELR"),
            (relr_fixture([BASE+0x100]),"permission"),
            (relr_fixture([DATA+0x700]),"outside mapped"),
            (relr_fixture([FIRST],implicit={FIRST:lab.MAX_VA-1}),"overflow"),
            (relr_fixture([FIRST],relas=[(FIRST,loader.R_AARCH64_RELATIVE,BASE)]),"duplicate relocation"),
            (relr_fixture([FIRST],flags=4),"permission"),
        ]
        for source,error in cases:
            with self.subTest(error=error), self.assertRaisesRegex(lab.ElfError,error):
                loader.load_image(source,BIAS)

    def test_combined_limit(self):
        src=relr_fixture([DATA+0x200,3],relas=[(FIRST,loader.R_AARCH64_RELATIVE,BASE)])
        with patch.object(loader,"MAX_RELOCS",2),self.assertRaisesRegex(lab.ElfError,"combined relocation limit"):
            loader.load_image(src,BIAS)

    def test_no_partial_write_when_late_relr_fails(self):
        src=relr_fixture([DATA+0x200,DATA+0x700],relas=[(FIRST,loader.R_AARCH64_RELATIVE,BASE)])
        with patch.object(loader.GuestImage,"write_u64") as write:
            with self.assertRaises(lab.ElfError):
                loader.load_image(src,BIAS)
            write.assert_not_called()


class Metadata(unittest.TestCase):
    def test_tls_template_bounds_and_hash(self):
        src=dynamic_elf()
        # The synthetic initialized TLS range is eight bytes, followed by TBSS.
        struct.pack_into("<Q",src,64+3*56+40,16)
        m=MetadataInspector()(io.BytesIO(src),len(src),elf_arch(src[:64]))
        t=m["tls_template"]
        self.assertEqual(t["initialized_bytes"],8)
        self.assertEqual(t["memory_bytes"],16)
        self.assertEqual(t["zero_fill_bytes"],8)
        self.assertEqual(t["initialized_sha256"],lab.sha(bytes(8)))
        self.assertFalse(t["thread_runtime_implemented"])

    def test_invalid_tls_metadata_refused(self):
        src=dynamic_elf()
        struct.pack_into("<Q",src,64+3*56+40,7)
        m=MetadataInspector()(io.BytesIO(src),len(src),elf_arch(src[:64]))
        self.assertEqual(m["status"],"unresolved")

    def test_relr_hint_is_not_validated_relocation(self):
        src=relr_fixture([FIRST])
        m=MetadataInspector()(io.BytesIO(src),len(src),elf_arch(src[:64]))
        self.assertEqual(m["relocation_table_hints"]["relr"]["address"],TABLE)
        self.assertFalse(m["relocation_table_hints"]["relr"]["entries_validated"])


class SyscallFixtures(unittest.TestCase):
    def get(self,name):
        return next(r for r in native.fixture_cases() if r[0]==name)

    def test_ebadf_independent_of_pointer_and_descriptor(self):
        name,body,expected,traps=self.get("resume_ebadf")
        p=process.Process.bootstrap(lab.make_elf(body))
        self.assertEqual(p.memory.read(lab.ENTRY,1),body[:1])
        self.assertEqual(traps[0][2],process.MASK64)
        self.assertEqual(native.WRITE_ARGS[name],(lab.ENTRY,1))
        p.pc=lab.ENTRY+traps[0][0]; p.registers[8]=64
        p.registers[:3]=[process.MASK64,lab.ENTRY,1]
        self.assertEqual(p.dispatch_svc(),-process.EBADF)

    def test_efault_and_positive_write_isolated(self):
        for name,value,expected in (("resume_efault",0,-process.EFAULT),("resume_write",lab.ENTRY,1)):
            _,body,_,traps=self.get(name)
            p=process.Process.bootstrap(lab.make_elf(body));p.pc=lab.ENTRY+traps[0][0]
            p.registers[:3]=[1,value,1];p.registers[8]=64
            self.assertEqual(p.dispatch_svc(),expected)
            self.assertEqual(bytes(p.stdout),b" " if expected==1 else b"")

    def test_fixture_pointer_encoding_decodes_to_mapped_entry(self):
        # Decode only the fixed MOVZ/ADD sequence, independently of the
        # fixture's WRITE_ARGS declaration.
        for name in ("resume_ebadf","resume_write"):
            _,body,_,_=self.get(name)
            _,mov,add_word=struct.unpack_from("<III",body)
            self.assertEqual(mov & 0xff80001f,0xd2800001)
            value=((mov>>5)&0xffff) << (16*((mov>>21)&3))
            self.assertEqual(add_word & 0xffc003ff,0x91000021)
            value+=(add_word>>10)&0xfff
            self.assertEqual(value,lab.ENTRY)

    def test_mocked_positive_write_validates_stdout(self):
        name,body,expected,traps=self.get("resume_write")
        payload=body+lab.EXIT_WRAPPER
        issued=[]
        def fake(command,cwd,timeout=60):
            if command[0]=="qemu-test":
                return {"exit_code":expected,"stdout":" ","stderr":""}
            i=len(issued)
            state=json.loads(Path(command[command.index("--state")+1]).read_text())
            if i:
                self.assertEqual(state["x"][0],1)
            issued.append(state)
            off,n,x0,_=traps[i]
            result=report(payload,off,n,x0,state["sp"])
            if n==64:
                result["state"]["x"][1:3]=list(native.WRITE_ARGS[name])
            return {"exit_code":0,"stdout":json.dumps(result),"stderr":""}
        with tempfile.TemporaryDirectory() as tmp,patch.object(native,"run_command",fake):
            row=native.run_case(name,body,expected,traps,Path("engine-test"),"qemu-test",Path(tmp)/"case")
        self.assertEqual(row["status"],"passed")
        self.assertEqual(row["handoff"]["stdout_hex"],"20")
        self.assertEqual(row["native_resume_count"],1)

    def test_bad_native_pointer_rejected(self):
        name,body,_,traps=self.get("resume_ebadf"); off,n,x0,_=traps[0]
        payload=body+lab.EXIT_WRAPPER
        r=report(payload,off,n,x0)
        r["state"]["x"][1:3]=[0,1]
        with self.assertRaisesRegex(lab.ElfError,"pointer/count"):
            native.check_trap(r,payload,lab.ENTRY+off,n,x0,r["state"]["sp"],native.WRITE_ARGS[name])

    def test_qemu_mismatch_logs_observed_value(self):
        name,body,expected,traps=self.get("resume_ebadf")
        with tempfile.TemporaryDirectory() as tmp,patch.object(native,"run_command",
                return_value={"exit_code":37,"stdout":"","stderr":""}):
            row=native.run_case(name,body,expected,traps,Path("mock"),"qemu",Path(tmp)/"case")
        self.assertEqual(row["status"],"failed")
        self.assertIn("got 37",row["error"])
        self.assertEqual(row["native_traps"],[])

if __name__=="__main__":
    unittest.main()
