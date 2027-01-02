//! Host-independent ARM64 decoding and x86-64 byte generation. Never execute
//! emitted bytes here, including on x86-64.
use stela_compiler::{
    GuestAddress, Options, TargetCpu,
    block::{BlockProfile, CheckedMemoryProfile, Features},
};

fn words(input: &[u32]) -> Vec<u8> {
    input.iter().copied().flat_map(u32::to_le_bytes).collect()
}

#[test]
fn alpha010_arithmetic_leaf_emits_deterministic_bytes() {
    let source = words(&[0x9100_0400, 0xd65f_03c0]); // add x0,x0,#1; ret
    for target in [TargetCpu::Baseline, TargetCpu::Sse41] {
        let options = Options::new(BlockProfile::new(Features::LEAF), target);
        let first = stela_compiler::compile(&source, GuestAddress(0x4000), &options).unwrap();
        let again = stela_compiler::compile(&source, GuestAddress(0x4000), &options).unwrap();
        assert_eq!(first.source_bytes, source.len());
        assert!(!first.native.x86_64_code.is_empty());
        assert_eq!(first.native.x86_64_code, again.native.x86_64_code);
        assert_eq!(first.native.source_map, again.native.source_map);
    }
}

#[test]
fn alpha010_checked_store_has_compiler_derived_requirements() {
    let source = words(&[0xf900_0001, 0xd65f_03c0]); // str x1,[x0]; ret
    let options = Options::new(
        BlockProfile::ORDINARY.with_checked_memory(CheckedMemoryProfile::SpAlignmentDisabled),
        TargetCpu::Baseline,
    );
    let plan = stela_compiler::block::CompilationPlan::new(&source, GuestAddress(0x4000), &options)
        .unwrap();
    assert_eq!(plan.source_bytes(), source.len());
    assert!(plan.memory_requirements().is_some());
    let emitted = plan.compile().unwrap();
    assert!(!emitted.native.x86_64_code.is_empty());
}

#[test]
fn alpha010_invalid_input_cannot_be_a_complete_leaf() {
    let options = Options::new(BlockProfile::new(Features::LEAF), TargetCpu::Baseline);
    assert!(stela_compiler::compile(&[0xff, 0xff, 0xff], GuestAddress(0x4000), &options).is_err());
}
