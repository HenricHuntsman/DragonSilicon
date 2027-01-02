"""Tests for reference process bootstrap and synthetic syscall boundaries."""
import struct
import unittest

import moonstone_lab as lab
import moonstone_process as p
import moonstone_loader as loader


def fixture():
    body = lab.words(lab.FIXTURES["add"][0])
    return lab.make_elf(body), len(body)


def process(stdin=b"", argv=("fixture",), env=()):
    source, size = fixture()
    proc = p.Process.bootstrap(source, argv=argv, env=env, stdin=stdin)
    proc.pc = proc.memory.entry + size + 4
    return proc


def syscall(proc, n, *args):
    source, size = fixture()
    proc.pc = proc.memory.entry + size + 4
    proc.registers = [0]*31
    proc.registers[8] = n
    for i, value in enumerate(args):
        proc.registers[i] = value
    return proc.dispatch_svc()


class Bootstrap(unittest.TestCase):
    def test_initial_stack_and_auxv(self):
        proc = process(argv=("fixture", "hello"), env=("LANG=C",))
        self.assertEqual(proc.sp % 16, 0)
        words = struct.unpack("<6Q", proc.memory.read(proc.sp, 48))
        argc, arg0, arg1, end, env0, env_end = words
        self.assertEqual((argc,end,env_end), (2,0,0))
        self.assertEqual(proc.memory.read(arg0, 8), b"fixture\0")
        self.assertEqual(proc.memory.read(arg1, 6), b"hello\0")
        self.assertEqual(proc.memory.read(env0, 7), b"LANG=C\0")
        self.assertEqual(proc.auxv[p.AT_PHDR], lab.BASE+lab.ELF64.size)
        self.assertEqual(proc.auxv[p.AT_ENTRY], lab.ENTRY)
        off = proc.sp + 48
        for key, value in proc.auxv.items():
            self.assertEqual(struct.unpack("<QQ", proc.memory.read(off,16)),(key,value))
            off += 16
        self.assertEqual(proc.memory.read(off,16),bytes(16))
        self.assertEqual(proc.memory.read(proc.auxv[p.AT_RANDOM],16),bytes(range(16)))

    def test_reference_thread_pointer(self):
        proc = process()
        self.assertEqual(proc.thread_pointer, p.TLS_BASE)
        self.assertEqual(proc.memory.read(p.TLS_BASE,8), struct.pack("<Q",p.TLS_BASE))
        self.assertFalse(proc.report(fixture()[0])["real_android_tls"])

    def test_guard_pages_and_wx(self):
        proc = process()
        for address in (p.STACK_TOP, p.STACK_TOP-p.STACK_SIZE-1, p.TLS_BASE-1):
            with self.subTest(address=address), self.assertRaises(lab.ElfError):
                proc.memory.read(address,1)
        with self.assertRaises(lab.ElfError):
            p.put(proc.memory,lab.ENTRY,b"\x00")

    def test_argv_limits_and_stack_collision(self):
        for argv, env in [((),()), (("x\0y",),()),(("x",),("BAD",)),
                          (("x" * p.MAX_STRING,),()), (("x"*(p.MAX_STRING-1),)*128,())]:
            with self.subTest(argc=len(argv)), self.assertRaises(lab.ElfError):
                process(argv=argv,env=env)
        proc = process()
        with self.assertRaisesRegex(lab.ElfError, "overlaps"):
            p.add_region(proc.memory,p.TLS_BASE+p.PAGE,p.PAGE)

    def test_missing_mapped_program_headers_rejected(self):
        source = bytearray(fixture()[0])
        # Restrict first LOAD to the code, with matching virtual/file offsets.
        struct.pack_into("<Q", source, 64+8, lab.OFFSET)
        struct.pack_into("<Q", source, 64+16, lab.ENTRY)
        struct.pack_into("<Q", source, 64+32, len(source)-lab.OFFSET)
        struct.pack_into("<Q", source, 64+40, len(source)-lab.OFFSET)
        with self.assertRaisesRegex(lab.ElfError, "unique mapped program headers"):
            p.Process.bootstrap(source)


