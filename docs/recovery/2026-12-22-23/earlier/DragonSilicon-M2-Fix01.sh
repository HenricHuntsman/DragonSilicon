#!/bin/bash
# DragonSilicon Alpha003 M2 test compatibility candidate. Patch hunks retain upstream licences.
set -eu
umask 077
export PATH="$HOME/.cargo/bin:$HOME/.kilo/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"
export CARGO_BUILD_JOBS=1 RUST_TEST_THREADS=1 RUSTUP_TOOLCHAIN=1.99.1 CARGO_TERM_COLOR=never
unset RUSTFLAGS CARGO_ENCODED_RUSTFLAGS CARGO_BUILD_TARGET
cd "${DRAGONSILICON_SRC:-$HOME/DragonHub/DragonSilicon}"
test -f Cargo.lock && test -f crates/stela-cli/Cargo.toml || { echo "Expected Alpha003 source folder"; exit 1; }
base="$HOME/DragonHub/DragonSilicon-Reports"
mkdir -p "$base"
out=$(mktemp -d "$base/M2-Fix01.XXXXXXXX")
echo "Report: $out"
cat > "$out/fix.patch" <<'PATCH'
diff --git a/crates/stela-compiler/src/x86_64/asm/vector_extensions.rs b/crates/stela-compiler/src/x86_64/asm/vector_extensions.rs
index 9f97a2e..6affdc7 100644
--- a/crates/stela-compiler/src/x86_64/asm/vector_extensions.rs
+++ b/crates/stela-compiler/src/x86_64/asm/vector_extensions.rs
@@ -1376,7 +1376,7 @@ pub(crate) mod execution {
     }
 }
 
-#[cfg(test)]
+#[cfg(all(test, target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod scalable_tests;
 
 #[cfg(test)]
