//! Test-only accounting of MXCSR controls a translated macOS host admits.
//!
//! Native inputs remain exact. A translated host's effective inputs and
//! nonexecuted coverage must not be reported as native hardware results.

#[cfg(target_os = "macos")]
fn translated_host() -> bool {
    use core::ffi::{c_char, c_int, c_void};
    use std::sync::OnceLock;

    static TRANSLATED: OnceLock<bool> = OnceLock::new();
    *TRANSLATED.get_or_init(|| {
        unsafe extern "C" {
            fn sysctlbyname(
                name: *const c_char,
                old: *mut c_void,
                old_length: *mut usize,
                new: *mut c_void,
                new_length: usize,
            ) -> c_int;
        }
        let mut value: c_int = 0;
        let mut len = core::mem::size_of::<c_int>();
        // SAFETY: the name is NUL-terminated and output storage is live and sized.
        let rc = unsafe {
            sysctlbyname(
                c"sysctl.proc_translated".as_ptr(),
                (&mut value as *mut c_int).cast(),
                &mut len,
                core::ptr::null_mut(),
                0,
            )
        };
        rc == 0 && len == core::mem::size_of::<c_int>() && value == 1
    })
}

#[cfg(not(target_os = "macos"))]
fn translated_host() -> bool {
    false
}

fn inputs_admitted(requested: u32, effective: u32, translated: bool) -> bool {
    requested == effective || translated
}

/// Strict for native and unknown hosts. Only a confirmed translated process
/// may report a distinct effective input; the caller checks that input and
/// restores the original MXCSR.
pub(super) fn check_requested(requested: u32, effective: u32) {
    use std::{
        collections::BTreeSet,
        sync::{Mutex, OnceLock},
    };

    if requested == effective {
        return;
    }
    assert!(
        inputs_admitted(requested, effective, translated_host()),
        "native host did not accept MXCSR {requested:#06x}: {effective:#06x}"
    );
    type Inputs = Mutex<BTreeSet<(u32, u32)>>;
    static SEEN: OnceLock<Inputs> = OnceLock::new();
    if SEEN
        .get_or_init(Default::default)
        .lock()
        .unwrap()
        .insert((requested, effective))
    {
        eprintln!(
            "DRAGONSILICON translated MXCSR requested={requested:#06x} effective={effective:#06x}"
        );
    }
}

#[test]
fn mxcsr_input_policy_is_native_strict_and_translation_explicit() {
    assert!(inputs_admitted(0x1f80, 0x1f80, false));
    assert!(!inputs_admitted(0x1f80, 0x1fa0, false));
    assert!(inputs_admitted(0x1f80, 0x1fa0, true));
}
