//! Host CPU admission for each independently owned execution boundary.
pub(crate) mod system;
#[cfg(all(feature = "std", not(test)))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    target.supported()
}
/// Only Linux x86-64 tests may use the explicit SIGILL instruction models.
#[cfg(all(feature = "std", test, target_arch = "x86_64", target_os = "linux"))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    stela_compiler::x86_64::modeled::host().supports(target)
}
/// Other hosts get actual process capability checks, never a fictional baseline.
#[cfg(all(
    feature = "std",
    test,
    not(all(target_arch = "x86_64", target_os = "linux"))
))]
pub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {
    target.supported()
}
/// The freestanding build admits no host execution boundary.
#[cfg(not(feature = "std"))]
pub(crate) fn admitted(_target: stela_compiler::TargetCpu) -> bool {
    false
}
