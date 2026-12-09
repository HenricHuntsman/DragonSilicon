# DragonSilicon Alpha 002 — research snapshot

Date: 2026-12-09

This is a historical snapshot of the recovered Stela fork, now named DragonSilicon. For subsequent toolchain and test evidence, see [Alpha 003](https://github.com/HenricHuntsman/DragonSilicon/pull/2).

Status: documentation and research recovery update, not a new tested Stela binary or upstream release. Stela's workspace version remains 0.5.0. Baseline: [`dc33db4`](https://github.com/HenricHuntsman/DragonSilicon/commit/dc33db43f057d8563ce976a38afdd35de999ea22).

## Scope

Investigate Apple Silicon ARM64/ARM64e execution on x86-64 using Stela's existing UEFI translation architecture. Linux is a development and diagnostic environment; the UEFI target is distinct from a Linux-hosted userspace emulator. No conversion of macOS into a Linux distribution is implied.

## Recorded local evidence

- A shallow clone recovered the baseline on an ARM64 Apple Silicon reference machine; Git reported a clean working tree.
- The reference scan reported macOS 27.2.1 (26B131), Apple clang 21, Rust/Cargo 1.100.1 and Python 3.9.6. The exact pinned Rust toolchain 1.99.1 and both x86-64 targets were not listed in the subsequent inventory. Python 3.10+ was not located in the checked paths.
- `rust-toolchain.toml` pins `1.99.1`, `x86_64-unknown-linux-musl` and `x86_64-unknown-uefi`.
- `.gitmodules` lists Linux, Mesa, LLVM, libdrm and XNU. Initialisation and build status remain unverified.
- `crates/stela-formats/src/payload/` includes ZIP, GPT and split IPSW reading code. `crates/stela-cli/src/restore.rs` describes discovery of signed macOS IPSWs and downloads from Apple; source references byte-range access for selected boot inputs. The remote reader has not been exercised in this session.
- Full restore image acquisition was deferred due to insufficient local storage. Blacktop IPSW installation attempts did not succeed; it is optional for initial source investigation.

## Reproduction and next checks

From this fork's checkout, without root or disk writes:

```sh
 git rev-parse HEAD
 git status --short
 git submodule status
 rustup show
 python3 --version
 git grep -n -E 'restore_inputs_in|FirmwareURL|RemoteArchive' -- crates
```

After provisioning the pinned toolchain, Python 3.10+, and adequate build storage, attempt the scoped format tests:

```sh
cargo test --locked -p stela-formats --lib
```

Record the actual target, commands, exit code, test counts and errors. Inspect native translator fixtures before choosing further tests. On an x86-64 Linux research host, compare synthetic ARM64 instructions against a known reference and DragonBridge where feasible. Build the UEFI target separately; do not assume a successful Linux build proves macOS bootability.

## Release gates

- [x] Recover baseline source and inventory development environment.
- [x] Identify restore parser and downloader source paths.
- [ ] Provision pinned toolchain and validate format tests.
- [ ] Acquire and verify a compatible Apple restore archive on suitable storage.
- [ ] Validate extraction and instruction translation with reproducible tests.
- [ ] Build and test the x86-64 UEFI target in an isolated environment.
- [ ] Record actual macOS boot evidence before claiming support.

Do not repartition or erase physical disks during initial research. Keep original Apple archives and proprietary binaries local; do not commit them or raw machine identifiers. Preserve upstream attribution, GPL-2.0-or-later licensing and third-party notices. This snapshot does not imply upstream endorsement or alter Stela's original version.
