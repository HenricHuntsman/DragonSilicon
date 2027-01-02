# DragonSilicon Alpha027 — Universal Darwin Engine research

Base: Alpha026 branch head `2f243a65ff9c0c77e762018c592267e162de059c` (PR #19).
Scope is source-to-source isolated ARM64 integer leaf translation, not an OS
loader, Rosetta, or a general Mach-O executable converter.

## New functionality

- `moonstone_universal.py`: validates thin baseline ARM64 or big-endian FAT32/
  FAT64 containers, every slice extent/alignment/header, and rejects overlap,
  duplicate architecture, malformed header, nonzero reserved field and absent
  baseline arm64. It selects only ARM64 subtype 0. It accepts thin 64-bit
  ARM64/x86-64 slices only; no FAT_CIGAM, archives, arm64e execution, or full
  loader support. The selected object flows through Alpha026's checked
  relocation-free text extractor and Alpha025's bounded integer lifter.
  Source, slice and text SHA-256 and absolute offset are recorded.
- `moonstone_dragonbridge_build.py`: compiles an explicit local copy of
  DragonBridge's five source files only if their Git blob hashes match the
  pinned source commit. It copies the checked bytes into a fresh build directory,
  with build log and binary digest. No automatic download or installation.
- `moonstone_dragonbridge.py`: independently executes only fixed original
  ARM64 fixtures wrapped in a Linux ELF oracle under DragonBridge; compares
  exact 64-bit stdout and process exit with portable IR and native C at O0/O2.
  The subject is a universal Mach-O object containing these same code bytes.
  This is an external-process qualification integration, not a full
  DragonBridge engine merge and not Darwin syscall execution.

The five LLVM references added to Alpha026 are retained, not compiled or linked.
No third-party source is copied into the new implementation. DragonBridge is
the user's separate repository; its local source is not redistributed here.

## Qualification on Linux x86-64

- All 38 pre-existing Python sources exactly matched GitHub Alpha026 blobs.
- Whole research unittest discovery: 232 passed, 0 failed, 0 skipped, including
  13 new tests for universal selection and exact-source build guards.
- DragonBridge commit `e5597cd39a972de6b49e0e146f4c74ecf5433f0c`: five source
  hashes verified, C++17 build exit 0 (one existing signedness warning).
- 32 fixed ARM64 synthetic fixtures in FAT64 containers, 32/32 DragonBridge
  oracle results, 64/64 matching Linux x86-64 native C runs (O0 and O2).
- Earlier real Studio universal binary: correctly selected the exact 536-byte
  ARM64 slice from offset 4096. Full conversion rejected it because its
  instructions address registers outside the current bounded leaf lifter.
- Repacked two earlier LLVM-generated objects (ARM64 original add fixture and
  x86-64 nonexecuted slice): 8/8 native C runs, 4/4 DragonBridge oracle results.
  Container SHA-256
  `aa372996e69681ab7b914c9288fae1ad8db683224b1a15c173827f532b3ccf8c`.
  Neither original object nor generated binaries are redistributed.

## Reproduce

From the DragonSilicon repository root on Linux:

    python3 -m unittest discover -s research/moonstone-arm64 -v

With your separate DragonBridge checkout at the pinned commit above:

    python3 research/moonstone-arm64/moonstone_dragonbridge_build.py --source /path/to/DragonBridge --out /tmp/db-alpha027-fresh
    python3 research/moonstone-arm64/moonstone_dragonbridge.py --dragonbridge /tmp/db-alpha027-fresh/dragonbridge --out /tmp/alpha027-qualify-fresh
    python3 research/moonstone-arm64/moonstone_universal.py input.o --args 2 --out /tmp/alpha027-convert-fresh

Choose unused output directories. The last command generates portable C only;
it never runs arbitrary input or output. DragonBridge qualification requires
a trusted explicitly selected binary; use the hash-pinned build helper above.

## Open gaps

Mach-O relocations and symbols, dyld binding/rebasing/chained fixups, complete
Darwin ABI and frameworks, floating-point/SIMD, general calls and arbitrary
registers, flags and loops in the Alpha025 leaf path, pointer authentication,
guest process startup and Apple OS boot. The separate Studio Alpha021
experimental broader translator is not silently treated as Alpha027's checked
lifter. Linux-guest syscall testing is not Darwin-guest syscall testing.
QEMU and Rust full engine not present in the local execution environment;
hosted CI, physical Fedora PC, Steam Deck and Apple Mac remain separate gates.
No merge to main.
