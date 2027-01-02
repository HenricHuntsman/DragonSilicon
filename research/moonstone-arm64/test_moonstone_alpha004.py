"""Reference virtual-memory and native trap receipt/continuation contract tests."""
import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import moonstone_lab as lab
import moonstone_native as native
import moonstone_process as process
import moonstone_vmem as vm


def new_process():
    body = lab.words(lab.FIXTURES["add"][0])
    source = lab.make_elf(body)
    p = process.Process.bootstrap(source, stdin=b"abcdef")
    p.pc = lab.ENTRY + len(body) + 4
    return p


def svc(proc, n, *args):
    body = lab.words(lab.FIXTURES["add"][0])
    proc.pc = lab.ENTRY + len(body) + 4
    proc.registers = [0]*31
    proc.registers[8] = n
    for i, value in enumerate(args):
        proc.registers[i] = value
    return proc.dispatch_svc()


def mapping(proc, length, prot=3):
    return svc(proc,222,0,length,prot,vm.MAP_PRIVATE_ANONYMOUS,vm.MASK64,0)


class VirtualMemory(unittest.TestCase):
    def setUp(self):
        self.proc = new_process()
        self.memory = self.proc.memory

    def test_brk_grow_shrink_and_zero_reallocation(self):
        base = svc(self.proc,214,0)
        self.assertEqual(base,vm.HEAP_BASE)
        self.assertEqual(svc(self.proc,214,base+2*vm.PAGE),base+2*vm.PAGE)
        self.assertEqual(self.memory.read(base,8),bytes(8))
        process.put(self.memory,base+vm.PAGE,b"dirty")
        self.assertEqual(svc(self.proc,214,base+1),base+1)
        with self.assertRaises(lab.ElfError):
            self.memory.read(base+vm.PAGE,1)
        self.assertEqual(svc(self.proc,214,base+2*vm.PAGE),base+2*vm.PAGE)
        self.assertEqual(self.memory.read(base+vm.PAGE,5),bytes(5))
        self.assertEqual(svc(self.proc,214,vm.HEAP_END+1),base+2*vm.PAGE)

    def test_mmap_rounding_and_cross_page_access(self):
        addr = mapping(self.proc,vm.PAGE+1)
        self.assertEqual(addr,vm.MAP_BASE)
        self.assertEqual(self.memory.report()["mmap_pages"],2)
        process.put(self.memory,addr+vm.PAGE-2,b"abcd")
        self.assertEqual(self.memory.read(addr+vm.PAGE-2,4),b"abcd")
        self.assertEqual(svc(self.proc,64,1,addr+vm.PAGE-2,4),4)
        self.assertEqual(self.proc.stdout,b"abcd")

    def test_read_service_writes_cross_page_and_checks_destination(self):
        addr = mapping(self.proc,vm.PAGE*2)
        self.assertEqual(svc(self.proc,63,0,addr+vm.PAGE-2,6),6)
        self.assertEqual(self.memory.read(addr+vm.PAGE-2,6),b"abcdef")

    def test_mprotect_atomic_write_failure(self):
        addr = mapping(self.proc,vm.PAGE*2)
        self.assertEqual(svc(self.proc,226,addr+vm.PAGE,vm.PAGE,vm.PROT_READ),0)
        process.put(self.memory,addr+vm.PAGE-2,b"12")
        with self.assertRaises(lab.ElfError):
            process.put(self.memory,addr+vm.PAGE-2,b"abcd")
        self.assertEqual(self.memory.read(addr+vm.PAGE-2,4),b"12\0\0")
        self.assertEqual(svc(self.proc,63,0,addr+vm.PAGE-2,6),-process.EFAULT)
        self.assertEqual(self.proc.stdin_offset,0)

    def test_prot_none_and_restore(self):
        addr = mapping(self.proc,vm.PAGE)
        process.put(self.memory,addr,b"abc")
        self.assertEqual(svc(self.proc,226,addr,vm.PAGE,vm.PROT_NONE),0)
        with self.assertRaises(lab.ElfError):
            self.memory.read(addr,1)
        self.assertEqual(svc(self.proc,226,addr,vm.PAGE,vm.PROT_READ),0)
        self.assertEqual(self.memory.read(addr,3),b"abc")

    def test_munmap_partial_and_reuse_without_old_data(self):
        addr = mapping(self.proc,vm.PAGE*3)
        process.put(self.memory,addr+vm.PAGE,b"private")
        self.assertEqual(svc(self.proc,215,addr+vm.PAGE,vm.PAGE),0)
        with self.assertRaises(lab.ElfError):
            self.memory.read(addr+vm.PAGE,1)
        reuse = mapping(self.proc,vm.PAGE)
        self.assertEqual(reuse,addr+vm.PAGE)
        self.assertEqual(self.memory.read(reuse,7),bytes(7))

    def test_no_executable_anonymous_memory_or_fixed_maps(self):
        self.assertEqual(mapping(self.proc,vm.PAGE,vm.PROT_READ|vm.PROT_EXEC),-vm.EPERM)
        addr = mapping(self.proc,vm.PAGE)
        self.assertEqual(svc(self.proc,226,addr,vm.PAGE,vm.PROT_EXEC),-vm.EPERM)
        self.assertEqual(svc(self.proc,222,lab.ENTRY,vm.PAGE,3,0x32,vm.MASK64,0),-vm.EINVAL)
        self.assertEqual(svc(self.proc,222,0,vm.PAGE,3,2,vm.MASK64,0),-vm.EINVAL)
        with self.assertRaises(lab.ElfError):
            self.memory.read(addr,4,lab.PF_X,True)

    def test_invalid_mutation_is_atomic_and_protects_static(self):
        addr = mapping(self.proc,vm.PAGE)
        self.assertEqual(svc(self.proc,226,addr,vm.PAGE*2,0),-vm.EINVAL)
        self.assertEqual(svc(self.proc,215,addr,vm.PAGE*2),-vm.EINVAL)
        self.assertEqual(self.memory.read(addr,1),b"\0")
        self.assertEqual(svc(self.proc,215,lab.BASE,vm.PAGE),-vm.EINVAL)
        self.assertEqual(svc(self.proc,226,process.TLS_BASE,vm.PAGE,0),-vm.EINVAL)

    def test_unsupported_arguments_and_address_limits(self):
        self.assertEqual(mapping(self.proc,0),-vm.EINVAL)
        self.assertEqual(mapping(self.proc,vm.MAP_END-vm.MAP_BASE+1),-vm.EINVAL)
        self.assertEqual(mapping(self.proc,vm.PAGE,8),-vm.EINVAL)
        self.assertEqual(svc(self.proc,222,0,vm.PAGE,3,vm.MAP_PRIVATE_ANONYMOUS,0,0),-vm.EINVAL)
        self.assertEqual(svc(self.proc,222,0,vm.PAGE,3,vm.MAP_PRIVATE_ANONYMOUS,vm.MASK64,1),-vm.EINVAL)
        with self.assertRaises(lab.ElfError):
            self.memory.read(vm.MAP_BASE,vm.MAX_ACCESS+1)

    def test_budget_failure_has_no_partial_pages(self):
        with patch.object(vm,"MAX_PAGES",2):
            addr = mapping(self.proc,vm.PAGE)
            self.assertEqual(mapping(self.proc,2*vm.PAGE),-vm.ENOMEM)
            self.assertEqual(self.memory.report()["anonymous_pages"],1)
            self.assertEqual(svc(self.proc,214,vm.HEAP_BASE+2*vm.PAGE),vm.HEAP_BASE)
            self.assertEqual(svc(self.proc,215,addr,vm.PAGE),0)
            self.assertEqual(svc(self.proc,214,vm.HEAP_BASE+2*vm.PAGE),vm.HEAP_BASE+2*vm.PAGE)

    def test_arena_collision_is_rejected(self):
        src = lab.make_elf(lab.words(lab.FIXTURES["add"][0]))
        from moonstone_loader import load_image, Region
        img = load_image(src)
        img.regions.append(Region(vm.MAP_BASE,4,0,bytearray(vm.PAGE)))
        with self.assertRaisesRegex(lab.ElfError,"conflicts"):
            vm.ReferenceMemory(img)


