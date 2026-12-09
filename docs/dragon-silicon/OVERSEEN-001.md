# OverSeen 001 — portable boot and dependency audit

Date: 2026-12-09, 13:25 AEDT development session. OverSeen is an audit name, not an implemented automated scanner.

## Observed tests

The local ARM64 macOS session repeated the loader library tests: 368 passed, 0 failed, 10 ignored, 0.53 s. Together with the previously reported 115 format tests, the unique reported pass total remains 483. Compiler and engine lib-test compilation remain blocked on the reference host (48 and 31 diagnostics respectively in earlier summaries). No new translator execution result is claimed. Exact test revision and independently captured Cargo exit status remain outstanding.

## Ignored loader reference-data tests

The test runner printed these oracle prerequisites. Their contents and acquisition requirements need source inspection before execution. Keep original firmware and private reference data local.

| Test area | Oracle environment variable(s) |
|---|---|
| J314s assigned DT | STELA_TEST_ASSIGNED_DT |
| J473 CPU DT | STELA_TEST_CPU_DT_DIR |
| iBoot carveouts | STELA_TEST_IBOOT_DIR |
| T6000 heap policy | STELA_TEST_J314S_IBOOT |
| T6000 tuning | STELA_COPROCESSOR_FIXTURE_DIR, STELA_COPROCESSOR_IBOOT_FIXTURE |
| T6000 restore firmware | STELA_COPROCESSOR_FIXTURE_DIR |
| T6000 direct memory | STELA_T6000_MCC_DEVICE_TREE |
| J314s display graph | STELA_TEST_DART_DT |
| M4 iMac unused SPMI | STELA_TEST_LOADER_DT_DIR |
| Wireless provisioning | STELA_WIRELESS_PROVISIONING_EVIDENCE |

Do not run all ignored tests blindly or fabricate oracle files.

## Existing build and image infrastructure

- crates/stela-boot/Cargo.toml: separate freestanding x86_64-unknown-uefi workspace. The native debug CLI is not this boot application.
- xtask/src/dist.rs: preflight, pinned GPU source fetch, release boot build and deployment to stela-dist.efi; STELA_EFI supplies that image to the release stela-cli build. This full path has not been executed in the supplied session.
- xtask/src/boot.rs: existing QEMU/edk2 test path, including synthetic kernel and synthetic restore-payload tests. No QEMU run was supplied.
- xtask/src/boot/fat32.rs: writes a directory tree directly into a FAT32 volume file, without a partition table. Uses File::create; select a new output path to avoid truncating an existing file.
- crates/stela-cli/src/setup/format.rs: GPT formatting code with 200 MiB ESP and 1 MiB alignment. The macOS physical-stick workflow uses diskutil. A complete regular-file GPT installer interface has not been demonstrated.
- crates/stela-cli/src/efi.rs: removable-media path EFI/BOOT/BOOTX64.EFI, EFI/stela/stela.cfg, optional source.bin and boot.log. The lower-level EFI installer can use an ESP directory; this is not evidence that the physical-stick CLI accepts arbitrary files.
- crates/stela-loader/src/mount_interface.rs: marker and versioned compatibility contract; options revision 13 in the inspected source. Match the installer and EFI revisions.
- Setup pins the model to Mac14,3 (M2 Mac mini); the reference MacBook is not the modeled target.
- GPU features and full Linux/Mesa linkage are separate from successful native default-feature library builds. Preserve third-party licensing.

## Dependency and deliverable status

| Item | Status |
|---|---|
| Pinned Rust and target installation | Reported present |
| Native formats, loader and debug CLI | Prior build/test evidence |
| Python >=3.10 and complete LLVM toolchain | Not fully verified |
| Linux, Mesa, LLVM, libdrm and XNU submodules | Last inventory uninitialized; recheck |
| Reference-data oracles | Identified; availability unverified |
| Full UEFI distribution build | Not demonstrated |
| FAT32 file writer | Existing source, not run in this session |
| Complete GPT USB image | Not demonstrated |
| Real restore IPSW and boot bundle | Not acquired/verified in supplied session |
| QEMU synthetic boot and AMD hardware boot | Not demonstrated |

## Next verification gates

1. Record Git revision, working tree, storage, host and compiler version; inspect existing xtask help and preflight implementation.
2. Capture full compiler/engine diagnostics; compare with native x86-64 tests without dropping coverage.
3. Inspect and test the FAT32 writer on a new temporary directory containing only synthetic files; verify bytes and hashes.
4. Build the matching x86-64 EFI application with the documented toolchain and dependencies when storage permits.
5. Run the existing synthetic QEMU boot test in an isolated environment, with no physical drives attached.
6. Verify the installer/EFI interface and archive hashes; only then design a complete file-backed GPT installer, if needed.
7. Keep all Apple payloads local, publish reviewed independent source and redacted evidence only, and reserve physical USB creation for the home desktop.

This report records source inspection, not a completed image or new implementation. No physical disks were modified in the reported audit.
