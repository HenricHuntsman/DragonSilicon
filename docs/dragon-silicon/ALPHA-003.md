# DragonSilicon Alpha 003 — validation candidate

Date: 2026-12-09. Stela baseline remains 0.5.0.

## New evidence since Alpha 002

- Rust 1.99.1 installed on the ARM64 macOS reference host.
- Both x86_64-unknown-linux-musl and x86_64-unknown-uefi Rust targets were verified with the pinned toolchain.
- Blacktop IPSW 3.1.760 executed its version and help commands from a user-local installation. Package checksum verification is still pending.
- All five external Git submodules (Linux, Mesa, LLVM, libdrm and XNU) were reported uninitialised.
- The existing remote reader has a synthetic byte-range test in stela-cli/src/restore/remote.rs. Its presence is not evidence of a passing test.
- Python 3.10+ and sufficient storage for a full restore-image workflow remain outstanding.

## Native library test evidence — 2026-12-09

The local Apple Silicon research session reports the following Rust 1.99.1 Cargo unit test summaries. Repeated copies of the same session output are counted only once.

| Suite | Passed | Failed | Ignored | Test execution time |
|---|---:|---:|---:|---:|
| stela-formats | 115 | 0 | 0 | 10.05 s |
| stela-loader | 368 | 0 | 10 | 1.47 s |
| Total | 483 | 0 | 10 | — |

Commands for reproduction (from the repository root):

```sh
rustup run 1.99.1 cargo test --locked -p stela-formats --lib
rustup run 1.99.1 cargo test --locked -p stela-loader --lib
```

Observed coverage includes GPT, ZIP/ZIP64, split IPSW pieces, corruption rejection, boot manifests, Mach-O/plugin handling, recovery selection, NVRAM and host firmware metadata. These are inherited unit tests, not new translator changes. The source session used `tail` pipelines and did not independently record Cargo's process exit code or a fresh commit hash alongside the results. The last explicitly identified local checkout was dc33db4; exact test revision should be captured on the next run. These are native host tests, not an x86-64 UEFI boot result. Ten ignored tests remain outside the executed coverage.

The compiler and engine test-fixture paths have also been inventoried; no passing compiler/engine execution results were supplied. The new fork validation helper itself remains untested on the MacBook.

## New fork contribution

The [verification helper](verify-formats.sh) records the repository revision, working-tree status count, free storage, submodule state, pinned compiler details, installed targets and optional tooling. By default it does not build or install anything.

From the repository root:

```sh
bash docs/dragon-silicon/verify-formats.sh
```

When adequate storage is available:

```sh
bash docs/dragon-silicon/verify-formats.sh --run
```

The second command attempts the locked stela-formats library tests explicitly on the compiler's native host target. Cargo may fetch dependencies and write build outputs. The 5 GiB workspace floor is only a precaution, not a guarantee of sufficient storage (especially if Cargo caches or target output are elsewhere). This helper is a validation candidate; it has not yet been executed on the MacBook or the AMD desktop.

Record compiler output, test counts and exit code locally. Review and redact logs before publishing. Do not initialise all submodules or download the full IPSW on a space-constrained machine. No administrator privileges or physical-disk changes are required for this helper.

## Release gates

- [x] Pinned Rust and two x86-64 targets installed.
- [x] IPSW command-line utility operational.
- [x] Add reproducible native format-test helper.
- [x] Record native format and loader library pass summaries.
- [ ] Execute fork helper and capture exact test revision and process exit codes.
- [ ] Verify remote extraction with bounded inputs.
- [ ] Compare ARM64 instruction semantics against independent references.
- [ ] Verify x86-64 UEFI build and boot evidence.

No new translator fixes or bootable binaries are claimed. Preserve upstream attribution and licensing; no proprietary Apple payloads or private machine identifiers belong in the repository.
