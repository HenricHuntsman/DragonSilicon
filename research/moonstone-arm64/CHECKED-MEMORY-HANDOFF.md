# Moonstone Alpha009 — checked-native memory/service handoff qualification

Alpha008's hosted Moonstone qualification and extended Rust regressions passed
(run 53233131157). Linux and Windows CI passed; the macOS job was cancelled
(run 53233131103), not qualified.

Alpha009 adds a narrowly scoped test bridge to the **existing**
`CheckedMemoryBlock` and typed process permission. No arbitrary ELF loader,
general-purpose guest runner, new native memory engine, or Android
compatibility is introduced.

Three fixed fixtures exercise native ARM64-to-x86-64 ADR, store, load and
branch dispatch through checked memory. The bridge stops immediately before an
SVC, reads one byte using the same memory domain for its modeled write service,
returns the service result in X0, and resumes at the next fixed instruction.
The native Rust test checks:

- Valid stdout descriptor and guest buffer: byte A, return 1, exit 66.
- Invalid descriptor with valid guest buffer: EBADF, exit 56.
- Valid descriptor with unmapped guest buffer: EFAULT, exit 51.
- Native permission/translation faults stop before service, preserve the
  fault PC and retain only the already retired store.
- Direct SVC compilation remains refused by the checked GPR memory profile.

A Python comparator independently constructs the exact position-relative
ARM64 ELF with separate RX and RW segments, checks source/native block
identities and handoff PCs from the native test log, exercises the existing
Python Process reference syscall service with explicitly modeled registers,
and compares real QEMU Linux exit codes and stdout. The log and JSON receipt
are synthetic qualification evidence only. This does **not** claim that the
checked-memory profile itself executes SVC; the Alpha007 raw trusted
arithmetic trap qualification remains separate.

On a supported x86-64 Linux host with the pinned Rust toolchain, LLVM and
qemu-aarch64 already installed:

```bash
set -euo pipefail
LAB=$(mktemp -d "${TMPDIR:-/tmp}/moonstone-checked-XXXXXXXX")
python3 -m unittest discover -s research/moonstone-arm64 -v
cargo test --locked -p stela-engine --lib moonstone_checked_memory_ -- --nocapture \
  2>&1 | tee "$LAB/native.log"
python3 research/moonstone-arm64/moonstone_checked.py \
  --native-log "$LAB/native.log" --out "$LAB/qualification"
```

The receipt parser requires all three distinct cases and fails on wrong
digests, memory values, PC settlement, return values or output. Offline
Python tests use artificial receipts, never claim native execution, and
cannot replace Rust/QEMU verification. Native checked-memory tests are only
compiled under the engine's existing x86-64 Linux/macOS test configuration;
Windows and ARM64 macOS are not native checked-memory qualification targets.

Remaining: an actual bounded ELF-to-checked-native process owner validating
instruction fetch and memory maps, real dynamic linker and Android TLS,
descriptor/signal/thread services, cross-architecture ABI and real target VM.
