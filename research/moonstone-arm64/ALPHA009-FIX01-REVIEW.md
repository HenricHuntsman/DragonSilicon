# DragonSilicon 2027 — Alpha009 Fix01: component and qualification review

Date: 2027-01-02 AEDT. Parent: `b51e597ee63e8d0514f80b54ac11db8ee43028cf`
(draft PR #12), stacked on Alpha008. This is a forward candidate; no main merge.

## What exists now

| Component | Implemented | Evidence boundary |
|---|---|---|
| Intake and ELF identity | Shared bounded regular-file/descriptor validation, ELF class, byte order and ISA | Read-only inspection; not complete archive, image or runtime support |
| Partition/source inventory | File and APK native library inventory, limits, per-file outcomes, source classification | Opaque containers and unvisited payloads are not qualified |
| Loader planning | LOAD placement and entry, dynamic linkage/TLS blockers | Plans only; no arbitrary Android execution |
| Rebuild | Restricted arithmetic source conversions; portable typed IR, exact output hashes | Built-in trusted fixtures, not arbitrary source conversion |
| Candidate repair | Staged IR candidate, hash and expected-vector checks | No automatic application |
| Engine | Rust compilation and native synthetic ARM64 comparison; SVC trap/resume | Exact hosted job steps; not a full Android ABI or physical device test |
| Host capability | OS/ISA/Python and tool PATH observations; Rosetta explicitly checked | Presence is not tool execution or device qualification |
| Legacy recovery | Reviewed 51 older Rust paths, now 6 selectively advanced and 45 deferred | Retain older lineage, no wholesale merge |

## Exact parent run outcomes

[General CI](https://github.com/HenricHuntsman/DragonSilicon/actions/runs/53267167908)
failed. Linux and Windows Rust Clippy/test jobs passed; Linux portable input
job passed; Windows portable input job failed one of 20 checks and had one
host-dependent skip. Format failed on one multiline Rust assertion. Both
macOS jobs were cancelled, not passed. The Windows failing test
expected one valid fixture, one non-ELF file and one broken ELF; it received
two file errors and one non-ELF. The original assertion did not print
the specific file error. Thus the exact Windows cause is not yet established.

[Dedicated lab run](https://github.com/HenricHuntsman/DragonSilicon/actions/runs/53267167894)
completed successfully. All job steps passed, including Python inspection and
conversion tests, LLVM/QEMU setup, typed portable IR native/cross rebuilds,
Rust development engine build, native arithmetic comparison with QEMU,
source rebuilds, SVC trap/resume and engine/compiler/loader/CLI regressions.
These observations describe the parent, not Fix01.

## Correction candidate

- Apply the exact rustfmt assertion layout recorded in the failed format job.
- Separate the Windows cross-API identity check (nonzero matching file index,
  device, size and regular file type) from full before/after metadata checks
  within each API. POSIX still requires full cross-API equality. Missing or
  mismatching identity is refused: no fallback based solely on size or name.
  Rewind explicitly before the ELF reader and show scanner error details.
  This addresses a possible Windows metadata representation mismatch while
  retaining the core identity gate; Windows hosted rerun must confirm.
- Add three portable regressions for metadata representation, missing/mismatched
  identity and diagnostic messages.
- Selectively advance the old `stela-dev/src/input.rs` path by separating the
  bounded JSON wire-format parser from guest-memory allocation. A new portable
  Rust test checks unknown fields, oversized input and the exact 1024-region
  boundary without a guest mapping. The original guest-mapping tests remain
  unchanged and enabled; we do not import the old broad architecture gate.

Fresh local evidence: 163 Python tests passed, 12 trusted synthetic C source
rebuilds and 26 typed-IR native comparisons passed; Python compileall and
diff whitespace checks passed. Rust compiler, rustfmt, QEMU and Windows
are unavailable locally. Updated Rust parser and Windows correction are
candidates until independently built/tested; the hosted runs on the new
commit must not be conflated with these local checks.

## Remaining work

45 legacy Rust paths remain deferred in the reconciliation CSV. Clock
counter semantics, native-only x86 versus compile-only scalable paths,
checked-memory capability admission, real Bionic/TLS, Binder/HAL and
Android system boot need their own validation. No image, device, runtime
settings or firmware were modified. Keep native, modeled, simulated and
inspected-only results separate.
