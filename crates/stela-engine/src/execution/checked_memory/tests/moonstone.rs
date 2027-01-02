//! Fixed Moonstone process-service handoff qualification, not a guest runner.
use super::*;

const SVC: u32 = 0xd400_0001;
const B_NEXT: u32 = 0x1400_0001;
const NOP: u32 = 0xd503_201f;
const BYTE: u64 = 65;
const RECEIPT: &str = "MOONSTONE_CHECKED ";

fn encode(words: &[u32]) -> Vec<u8> {
    words.iter().flat_map(|word| word.to_le_bytes()).collect()
}

fn compile_at(entry: GuestAddress, words: &[u32]) -> CheckedMemoryBlock {
    CheckedMemoryBlock::compile(
        ASID,
        entry,
        encode(words),
        CheckedMemoryProfile::SpAlignmentDisabled,
        TargetCpu::detect(),
    )
    .unwrap()
}

fn run_at(worker: &mut Worker, body: &CheckedMemoryBlock, thread: &mut ThreadState) {
    assert_eq!(thread.pc, body.identity().entry);
    // SAFETY: only the immutable compile-time fixtures below reach this helper.
    // Their baseline instructions and entry PCs are fixed; no external code,
    // debug/IRQ state, host address or direct-RAM writer is admitted. The
    // existing Worker owns the matching typed process permission and domain.
    let observed = unsafe {
        body.run(
            &worker.controls,
            &worker.system,
            PeThread {
                memory: &mut worker.memory,
                events: Some(&worker.event),
            },
            thread,
        )
    }
    .unwrap();
    assert!(observed.fault.is_none());
    assert_eq!(thread.pc.0, observed.exit.next_pc);
}

#[test]
fn moonstone_checked_memory_service_handoff() {
    for (name, fd_word, pointer_word, expected_result, expected_exit) in [
        ("write", 0xd280_0020, NOP, 1i64, 66u64),
        ("ebadf", 0x9280_0000, NOP, -9, 56),
        ("efault", 0xd280_0020, 0xd280_0001, -14, 51),
    ] {
        let domain = domain();
        let mut worker = Worker::new(&domain);
        assert_eq!(DATA - PC.0, 0x3000);
        let first = [
            0x1001_8001, // adr x1, .+0x3000 (DATA)
            0xd280_0823, // mov x3, #65
            0xf900_0023, // str x3, [x1]
            0xf940_0024, // ldr x4, [x1]
            fd_word,
            pointer_word,
            0xd280_0022, // mov x2, #1
            0xd280_0808, // mov x8, #64 (write)
            B_NEXT,
        ];
        let second = [
            0x8b04_0000, // add x0, x0, x4
            0xd280_0ba8, // mov x8, #93 (exit)
            B_NEXT,
        ];
        // Native dispatch stops at the branch target BEFORE the SVC.
        // The SVC instruction is a fixed fixture boundary, not executed by
        // the checked-memory profile or forwarded to the host kernel.
        let first_svc = PC.0 + (first.len() * 4) as u64;
        let resume_pc = first_svc + 4;
        let last_svc = resume_pc + (second.len() * 4) as u64;
        let mut source = encode(&first);
        source.extend(SVC.to_le_bytes());
        source.extend(encode(&second));
        source.extend(SVC.to_le_bytes());
        let first_block = compile_at(PC, &first);
        let mut thread = ThreadState {
            pc: PC,
            registers: GuestState::default(),
        };
        let initial = thread.registers.clone();
        run_at(&mut worker, &first_block, &mut thread);
        assert_eq!(thread.pc.0, first_svc);
        assert_eq!(thread.registers.x[2], 1);
        assert_eq!(thread.registers.x[3], BYTE);
        assert_eq!(thread.registers.x[4], BYTE);
        assert_eq!(thread.registers.x[8], 64);
        assert_eq!(worker.read(), BYTE);
        assert_eq!(thread.registers.sp, initial.sp);
        assert_eq!(thread.registers.nzcv, initial.nzcv);
        assert_eq!(thread.registers.v, initial.v);
        let expected_fd = if name == "ebadf" { u64::MAX } else { 1 };
        let expected_pointer = if name == "efault" { 0 } else { DATA };
        assert_eq!(thread.registers.x[0], expected_fd);
        assert_eq!(thread.registers.x[1], expected_pointer);
        let before_service = thread.registers.clone();
        let mut output = Vec::new();
        // This fixture models only a single-byte stdout write. All bytes
        // are read through the same checked domain as the native store.
        let result = if thread.registers.x[0] != 1 {
            -9
        } else {
            match worker
                .memory
                .read_scalar(thread.registers.x[1], 1, 0, thread.pc.0)
            {
                Ok(value) => {
                    output.push(value as u8);
                    1
                }
                Err(fault) => {
                    assert_eq!(fault.status, MemoryStatus::Translation);
                    assert_eq!(
                        fault.access,
                        stela_compiler::context::memory::FaultAccess::Read
                    );
                    assert_eq!(
                        (fault.address, fault.pc, fault.completed_bytes),
                        (0, first_svc, 0)
                    );
                    -14
                }
            }
        };
        assert_eq!(result, expected_result);
        thread.registers.x[0] = result as u64;
        let mut expected_state = before_service;
        expected_state.x[0] = result as u64;
        assert_eq!(thread.registers, expected_state);
        thread.pc = GuestAddress(resume_pc);
        let second_block = compile_at(thread.pc, &second);
        run_at(&mut worker, &second_block, &mut thread);
        assert_eq!(thread.pc.0, last_svc);
        assert_eq!(thread.registers.x[8], 93);
        assert_eq!(thread.registers.x[0], expected_exit);
        assert_eq!(thread.registers.x[4], BYTE);
        assert_eq!(worker.read(), BYTE);
        let expected_output = if name == "write" { vec![65u8] } else { vec![] };
        assert_eq!(output, expected_output);
        println!(
            "{RECEIPT}{}",
            serde_json::json!({
                "name": name,
                "source_sha256": stela_formats::sha256(&source),
                "first_block": first_block.identity(),
                "second_block": second_block.identity(),
                "first_svc_pc": first_svc,
                "resume_pc": resume_pc,
                "last_svc_pc": last_svc,
                "service_return": result,
                "loaded_value": thread.registers.x[4],
                "memory_value": worker.read(),
                "exit": thread.registers.x[0],
                "stdout_bytes": output,
                "native_svc_executed": false,
                "host_syscalls_forwarded": false,
            })
        );
    }
}