def report(payload, offset, syscall, incoming, sp=process.STACK_TOP-256):
    pc=lab.ENTRY+offset
    x=[0]*31; x[8]=syscall; x[0]=incoming
    return {"kind":"native_block_run","guest_base":lab.ENTRY,"source_sha256":lab.sha(payload),
            "pc":pc,"complete_binary_verified":False,
            "outcome":{"blocks_executed":1,"reason":{"kind":"synchronous_trap","trap":{
                "kind":"supervisor_call","immediate":0,"instruction_pc":pc,"exception_return_pc":pc+4}}},
            "state":{"x":x,"sp":sp,"nzcv":0,"v":[[0,0] for _ in range(32)],"fpcr":0,"fpsr":0}}


class NativeTrapContract(unittest.TestCase):
    def test_all_eight_fixtures_bind_real_svc_offsets(self):
        rows=list(native.fixture_cases())
        self.assertEqual(len(rows),8)
        self.assertEqual(sum(len(r[3])-1 for r in rows),4)
        for name,body,expected,traps in rows:
            payload=body+lab.EXIT_WRAPPER
            for off,n,x0,_ in traps:
                self.assertEqual(payload[off:off+4],process.SVC0)
                r=report(payload,off,n,x0)
                self.assertEqual(native.check_trap(r,payload,lab.ENTRY+off,n,x0,r["state"]["sp"])["x"][8],n)

    def test_forged_receipts_rejected(self):
        _,body,expected,traps=next(native.fixture_cases())
        off,n,x0,_=traps[0]
        payload=body+lab.EXIT_WRAPPER
        clean=report(payload,off,n,x0)
        changes=[
            lambda r:r.update(source_sha256="bad"),
            lambda r:r.update(pc=lab.ENTRY),
            lambda r:r["outcome"]["reason"]["trap"].update(immediate=1),
            lambda r:r["outcome"]["reason"]["trap"].update(exception_return_pc=lab.ENTRY),
            lambda r:r["outcome"]["reason"]["trap"].update(kind="software_breakpoint"),
            lambda r:r["state"]["x"].__setitem__(8,64),
            lambda r:r["state"]["x"].__setitem__(0,99),
            lambda r:r["state"].update(v=[]),
            lambda r:r["state"].update(sp=0),
            lambda r:r.update(complete_binary_verified=True),
        ]
        for change in changes:
            r=copy.deepcopy(clean); change(r)
            with self.assertRaises(lab.ElfError):
                native.check_trap(r,payload,lab.ENTRY+off,n,x0,clean["state"]["sp"])

    def test_mocked_driver_preserves_state_and_resumes_at_return_pc(self):
        name,body,expected,traps=next(r for r in native.fixture_cases() if r[0]=="resume_ebadf")
        payload=body+lab.EXIT_WRAPPER
        native_calls=[]
        def fake(command,cwd,timeout=60):
            if command[0]=="qemu-test":
                return {"exit_code":expected,"stdout":"","stderr":""}
            i=len(native_calls)
            statefile=Path(command[command.index("--state")+1])
            state=json.loads(statefile.read_text())
            if i:
                self.assertEqual(state["x"][0],(-9)&process.MASK64)
                self.assertEqual(state["x"][10],0x1234)
                self.assertEqual(int(command[command.index("--entry")+1],16),lab.ENTRY+traps[0][0]+4)
            native_calls.append(state)
            off,n,x0,_=traps[i]
            r=report(payload,off,n,x0,state["sp"])
            r["state"]["x"][10]=0x1234
            if n==64:
                r["state"]["x"][1:3]=list(native.WRITE_ARGS[name])
            return {"exit_code":0,"stdout":json.dumps(r),"stderr":""}
        with tempfile.TemporaryDirectory() as temp, patch.object(native,"run_command",fake):
            r=native.run_case(name,body,expected,traps,Path("engine-test"),"qemu-test",Path(temp)/name)
        self.assertEqual(r["status"],"passed")
        self.assertEqual(r["native_resume_count"],1)
        self.assertEqual(len(native_calls),2)
        self.assertEqual(r["handoff"]["exit_status"],expected)


if __name__ == "__main__":
    unittest.main()
