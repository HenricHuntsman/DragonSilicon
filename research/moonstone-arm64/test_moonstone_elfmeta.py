import io
import struct
import tempfile
import unittest
from pathlib import Path

from moonstone_elfmeta import MetadataInspector
from moonstone_inventory import elf_arch
from moonstone_workbench import workbench


def dynamic_elf(wide=True, *, corrupt=False):
    endian="<"; eh=64 if wide else 52; ent=56 if wide else 32
    data=bytearray(1024)
    data[:7]=b"\x7fELF"+(b"\x02" if wide else b"\x01")+b"\x01\x01"
    phnum=5
    struct.pack_into(endian+("HHIQQQIHHHHHH" if wide else "HHIIIIIHHHHHH"),data,16,
        3,183 if wide else 40,1,0,eh,0,0,eh,ent,phnum,0,0,0)
    dynfmt=endian+("qQ" if wide else "iI")
    strings=b"\0libdep.so\0libself.so\0/vendor/lib\0"
    dynamic=[(1,99999 if corrupt else 1),(14,11),(29,22),(5,0x400000+896),(10,len(strings)),(0,0)]
    dynsize=struct.calcsize(dynfmt)*len(dynamic)
    def ph(i,t,off,sz):
        args=(t,4,off,0x400000+off,0,sz,sz,1) if wide else (t,off,0x400000+off,0,sz,sz,4,1)
        struct.pack_into(endian+("IIQQQQQQ" if wide else "IIIIIIII"),data,eh+i*ent,*args)
    interpreter=b"/system/bin/linker64\0" if wide else b"/system/bin/linker\0"
    ph(0,1,0,len(data)); ph(1,2,512,dynsize); ph(2,3,832,len(interpreter))
    ph(3,7,864,8); ph(4,0x6474e552,864,8)
    for i,row in enumerate(dynamic):
        struct.pack_into(dynfmt,data,512+i*struct.calcsize(dynfmt),*row)
    data[832:832+len(interpreter)]=interpreter
    data[896:896+len(strings)]=strings
    return data


class ElfMetadata(unittest.TestCase):
    def test_both_classes_and_android_interpreter(self):
        for wide in (True,False):
            data=dynamic_elf(wide)
            m=MetadataInspector()(io.BytesIO(data),len(data),elf_arch(data[:64]))
            self.assertEqual(m["status"],"inspected_program_headers")
            self.assertEqual(m["needed"],["libdep.so"])
            self.assertEqual(m["soname"],"libself.so")
            self.assertEqual(m["runpath"],"/vendor/lib")
            self.assertTrue(m["has_tls"])
            self.assertTrue(m["has_relro"])
            self.assertEqual(m["interpreter"],"/system/bin/linker64" if wide else "/system/bin/linker")

    def test_bad_metadata_keeps_header_architecture(self):
        data=dynamic_elf(corrupt=True)
        result=MetadataInspector()(io.BytesIO(data),len(data),elf_arch(data[:64]))
        self.assertEqual(result["status"],"unresolved")
        self.assertIn("offset out of bounds", result["reason"])

    def test_same_architecture_dependency_candidates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"program").write_bytes(dynamic_elf())
            lib32 = dynamic_elf(False)
            struct.pack_into("<I", lib32, 52+2*32, 0)  # no PT_INTERP for provider
            (root/"libdep.so").write_bytes(lib32)
            (root/"arm64").mkdir()
            lib64 = dynamic_elf()
            struct.pack_into("<I", lib64, 64+2*56, 0)
            (root/"arm64"/"libdep.so").write_bytes(lib64)
            result=workbench({"googlebook":root})
            row=next(r for r in result["trees"]["googlebook"]["entries"] if r["path"]=="program")
            hints=row["loader_metadata"]["dependency_candidate_hints"][0]
            self.assertEqual(hints["candidate_count"],1)
            self.assertEqual(hints["candidates"],["arm64/libdep.so"])
            self.assertFalse(result["dependency_graph_complete"])

    def test_header_bounds(self):
        data=dynamic_elf()
        struct.pack_into("<H",data,56,0xffff)
        result=MetadataInspector()(io.BytesIO(data),len(data),elf_arch(data[:64]))
        self.assertEqual(result["status"],"unresolved")


if __name__=="__main__":
    unittest.main()