@@ -1626,6 +1626,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn byte_dots_match_the_lane_model_on_each_host_form() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
@@ -1950,6 +1951,7 @@ mod tests {
         );
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn lane_compares_match_the_sse_recipes() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
@@ -2062,6 +2064,7 @@ mod tests {
         );
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn saturating_narrows_match_the_sse_recipes() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
@@ -2148,6 +2151,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn quadword_absolute_values_match_the_sse2_recipe() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
@@ -2192,6 +2196,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn integer_conversions_match_the_baseline_recipes() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
@@ -2402,6 +2407,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn byte_tables_match_the_lane_model() {
         use crate::{GuestAddress, GuestState, context::ExecutionContext};
diff --git a/crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs b/crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs
index 605d0fa..f68840a 100644
--- a/crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs
+++ b/crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs
@@ -6,11 +6,13 @@
 use super::{emit_for_target, emit_system_mode};
 #[cfg(all(target_arch = "x86_64", target_os = "linux"))]
 use crate::x86_64::flag_word;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
+use crate::x86_64::native;
 use crate::{
     GuestAddress, GuestState, Lifter, TargetCpu,
     aarch64::{Decoder, Instruction},
     state::Limit,
-    x86_64::{MemoryChecks, NativeSystem, native, pinned},
+    x86_64::{MemoryChecks, NativeSystem, pinned},
 };
 use alloc::{vec, vec::Vec};
 
@@ -117,6 +119,7 @@ fn blocks(words: &[u32], target: TargetCpu) -> (Vec<u8>, Vec<u8>) {
 
 /// Run both blocks of `words` from states that hold each pair of `VALUES`
 /// in X0 and X1 and assert that they leave the same state and exit.
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 fn agree(words: &[u32], target: TargetCpu, memory: &mut [u64; 2]) -> usize {
     let (system, frame) = blocks(words, target);
     let mut runs = 0;
diff --git a/crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs b/crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs
index 001a641..c3210e2 100644
--- a/crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs
+++ b/crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs
@@ -2,11 +2,13 @@
 //! ([`crate::x86_64::vector_cache`]) run as the frame layout does, and
 //! every fault site, exit and helper finds the exact V state.
 use super::*;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
+use crate::x86_64::native;
 use crate::{
     GuestState, Lifter, Limit, TargetCpu,
     aarch64::Decoder,
     block::RecoverySiteKind,
-    x86_64::{MemoryChecks, NativeSystem, native, pinned},
+    x86_64::{MemoryChecks, NativeSystem, pinned},
 };
 
 /// Guest memory at X1.
diff --git a/crates/stela-compiler/src/x86_64/pinned.rs b/crates/stela-compiler/src/x86_64/pinned.rs
index 0085271..d71eab5 100644
--- a/crates/stela-compiler/src/x86_64/pinned.rs
+++ b/crates/stela-compiler/src/x86_64/pinned.rs
@@ -661,6 +661,7 @@ mod tests {
                 let mut pinned = direct(operation);
                 pinned.asm().ret();
                 let pinned = entered(&pinned);
+                #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
                 for bytes in [&frame[..], &pinned[..]] {
                     let mut state = initial.clone();
                     super::super::native::run(bytes, &mut state);
@@ -831,6 +832,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn bmi1_bic_preserves_aliases_and_bics_flags() {
         if !TargetCpu::detect().supports(TargetCpu::Bmi1) {
@@ -883,6 +885,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn binary_operands_keep_aliases_widths_and_flags() {
         use crate::{
@@ -1126,6 +1129,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn pinned_code_computes_what_frame_code_computes() {
         use crate::{
@@ -1376,6 +1380,7 @@ mod tests {
 
     /// A block runs past forward conditional branches; a taken one leaves
     /// by a side exit, with the instructions it skipped in its exit.
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn a_block_runs_past_forward_branches_and_leaves_by_side_exits() {
         use crate::{
@@ -1427,6 +1432,7 @@ mod tests {
     }
 
     /// Every form against the frame code, as a block runs it in the engine.
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn every_form_computes_what_frame_code_computes() {
         use crate::{
@@ -1514,6 +1520,7 @@ mod tests {
     /// Blocks whose runs keep guest registers in scratch registers
     /// ([`Span`]) against the same blocks without them, as data independent
     /// timing compiles them, through side exits and both kinds of checks.
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn runs_compute_what_pinned_code_without_them_computes() {
         use crate::{
@@ -1600,6 +1607,7 @@ mod tests {
 
     /// Vector and crypto forms' scratch registers, on both of their tiers,
     /// are none of the pinned ones.
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn vector_forms_compute_what_frame_code_computes() {
         use crate::{
diff --git a/crates/stela-compiler/src/x86_64/register_read.rs b/crates/stela-compiler/src/x86_64/register_read.rs
index a7543d5..50e2143 100644
--- a/crates/stela-compiler/src/x86_64/register_read.rs
+++ b/crates/stela-compiler/src/x86_64/register_read.rs
@@ -2115,6 +2115,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn write_thunks_store_the_kept_bits_only_while_the_cell_is_open() {
         use crate::GuestState;
@@ -2211,6 +2212,7 @@ mod tests {
         assert_eq!(unsafe { target.read() }, 0);
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn stack_select_moves_the_frame_sp_between_the_stacks() {
         use crate::GuestState;
diff --git a/crates/stela-compiler/src/x86_64/simd/sha3.rs b/crates/stela-compiler/src/x86_64/simd/sha3.rs
index 29ca52b..1e92dd9 100644
--- a/crates/stela-compiler/src/x86_64/simd/sha3.rs
+++ b/crates/stela-compiler/src/x86_64/simd/sha3.rs
@@ -178,6 +178,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn ternary_logic_and_rotates_match_the_sse2_recipes() {
         use crate::x86_64::asm::vector_extensions::execution::Native;
diff --git a/crates/stela-compiler/src/x86_64/simd/sha512.rs b/crates/stela-compiler/src/x86_64/simd/sha512.rs
index 7cec5f3..ddd30f8 100644
--- a/crates/stela-compiler/src/x86_64/simd/sha512.rs
+++ b/crates/stela-compiler/src/x86_64/simd/sha512.rs
@@ -392,6 +392,7 @@ pub(super) fn emit(code: &mut Code, operand: &Operand, target: TargetCpu) {
 #[cfg(test)]
 mod tests {
     use super::*;
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     use crate::{
         GuestState, context::ExecutionContext, x86_64::asm::vector_extensions::execution::Native,
     };
@@ -433,6 +434,7 @@ mod tests {
         }
     }
 
+    #[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
     #[test]
     fn both_recipes_match_the_arm_pseudocode_under_all_alias_partitions() {
         let host = crate::x86_64::modeled::host();
diff --git a/crates/stela-compiler/src/x86_64/simd/shifts/tests.rs b/crates/stela-compiler/src/x86_64/simd/shifts/tests.rs
index 2029785..d1597c6 100644
--- a/crates/stela-compiler/src/x86_64/simd/shifts/tests.rs
+++ b/crates/stela-compiler/src/x86_64/simd/shifts/tests.rs
@@ -342,6 +342,7 @@ fn avx2_register_shifts_match_signed_byte_counts_with_aliases() {
     }
 }
 
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 #[test]
 fn gfni_byte_and_avx512_qword_shifts_match_the_sse2_recipes() {
     use crate::x86_64::asm::vector_extensions::execution::Native;
diff --git a/crates/stela-driver-base/src/lib.rs b/crates/stela-driver-base/src/lib.rs
index 9976b90..8952313 100644
--- a/crates/stela-driver-base/src/lib.rs
+++ b/crates/stela-driver-base/src/lib.rs
@@ -203,7 +203,9 @@ impl Clock {
         #[cfg(target_arch = "x86_64")]
         // SAFETY: RDTSC has no memory effects; x86-64 always has it.
         return unsafe { core::arch::x86_64::_rdtsc() };
-        #[cfg(not(target_arch = "x86_64"))]
+        #[cfg(all(not(target_arch = "x86_64"), any(test, feature = "test-support")))]
+        return test_clock::raw_ticks();
+        #[cfg(all(not(target_arch = "x86_64"), not(any(test, feature = "test-support"))))]
         unreachable!("the time-stamp counter read outside x86-64")
     }
 
@@ -420,8 +422,7 @@ mod tests {
     /// The raw counter moved by this thread's offset; the raw counter
     /// itself on every other test thread.
     fn corrected() -> u64 {
-        // SAFETY: RDTSC has no memory effects; x86-64 always has it.
-        let raw = unsafe { core::arch::x86_64::_rdtsc() };
+        let raw = test_clock::raw_ticks();
         raw.wrapping_add(OFFSET.with(core::cell::Cell::get))
     }
 
@@ -431,15 +432,13 @@ mod tests {
         const OFFSET_TICKS: u64 = 1 << 50;
         on_counter(corrected);
         OFFSET.with(|offset| offset.set(OFFSET_TICKS));
-        // SAFETY: as in `corrected`.
-        let before = unsafe { core::arch::x86_64::_rdtsc() };
+        let before = test_clock::raw_ticks();
         let ticks = Clock::ticks();
         let clock = Clock {
             ticks_per_microsecond: 1,
         };
         let micros = clock.try_now_us().unwrap();
-        // SAFETY: as in `corrected`.
-        let after = unsafe { core::arch::x86_64::_rdtsc() };
+        let after = test_clock::raw_ticks();
         OFFSET.with(|offset| offset.set(0));
         let range = before.wrapping_add(OFFSET_TICKS)..=after.wrapping_add(OFFSET_TICKS);
         assert!(range.contains(&ticks), "{ticks:#x} outside {range:x?}");
diff --git a/crates/stela-driver-base/src/test_clock.rs b/crates/stela-driver-base/src/test_clock.rs
index 615b94b..d7acee2 100644
--- a/crates/stela-driver-base/src/test_clock.rs
+++ b/crates/stela-driver-base/src/test_clock.rs
@@ -30,14 +30,28 @@ std::thread_local! {
 /// nest; time never runs backwards across them.
 pub struct Guard(PhantomData<*const ()>);
 
+/// Host clock used only by tests and test-support fixtures.
+pub(crate) fn raw_ticks() -> u64 {
+    #[cfg(target_arch = "x86_64")]
+    {
+        // SAFETY: RDTSC has no memory effects and is present on x86-64.
+        unsafe { core::arch::x86_64::_rdtsc() }
+    }
+    #[cfg(not(target_arch = "x86_64"))]
+    {
+        // One tick per microsecond, matching the virtual fixture calibration.
+        static START: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
+        START.get_or_init(std::time::Instant::now).elapsed().as_micros() as u64
+    }
+}
+
 /// Make this thread's counter virtual, continuing from the real counter so
 /// deadlines taken before the first guard keep their meaning.
 pub fn virtualize() -> Guard {
     STATE.with(|state| {
         let mut current = state.get();
         if current.guards == 0 {
-            // SAFETY: RDTSC has no memory effects; x86-64 always has it.
-            current.now = current.now.max(unsafe { core::arch::x86_64::_rdtsc() });
+            current.now = current.now.max(raw_ticks());
         }
         current.guards += 1;
         state.set(current);
diff --git a/crates/stela-engine/src/floating/tests.rs b/crates/stela-engine/src/floating/tests.rs
index ae42286..4219bcf 100644
--- a/crates/stela-engine/src/floating/tests.rs
+++ b/crates/stela-engine/src/floating/tests.rs
@@ -1360,6 +1360,7 @@ fn unsupported_conversion_controls_preserve_every_register_flags_and_status() {
     }
 }
 
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 #[test]
 fn vector_self_comparisons_accept_zeros_and_infinities_without_fp_status() {
     use crate::execution::platform::Mapping;
@@ -1458,6 +1459,8 @@ fn vector_self_comparisons_accept_zeros_and_infinities_without_fp_status() {
 
 #[cfg(all(feature = "std", target_arch = "x86_64"))]
 mod changed_native;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod fused_native;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod half_conversion_native;
 mod traps;
diff --git a/crates/stela-engine/src/machine/engine/parallel/tests.rs b/crates/stela-engine/src/machine/engine/parallel/tests.rs
index 0b5e442..48b46db 100644
--- a/crates/stela-engine/src/machine/engine/parallel/tests.rs
+++ b/crates/stela-engine/src/machine/engine/parallel/tests.rs
@@ -3449,6 +3449,7 @@ fn a_pe_inside_a_block_has_applied_every_post_counted_as_applied() {
 /// in any state and across derived state changes, and exits to the engine
 /// once a post or an open code page cell leaves it something to complete;
 /// the engine's DSB completes that and reopens the native path.
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 #[test]
 fn native_dsb_completes_only_without_outstanding_maintenance() {
     use super::super::mirrors::{BARRIER, CODE_PAGE};
diff --git a/crates/stela-engine/src/machine/engine/tests.rs b/crates/stela-engine/src/machine/engine/tests.rs
index feeadc5..a33f001 100644
--- a/crates/stela-engine/src/machine/engine/tests.rs
+++ b/crates/stela-engine/src/machine/engine/tests.rs
@@ -300,7 +300,7 @@ impl Host for FakeHost {
     fn memory_low(&self) -> bool {
         self.memory_low
     }
-    #[cfg(host_memory)]
+    #[cfg(all(host_memory, target_arch = "x86_64", any(target_os = "linux", target_os = "macos")))]
     fn context_entry(&mut self, code: NativeCode) -> Option<usize> {
         // Context leaves run: they touch only the state, the context and
         // the memory service.
@@ -7878,6 +7878,7 @@ fn implementation_defined_values_complete_natively_after_the_engine_does() {
 /// SEVL and a WFE that finds an event set complete natively on the event
 /// register in any state and across derived state changes; a WFE that finds
 /// it clear exits for the engine to wait.
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 #[test]
 fn event_instructions_complete_natively_on_the_event_register() {
     const ADD: u32 = 0x9100_0400; // add x0, x0, #1
@@ -7932,6 +7933,7 @@ fn event_instructions_complete_natively_on_the_event_register() {
 /// CLREX completes natively on the frame's monitor while the engine holds
 /// none of its own, in any state; with an engine monitor it exits for the
 /// engine to clear it.
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 #[test]
 fn clrex_completes_natively_while_the_monitor_lives_in_the_frame() {
     use crate::machine::cpu::{RESERVATION_GRANULE, Reservation};
@@ -9916,11 +9918,15 @@ fn upper_occupancy_lists_the_mapped_level_one_ranges_and_outermost_blocks() {
 
 mod arena;
 mod context_id;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod cycles_native;
 mod exits;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod fast_ipi_native;
 mod floating_point_traps;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod instructions_native;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod native_exceptions;
 mod one_sided;
 mod permission_kept;
@@ -9934,6 +9940,7 @@ mod stage2_syndrome;
 mod table_base;
 mod tagged;
 mod thread_switch;
+#[cfg(all(target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod timer_native;
 
 #[test]
diff --git a/crates/stela-engine/src/memory/binding/lifecycle.rs b/crates/stela-engine/src/memory/binding/lifecycle.rs
index 7c77881..1bab2b4 100644
--- a/crates/stela-engine/src/memory/binding/lifecycle.rs
+++ b/crates/stela-engine/src/memory/binding/lifecycle.rs
@@ -163,5 +163,5 @@ impl OwnedMemory {
     }
 }
 
-#[cfg(test)]
+#[cfg(all(test, target_arch = "x86_64", any(target_os = "macos", target_os = "linux")))]
 mod tests;
PATCH
cat > "$out/original.sha256" <<'HASH'
d26080ecd9513b6a247c046b405e7f0cdc50281a2f58f840b2af8156b3025061  crates/stela-compiler/src/x86_64/asm/vector_extensions.rs
9bafe8e07512764534b1ca6c73bd97768ade05abf4d361551659fbcb423b5afa  crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs
97aeea37c4f1143a4f11d008b31f147a9af076f43007e064282b6201d11490dd  crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs
5bd00ca076f3d380e84e5a7c05b2d42ebbdd167ae071642a1c5dd62076ee612f  crates/stela-compiler/src/x86_64/pinned.rs
55ca7c9c5dc42a5ee8e77bcf64c59437fc46b1a1ed3039e3af7b98abcfcfac63  crates/stela-compiler/src/x86_64/register_read.rs
269647a0c2c2a96d7f1e9e3996c23aec63a4926d4eebb124441855b5c7ebd189  crates/stela-compiler/src/x86_64/simd/sha3.rs
1539ad8e813e6e9327d5cdee8bf777cd7fc1a348186e8debe16bf658fe2ee211  crates/stela-compiler/src/x86_64/simd/sha512.rs
d0329623731374b57027cf70af9a2108c951f7fa18c8542d1d7d8c8a066712ef  crates/stela-compiler/src/x86_64/simd/shifts/tests.rs
39fe4549a99f63ef39e31204a07448bb37452214e3be91816be6bc69c5b34386  crates/stela-driver-base/src/lib.rs
5712f33efd5bb8e0e0c277d877b866728868a2d6007e3ee44bf0442d810d6a38  crates/stela-driver-base/src/test_clock.rs
154949cfa3a680ef1bb95828c400e4e14d4dc13c56421d7d4045849461b0cc62  crates/stela-engine/src/floating/tests.rs
38ec54a2cc0a5452ea6b4fcc15370f8bcbd0b854f5566117f2766255ded3b137  crates/stela-engine/src/machine/engine/parallel/tests.rs
f421ada524530d64c28cc18fe2af5fc5b0c2c30a743ed1f31163698e7f895b85  crates/stela-engine/src/machine/engine/tests.rs
755b231a9a2c594cab6cbf08e05bcb851330160689cca93e1a1b6e265e2b4da0  crates/stela-engine/src/memory/binding/lifecycle.rs
HASH
cat > "$out/fixed.sha256" <<'HASH'
04d6700c0f839497c0b3efe456a99ac6eb5fed78568ea223858ccbd8abf09480  crates/stela-compiler/src/x86_64/asm/vector_extensions.rs
d010e49c792fd153afcfda75c87d6990471452638eb1cd512355278fd73470d8  crates/stela-compiler/src/x86_64/block/lazy_flags_tests.rs
a98d781d8cc411bbd371cc67543007c9db699e4a10113c694d30b06558b793a9  crates/stela-compiler/src/x86_64/block/vector_cache_tests.rs
8196b898b6ded2a804845dda99013c422dc5bcd4ac48a2d84d6b79c592a3d300  crates/stela-compiler/src/x86_64/pinned.rs
38f4f84cd65be8dcb5d32cf89c45e87ebc802e3fb825a92c1c74e18a3ad5b1f0  crates/stela-compiler/src/x86_64/register_read.rs
cbbd47c7f95d1105d11b41ade268bb3b57298bc152e5214a9b15844b53cd3967  crates/stela-compiler/src/x86_64/simd/sha3.rs
d054a2245827f15a998832521a5fa57e9d996ed9f24558a6d2f315cde604805a  crates/stela-compiler/src/x86_64/simd/sha512.rs
81861b8bb4bedba4f40444d4fe602c8ee70339caee7e552caa86096183062186  crates/stela-compiler/src/x86_64/simd/shifts/tests.rs
603ee45801757e1c5ac9adfe0b9d38d7a10afa07e2f878f20210439e18d1c4fd  crates/stela-driver-base/src/lib.rs
22dd36375c19572745ef3213b896286c7f23bac40ff024c6a029b636b2382714  crates/stela-driver-base/src/test_clock.rs
bbea8dbf9d622f24c425a2737dd2400b370c309400fc09b55e0794ab75bb64df  crates/stela-engine/src/floating/tests.rs
0bc21471b12ed6188e1ecf9b80537a0e11b3bf5afe2383115044b55bf803736e  crates/stela-engine/src/machine/engine/parallel/tests.rs
e7e24cf1b389ea59dbfc07e1d8df6d36fc7afa9e2bf670982a9f5218d36a570e  crates/stela-engine/src/machine/engine/tests.rs
d6a74767da0952a19444a5dbf4e67f3aba1d4ff884418820dae2a12d28c38933  crates/stela-engine/src/memory/binding/lifecycle.rs
HASH
hashcheck(){ shasum -a 256 -c "$1" > "$2" 2>&1; }
for f in $(awk '{print $2}' "$out/original.sha256"); do
  if [ -L "$f" ] || [ "$(cd "$(dirname "$f")" && pwd -P)" != "$(pwd -P)/$(dirname "$f")" ]; then echo "Unexpected path: $f"; exit 1; fi
done
if hashcheck "$out/fixed.sha256" "$out/check.log"; then
  state=patched
elif hashcheck "$out/original.sha256" "$out/original.log"; then
  state=original
else
  state=custom
  echo "Local edits or different source. Keeping all files intact. Running diagnostics only."
  grep -v ': OK$' "$out/original.log" || true
fi
echo "$state" > "$out/state"
case "${1:-run}" in
  check) echo "$state"; if [ "$state" = original ]; then git apply --check "$out/fix.patch"; fi; exit 0;;
  restore) [ "$state" = patched ] || { echo "Restore refused. Files do not exactly match Fix01."; exit 1; }
    git apply -R --check "$out/fix.patch"; git apply -R "$out/fix.patch"; hashcheck "$out/original.sha256" "$out/restored.log"; echo 'Source restored.'; exit 0;;
  run|verify) ;;
  *) echo 'Use run, check, verify or restore'; exit 1;;
esac
rustup run 1.99.1 rustc -vV > "$out/host.txt"
grep -q '^host: aarch64-apple-darwin$' "$out/host.txt" || { echo 'Expected native Apple Silicon Rust 1.99.1'; exit 1; }
if [ "$state" = original ] && [ "${1:-run}" = run ]; then
  git apply --check "$out/fix.patch"
  awk '{print $2}' "$out/original.sha256" > "$out/paths"
  tar -czf "$out/before.tar.gz" -T "$out/paths"
  hashcheck "$out/original.sha256" "$out/preapply.log"
  git apply "$out/fix.patch"
  hashcheck "$out/fixed.sha256" "$out/applied.log"
  echo 'Applied Fix01. All 14 file hashes match.' | tee -a "$out/state"
fi
bad=0
run(){
  local name=$1 rc=0
  shift
  echo "Running $name"
  nice -n 15 "$@" > "$out/$name.log" 2>&1 || rc=$?
  echo "$name exit=$rc" | tee -a "$out/status.txt"
  if [ "$rc" -ne 0 ]; then
    bad=1
    grep -E '^error|^ +-->|^test result:|^failures:' "$out/$name.log" | head -24 || true
    tail -5 "$out/$name.log"
  else tail -3 "$out/$name.log"; fi
  return "$rc"
}
cargo=(rustup run 1.99.1 cargo)
run cli "${cargo[@]}" run --locked -p stela-cli --bin stela -- --help || true
for c in compiler engine driver-base; do
  run "$c" "${cargo[@]}" test --locked -p "stela-$c" --lib -- --test-threads=1 || true
done
run workspace-compile "${cargo[@]}" test --workspace --locked --no-run || true
if rustup target list --installed --toolchain 1.99.1 | grep -qx x86_64-apple-darwin; then
  run intel-compile "${cargo[@]}" test --locked --target x86_64-apple-darwin -p stela-compiler -p stela-engine -p stela-driver-base --lib --no-run || true
else echo "Intel target unavailable. Intel tests unverified." >> "$out/status.txt"; fi
{
  cat "$out/host.txt" "$out/state" "$out/status.txt"
  for log in "$out"/*.log; do
    echo "=== ${log##*/} ==="
    grep -E '^error|^ +-->|^test result:|^test .*FAILED|^failures:|^thread .*panicked|^ *Finished |: FAILED' "$log" | head -160 || true
  done
} > "$out/summary.txt"
echo "Share $out/summary.txt"
if [ "$bad" = 1 ]; then
  echo "Kilo follow-up: inspect $out/summary.txt and corresponding full logs. Preserve portable tests and existing edits. No commits, firmware or USB operations."
fi
exit "$bad"
