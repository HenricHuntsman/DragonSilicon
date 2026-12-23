//! Host CPU admission for each independently owned execution boundary.
pub(crate) mod system;
#[cfg(all(feature = "std", not(test)))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    target.supported()
}
/// Tests also run blocks on the instructions the host's SIGILL models provide.
#[cfg(all(feature = "std", test, target_arch = "x86_64"))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    stela_compiler::x86_64::modeled::host().supports(target)
}
/// On non-x86_64 hosts in tests, admit the baseline configuration target so
/// test fixtures can construct domains; actual native execution paths are
/// gated on x86_64 elsewhere.
#[cfg(all(feature = "std", test, not(target_arch = "x86_64")))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    target == stela_compiler::TargetCpu::Baseline
}
/// The freestanding build admits no host execution boundary.
#[cfg(not(feature = "std"))]
pub(crate) fn admitted(_target: stela_compiler::TargetCpu) -> bool {
    false
}
