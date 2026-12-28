# OverSeen 002 — UEFI build checkpoint

9 December 2026, 13:29 AEDT session. Follow-up to [OverSeen 001](OVERSEEN-001.md).

The local session printed a missing-components audit. Its final tool request was `rustup run 1.99.1 cargo xtask boot build 2>&1 | tail -50`. No tool output or exit status follows in the supplied record. Do not infer that the build succeeded, failed or is still running.

## Source-confirmed dependency path

The inspected `xtask/src/boot.rs` Build subcommand calls `gpu::fetch::fetch(false)` and `gpu::build_nvk(default_jobs())` before `build_for_boot`. This is not a lightweight EFI-only build; check available storage before proceeding. The `--release` option additionally deploys a stripped image. The observed Rust target installation alone does not demonstrate buildability.

## Evidence corrections to local audit

- 483 reported native unit test passes (115 formats, 368 loader); 10 loader tests ignored pending their reference data. No additional passes.
- Compiler and engine libraries built; their lib-test compilations reported 48 and 31 errors respectively. Architecture dependence is a supported hypothesis for many diagnostics, not yet an exhaustive cause analysis. The local engine error category table accounts for only 22 of the 31 errors. Do not treat it as a verified complete breakdown.
- FAT32 and GPT layout encoders are source-level evidence of a feasible file-backed image approach, not evidence of an implemented or tested complete image writer. A boot-bundle reader is not a USB image generator.
- Homebrew is not an inherent requirement. Verify actual Python and LLVM tools and availability before installing dependencies. Last observed free storage was 13 GiB; no fresh capacity measurement in this checkpoint.
- QEMU x86-64 emulation can in principle run on an ARM64 host through software translation, provided suitable tooling exists. Native x86-64 tests and actual PC hardware validation remain separate.
- No restore payload, successful EFI output, image checksum or boot trace supplied. No new release or Alpha 004 completion claimed.

## Next evidence to collect

1. Recover the actual build output, including first error, exit status, Git revision and storage; do not run duplicate builds concurrently.
2. If a build succeeds, identify the exact output, verify PE/COFF x86-64 EFI application type, size and SHA-256.
3. Use the existing synthetic QEMU boot workflow with a file-backed image and no physical disks. Consult `cargo xtask boot run --help` for the supported flags.
4. Verify a complete GPT image separately before describing it as a USB installer. Preserve originals, keep Apple data and private logs local.
5. Publish reviewed source and sanitized evidence only.

This is a research checkpoint, not a bootable image or an implemented automated OverSeen scanner.
