# Alpha029 — selective recovery of historical compatibility

Stacked on Alpha028 (4ab6adade998225aa047fa46465d8c9c03da7b60). Historical source: 63a1ebd886592f02a8a87ce30dfcf57453da8528. All 46 existing Python source blobs matched the base before changes.

## Restored
- Shared strict ELF identity decoding and portable checked regular-file reads, including descriptor/path replacement detection, bounded scan accounting and exact hashing.
- Conversion, loading, inventory and receipt byte identity; retained Alpha028 PortIR nop support.
- Alpha009 host receipt and Alpha010 legacy register (45 historical records; not a claim that 45 current paths match).
- Three recovered Rust test files plus five test-only floating point changes: preserve native strictness, separate observed Rosetta effective MXCSR and verify restore. No production Rust changes. Rust toolchain missing locally; tests require native qualification, including standard feature configuration and non-x86 refusal.

## Evidence
Initial recovered suite: 268 tests, 3 failures and 13 errors. After selective restoration: 268/268 passed, zero skipped. Native fixed arithmetic and relocation fixtures: 80/80 native x86-64 results, 40/40 DragonBridge comparisons. LLVM-generated ARM64 object included; no arbitrary guest execution. All original Alpha028 fixtures passed. See ALPHA029-EVIDENCE.json.

## Remaining
The December 22–23 branch (421128eae5640a8cff9700b702da012fd9e61b72) contains 21 historical Python recovery scripts; retain that immutable source reference rather than execute machine-specific scripts or duplicate them blindly. The full deep audit identified 57 differing paths and 28 absent same-name paths overall, with overlapping branch candidates. This change is selective, not a wholesale merge. Remaining Rust differences need code review and real Cargo tests; submodule gitlinks for Linux/Mesa/LLVM/libdrm/XNU still need resolution. Darling external emulator, OSXCross SDK/toolchain, Dynarmic JIT, Rosetta, Fedora/Steam Deck hardware, full Moonstone or DragonForge boot remain unqualified. No proprietary SDK or guest images obtained.

Run from repo root:
```sh
cd research/moonstone-arm64
python3 -m unittest discover -v
python3 moonstone_host.py
```
Use the repository's pinned Rust toolchain on an authorized host, with one job, for compiler and engine tests. No test is treated as native merely because it compiles.
