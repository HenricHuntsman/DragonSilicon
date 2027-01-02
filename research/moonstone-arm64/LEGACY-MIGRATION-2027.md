# DragonSilicon — legacy compatibility modernization (Alpha009 candidate)

Date: 2 January 2027 AEDT. Base: exact DragonSilicon Alpha008 research head
`2a4d3db5382072befb3b55d45fbdda9a1557276f` (draft PR #11). This is a
forward compatibility candidate, not a release, not an Android image rebuild,
and not a merge of the December recovery branch.

## Changes actually made

- All legacy ELF scanner/partition inventory, reference loader and source reader
  use a shared checked regular-file descriptor path, with native no-follow,
  nonblocking and binary flags when available. Path/descriptor identity and time
  metadata are checked before and after. This is not an adversarial filesystem
  sandbox; parent-directory replacement and filesystem-specific behavior still
  require an isolated environment.
- File-sized reads and streaming hashing are bounded, short or changed inputs
  fail, and inventory rows are committed only after verification.
- One class/architecture/version ELF decoder serves both older and newer
  scanners, distinguishing i386 from x86-64 and refusing incompatible
  machine/class combinations. Legacy scan reports per-file outcomes, bounded
  examples, skipped symlink directories and count limits (including directory
  entries); non-ELF files and unvisited payloads remain unqualified.
- Conversion and typed-IR repair artifacts are written as exact UTF-8 bytes,
  so recorded SHA-256 values correspond to generated files on Windows as well
  as POSIX systems. Only approved local filenames are read; no arbitrary
  source is executed by these inspection/conversion routes.
- Read-only host capability receipt records the reported system/machine,
  Python bit width, explicit Rosetta observation when available, and tool
  PATH presence. It never promotes tool presence to native execution,
  runtime, device or cross-compiler qualification.
- The older Rosetta MXCSR test adjustment is selectively carried forward
  into arithmetic, min/max and FMA native tests using a single test-only
  helper. Native/unknown hosts still require exact requested controls; only
  a confirmed translated macOS process may log and compare its effective
  controls. All paths check restored MXCSR. The two emitted-x86 native
  floating modules are narrowly gated to x86-64 + std; portable floating
  tests are not switched off. This Rust candidate requires hosted compilation
  and test validation (no local Rust toolchain).
- General CI uses the already-proposed pinned action revisions from PR #3
  and adds a three-platform Python compatibility check for the new tests.
  Existing Rust format, Clippy, test, permissions and release jobs are retained;
  no broad tests disabled, no support claim based on scheduled jobs.

## Exact earlier branch reconciliation

The December recovery branch head
`421128eae5640a8cff9700b702da012fd9e61b72` is a preserved source lineage,
not the current Alpha008 engine. Compared 51 changed Rust paths against
Alpha008; both retrieved Git blobs for every path were SHA-1 checked using the
Git blob header + original bytes. The accompanying CSV records the two exact
blob IDs and per-file disposition. Five old Rust paths have selective
candidate updates; 46 remain in review. We did not copy multiple wholesale
`#[cfg(test)]` exclusions, silently replace the non-x86 counter with zero,
or count compile-only scalable execution as native coverage. Historical
checked-memory, SME/SVE and driver changes need actual feature-specific
validation. Existing Alpha008 FP16 changes remain intact. The 67 associated
recovery documentation, logs and tool records remain on their original branch.
Alpha023 branding and its local rebrand archive, Fedora Mesa PR #1 and earlier
Revival PR #2 remain separate; this does not silently rename Cargo packages
or replace original licensing/submodules.

## Fresh evidence and gates

| Check | Observed |
|---|---|
| Exact changed-file Alpha008 baseline | 140/140 Python tests |
| Alpha009 changes | 160/160 Python tests (20 new; no failures/skips on this Linux x86-64 process) |
| Trusted native C/source arithmetic | 12/12 (GCC O0/O2) |
| Typed portable integer IR native C | 26/26 (GCC O0/O2) |
| Python compilation, shell syntax, YAML, diff whitespace | passed |
| Rust format, Rust build/regressions, Mac/Windows portability, native ARM and guest integration at this head | pending hosted or native checks; local Rust/Clang/QEMU not installed |

Historical exact Alpha008 dedicated hosted run 53233131157 passed, including
native synthetic ARM64/QEMU and engine/compiler/loader regression steps.
Separate general CI run 53233131103 has a failed overall conclusion; Linux,
Windows and format jobs succeeded, macOS was cancelled. These are prior
head results, not Alpha009's results. No original image or device write,
install, firmware modification or hardware stress was performed. No
arbitrary ARM64 conversion, Android runtime, Bionic/TLS, Binder, HAL or
complete OS boot claim.

## Run on a trusted development checkout

```sh
python3 research/moonstone-arm64/moonstone_host.py
python3 -m unittest discover -s research/moonstone-arm64 -v
python3 research/moonstone-arm64/moonstone_convert.py qualify --out "$PWD/source-native-evidence"
python3 research/moonstone-arm64/moonstone_portir.py qualify --out "$PWD/portable-native-evidence"
cargo fmt --all -- --check
cargo test --locked --no-fail-fast -p stela-dev -p stela-compiler -p stela-engine -p stela-loader
```

Only the built-in arithmetic fixtures are compiled/executed by qualification.
Use fresh output directories. Record OS, process ISA, Rosetta state, exact
commit, toolchain, actual test summaries and any omitted or unsupported paths.

## Follow-on checkpoint

See [Alpha009 Fix01 qualification and component review](ALPHA009-FIX01-REVIEW.md) for
observed hosted results, corrective changes and the sixth selectively advanced
legacy Rust path. The original counts above describe Alpha009 before Fix01.