#[test]
fn moonstone_checked_memory_refuses_native_svc() {
    assert!(
        CheckedMemoryBlock::compile(
            ASID,
            PC,
            encode(&[SVC]),
            CheckedMemoryProfile::SpAlignmentDisabled,
            TargetCpu::detect(),
        )
        .is_err()
    );
}

#[test]
fn moonstone_checked_memory_native_fault_stops_before_service() {
    let domain = domain();
    let mut worker = Worker::new(&domain);
    // First checked store retires; the next load from an unmapped address
    // must stop at its original PC without reaching the branch to a service.
    let body = block(&[STR, 0xf940_0062, B_NEXT]);
    let mut registers = state(DATA);
    registers.x[1] = BYTE;
    registers.x[3] = 0xa000;
    let before = registers.clone();
    let observed = worker.run(&body, &mut registers).unwrap();
    let fault = observed.fault.unwrap();
    assert_eq!(fault.status, MemoryStatus::Translation);
    assert_eq!(
        (fault.address, fault.pc, fault.completed_bytes),
        (0xa000, PC.0 + 4, 0)
    );
    assert_eq!(registers, before);
    assert_eq!(worker.read(), BYTE);

    let body = block(&[STR, B_NEXT]);
    registers.x[0] = ALIAS + 0x1000; // existing read-only alias
    registers.x[1] = 99;
    let before = registers.clone();
    let fault = worker.run(&body, &mut registers).unwrap().fault.unwrap();
    assert_eq!(fault.status, MemoryStatus::Permission);
    assert_eq!(
        (fault.address, fault.pc, fault.completed_bytes),
        (ALIAS + 0x1000, PC.0, 0)
    );
    assert_eq!(registers, before);
    assert_eq!(worker.read(), BYTE);
}