class Syscalls(unittest.TestCase):
    def setUp(self):
        self.proc = process(stdin=b"abc")
        self.ptr = p.STACK_TOP - p.STACK_SIZE + 128

    def test_write_and_read_in_memory(self):
        self.assertEqual(syscall(self.proc,63,0,self.ptr,3),3)
        self.assertEqual(self.proc.memory.read(self.ptr,3),b"abc")
        self.assertEqual(syscall(self.proc,64,1,self.ptr,3),3)
        self.assertEqual(self.proc.stdout,b"abc")
        self.assertEqual(syscall(self.proc,64,2,self.ptr,3),3)
        self.assertEqual(self.proc.stderr,b"abc")
        self.assertEqual(syscall(self.proc,63,0,self.ptr,3),0)

    def test_bad_fd_and_unknown_syscall(self):
        self.assertEqual(syscall(self.proc,64,7,self.ptr,1),-p.EBADF)
        self.assertEqual(syscall(self.proc,63,1,self.ptr,1),-p.EBADF)
        self.assertEqual(syscall(self.proc,56,0,0,0),-p.ENOSYS)
        self.assertEqual(self.proc.registers[0],(-p.ENOSYS)&p.MASK64)

    def test_unmapped_read_does_not_advance_input(self):
        self.assertEqual(syscall(self.proc,63,0,0,3),-p.EFAULT)
        self.assertEqual(self.proc.stdin_offset,0)
        self.assertEqual(syscall(self.proc,64,1,0,3),-p.EFAULT)
        self.assertEqual(self.proc.stdout,b"")
        self.assertEqual(syscall(self.proc,63,0,lab.ENTRY,3),-p.EFAULT)
        self.assertEqual(self.proc.stdin_offset,0)

    def test_bound_and_output_limit(self):
        self.assertEqual(syscall(self.proc,64,1,self.ptr,p.MAX_IO+1),-p.EINVAL)
        self.proc.stdout.extend(bytes(p.MAX_OUTPUT))
        self.assertEqual(syscall(self.proc,64,1,self.ptr,1),-p.ENOSPC)

    def test_clock_pid_and_tid(self):
        self.assertEqual(syscall(self.proc,113,1,self.ptr),0)
        self.assertEqual(self.proc.memory.read(self.ptr,16),struct.pack("<qq",1,0))
        self.assertEqual(syscall(self.proc,113,9,self.ptr),-p.EINVAL)
        self.assertEqual(syscall(self.proc,172),1)
        self.assertEqual(syscall(self.proc,178),1)

    def test_trap_requires_instruction_and_valid_registers(self):
        self.proc.pc = lab.ENTRY
        with self.assertRaisesRegex(lab.ElfError,"SVC #0"):
            self.proc.dispatch_svc()
        self.proc.pc = lab.ENTRY+fixture()[1]+4
        self.proc.registers[0]=-1
        with self.assertRaisesRegex(lab.ElfError,"register state"):
            self.proc.dispatch_svc()

    def test_exit_and_budget(self):
        self.assertEqual(syscall(self.proc,94,301),0)
        self.assertEqual(self.proc.exit_status,45)
        with self.assertRaisesRegex(lab.ElfError,"already exited"):
            syscall(self.proc,172)
        other = process()
        other.calls=[{}]*4096
        with self.assertRaisesRegex(lab.ElfError,"budget"):
            syscall(other,172)

    def test_fixture_exit_handoff(self):
        for name,(words,expected) in lab.FIXTURES.items():
            with self.subTest(name=name):
                body=lab.words(words)
                r=p.fixture_exit_handoff(lab.make_elf(body),len(body),expected)
                self.assertEqual(r["exit_status"],expected)
                self.assertFalse(r["host_syscalls_forwarded"])
                self.assertEqual(r["exit_wrapper_register_setup"],"synthetic")

    def test_modified_wrapper_rejected(self):
        source,size=fixture()
        data=bytearray(source); data[-8]=0
        with self.assertRaisesRegex(lab.ElfError,"unexpected fixture exit wrapper"):
            p.fixture_exit_handoff(data,size,42)


if __name__ == "__main__":
    unittest.main()
