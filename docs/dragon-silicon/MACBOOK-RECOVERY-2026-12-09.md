# MacBook research recovery — 9 December 2026

Reviewed reconstruction from the supplied development session and subsequent terminal storage measurements. This is not a byte-for-byte backup of the MacBook, nor evidence that every local file has been transferred.

## Confirmed local recovery artifacts

| Path relative to ~/DragonHub/Recovered-Artifacts | Evidence | Action |
|---|---|---|
| RECOVERY-INVENTORY.md | creation and printed contents | Reviewed findings consolidated here |
| research/STELA-ARCHITECTURE.md | creation and printed contents | Reviewed architecture summary below |
| config/rust-toolchain.toml | copy command returned no output | Original tracked repository file already available; compare before uploading |
| MISSING-COMPONENTS-AUDIT.md | creation and printed contents | Reviewed findings preserved in OverSeen 001–003 |

The inventory lists research/IPSW-HANDLING.md, research/TOOLCHAIN-STATUS.md, test-results/stela-formats-test-output.txt, test-results/stela-loader-test-output.txt and source-analysis/KEY-ENTRY-POINTS.md as intended staging files. The supplied record does not establish that these files exist. Inspect the actual directory before declaring recovery complete.

## Recovered architecture findings

The inherited Stela code separates native host tools from a freestanding x86_64-unknown-uefi application. Research entry points include:

- stela-formats: disk and boot bundle formats, including payload/pieces.rs for piece-based archive reading.
- stela-cli/src/restore.rs and restore/remote.rs: catalog discovery and ranged archive reading.
- stela-cli/src/boot.rs: restore_inputs_in() for preparation of boot inputs.
- stela-loader: Mach-O loading, restore image parsing and boot bundle preparation.
- stela-compiler and stela-engine: instruction translation and execution; examine AArch64 fixtures, register/memory state, traps and pointer authentication for a future independent DragonBridge comparison.
- stela-soc and stela-soc-data: modeled hardware and device data.
- stela-driver-gpu: inherited Metal AIR to Mesa NIR graphics path.
- xtask: boot, distribution and GPU dependency orchestration; FAT32 file writer and synthetic QEMU workflow identified.

These are source-inspection observations; no new compatibility or execution coverage is inferred. The native session reported Rust 1.99.1, Apple clang 21, Python 3.9.6 and Blacktop ipsw 3.1.760. Python 3.10+ and full LLVM tooling remain to be checked. Installer catalog listing was observed; a complete restore download and extraction were not.

## Latest build and storage observations

- 115 format and 368 loader tests reported passing, 10 ignored. Compiler and engine default-feature native libraries and native CLI built; lib-test compilation reported 48 and 31 diagnostics respectively.
- UEFI build timed out, then reported a Linux patch-consistency gate. See [OverSeen 003](OVERSEEN-003.md). No EFI or complete GPT USB image verified.
- Terminal history writes failed with no space left on device. The subsequent du outputs showed target 8.0G, third_party/linux 6.5G, third_party/llvm 2.5G, Rust toolchains 2.3G, Cargo 404M, and Recovered-Artifacts 36K. These are rounded measurements, not independent filesystem capacity or guaranteed reclaimable space. Mesa and XNU directory measurements were 4K each, so the previous initialized-checkout observation needs rechecking.
- No successful df command was captured in that terminal excerpt. Exact available capacity remains to be measured.

## Rescue procedure

Stop compilation/download processes that belong to this research. Do not reset, force checkout, clean or delete before reviewing the remaining local source, especially submodule changes and untracked files. Avoid further disk writes on the full MacBook; use external storage for a private backup if available.

Read-only inventory:

```sh
df -h /
cd "$HOME/DragonHub/Stela" || exit 1
git --no-optional-locks status --short
git submodule status
git diff --stat
git diff --cached --stat
find "$HOME/DragonHub/Recovered-Artifacts" -type f -print
for name in linux llvm mesa xnu libdrm; do
  printf '\n=== %s ===\n' "$name"
  git -C "third_party/$name" --no-optional-locks status --short
  git -C "third_party/$name" diff --stat
  git -C "third_party/$name" diff --cached --stat
done
```

Review full independent source diffs locally. Preserve staged/unstaged changes, local commits, and untracked files on separate storage before cleanup. Existing repository history and third-party sources do not need re-uploading. Use the reviewed [publisher](dragonhub_publish.py) only after free space, clean branch and canonical remote have been verified, and manually approve individual sanitized files. Its checks are not a guarantee that all secrets are detected. Do not commit raw Kilo/OpenCode logs, session databases, credentials, machine IDs, proprietary Apple binaries, or generated target trees. Raw session backups belong in protected private storage, not GitHub.

The recovery record is now preserved remotely; the actual MacBook filesystem and unpushed changes must still be inspected locally. No cleanup was performed by this report.