#[test]
fn moonstone_checked_memory_stack_abi_roundtrip() {
    // Same two fixed leaf bodies as moonstone_binary_ir.FIXTURES, with
    // the final RET replaced by a branch to an explicit engine boundary.
    for (body, args, expected, offset, stored) in [
        (
            &[0xd100_43ff, 0xf900_03e0, 0xf940_03e0, 0x9100_43ff, B_NEXT][..],
            [42, 0],
            42,
            0,
            42,
        ),
        (
            &[
                0xd100_43ff,
                0xf900_07e1,
                0xf940_07e2,
                0x8b02_0000,
                0x9100_43ff,
                B_NEXT,
            ][..],
            [7, 9],
            16,
            8,
            9,
        ),
    ] {
        let domain = domain();
        let mut worker = Worker::new(&domain);
        let native = compile_at(PC, body);
        let mut thread = ThreadState {
            pc: PC,
            registers: GuestState::default(),
        };
        thread.registers.x[..2].copy_from_slice(&args);
        thread.registers.sp = DATA + 16;
        let before = thread.registers.clone();
        run_at(&mut worker, &native, &mut thread);
        assert_eq!(thread.pc.0, PC.0 + body.len() as u64 * 4);
        assert_eq!(thread.registers.x[0], expected);
        assert_eq!(thread.registers.sp, before.sp);
        assert_eq!(thread.registers.nzcv, before.nzcv);
        assert_eq!(thread.registers.x[19..], before.x[19..]);
        assert_eq!(
            worker
                .memory
                .read_scalar(DATA + offset, 8, 0, PC.0)
                .unwrap() as u64,
            stored
        );
        println!(
            "MOONSTONE_STACK_ABI {}",
            serde_json::json!({
                "source_sha256": stela_formats::sha256(&encode(body)),
                "block": native.identity(),
                "result": expected,
                "stack_restored": true,
                "stored": stored,
                "stack_offset": offset,
            })
        );
    }
}

#[test]
fn moonstone_checked_memory_mixed_width_abi() {
    // Alpha013 stack_mixed_overwrite: overwrite only the upper little-endian
    // word, then load the complete doubleword. RET replaced with B_NEXT.
    let body = [
        0xd100_43ff,
        0xf900_03e0,
        0xb900_07e1,
        0xf940_03e0,
        0x9100_43ff,
        B_NEXT,
    ];
    let domain = domain();
    let mut worker = Worker::new(&domain);
    let native = compile_at(PC, &body);
    let mut thread = ThreadState {
        pc: PC,
        registers: GuestState::default(),
    };
    thread.registers.x[0] = 0x1122_3344_5566_7788;
    thread.registers.x[1] = 0xffff_ffff_aabb_ccdd;
    thread.registers.sp = DATA + 16;
    let before = thread.registers.clone();
    run_at(&mut worker, &native, &mut thread);
    assert_eq!(thread.pc.0, PC.0 + body.len() as u64 * 4);
    assert_eq!(thread.registers.x[0], 0xaabb_ccdd_5566_7788);
    assert_eq!(thread.registers.sp, before.sp);
    assert_eq!(thread.registers.nzcv, before.nzcv);
    assert_eq!(worker.read(), 0xaabb_ccdd_5566_7788);
    println!(
        "MOONSTONE_MIXED_ABI {}",
        serde_json::json!({
            "source_sha256": stela_formats::sha256(&encode(&body)),
            "block": native.identity(),
            "result": thread.registers.x[0],
            "stack_restored": true,
        })
    );
}

#[test]
fn moonstone_checked_memory_eight_integer_registers() {
    let body = [
        0x8b01_0000,
        0x8b02_0000,
        0x8b03_0000,
        0x8b04_0000,
        0x8b05_0000,
        0x8b06_0000,
        0x8b07_0000,
        B_NEXT,
    ];
    let domain = domain();
    let mut worker = Worker::new(&domain);
    let native = compile_at(PC, &body);
    let mut thread = ThreadState {
        pc: PC,
        registers: GuestState::default(),
    };
    thread.registers.x[..8].copy_from_slice(&[1, 2, 3, 4, 5, 6, 7, 8]);
    let before = thread.registers.clone();
    run_at(&mut worker, &native, &mut thread);
    assert_eq!(thread.pc.0, PC.0 + body.len() as u64 * 4);
    assert_eq!(thread.registers.x[0], 36);
    assert_eq!(thread.registers.x[1..], before.x[1..]);
    assert_eq!(thread.registers.nzcv, before.nzcv);
    assert_eq!(thread.registers.sp, before.sp);
    println!(
        "MOONSTONE_EIGHT_ARGS {}",
        serde_json::json!({
            "source_sha256": stela_formats::sha256(&encode(&body)),
            "block": native.identity(),
            "result": thread.registers.x[0],
        })
    );
}
