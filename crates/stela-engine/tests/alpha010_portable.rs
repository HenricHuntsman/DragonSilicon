//! Portable engine policy, cache preparation and explicit non-x86 refusal.
//! No generated x86 bytes are mapped or invoked in these tests.
use stela_compiler::{GuestAddress, TargetCpu};
use stela_engine::memory::policy::{LowerAddressProfile, MemoryControls, TagCheckFaultMode};

fn leaf() -> Vec<u8> {
    [0x9100_0400u32, 0xd65f_03c0]
        .into_iter()
        .flat_map(u32::to_le_bytes)
        .collect()
}

#[test]
fn alpha010_memory_policy_keeps_translation_bounds() {
    for tbi in [false, true] {
        let controls = MemoryControls::new(
            LowerAddressProfile::new(44, tbi).unwrap(),
            false,
            false,
            false,
            TagCheckFaultMode::Ignore,
            false,
        );
        assert_eq!(controls.translate_address(0x4000).unwrap(), 0x4000);
        assert!(controls.translate_address(1 << 44).is_err());
        let tagged = controls.translate_address(0xab00_0000_0000_4000);
        if tbi {
            assert_eq!(tagged.unwrap(), 0x4000);
        } else {
            assert!(tagged.is_err());
        }
    }
    assert!(LowerAddressProfile::new(0, false).is_err());
}

#[test]
fn alpha010_prepared_artifact_is_not_execution_evidence() {
    let root = tempfile::tempdir().unwrap();
    let first = stela_engine::prepare_leaf_for_target(
        &leaf(),
        GuestAddress(0x4000),
        root.path(),
        TargetCpu::Baseline,
    )
    .unwrap();
    assert!(!first.manifest.verified);
    assert!(first.manifest.native_bytes > 0);
    let second = stela_engine::prepare_leaf_for_target(
        &leaf(),
        GuestAddress(0x4000),
        root.path(),
        TargetCpu::Baseline,
    )
    .unwrap();
    assert_eq!(first.key, second.key);
    assert!(!second.manifest.verified);
}

#[cfg(not(target_arch = "x86_64"))]
#[test]
fn alpha010_non_x86_process_refuses_x86_native_entry() {
    use stela_compiler::block::CheckedMemoryProfile;
    use stela_engine::execution::checked_memory::CheckedMemoryBlock;
    assert!(!TargetCpu::Baseline.supported());
    let refusal = CheckedMemoryBlock::compile(
        1,
        GuestAddress(0x4000),
        leaf(),
        CheckedMemoryProfile::SpAlignmentDisabled,
        TargetCpu::Baseline,
    );
    assert!(refusal.is_err());
}
