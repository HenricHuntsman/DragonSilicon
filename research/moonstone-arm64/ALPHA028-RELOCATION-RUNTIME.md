# DragonSilicon Alpha028 — Relocation and runtime qualification lane

Exact base Alpha027 PR #20: `c721a24cbc97ca10c1d11cbd66b593078eb33657`.
This is an original bounded research increment, not a complete macOS runtime,
full binary linker or Rosetta replacement.

## Implemented

- `moonstone_macho_reloc.py` uses the Alpha027 universal selector and resolves
  external PC-relative length-4 ARM64_RELOC_BRANCH26 for a zero-addend B
  instruction targeting a nonweak defined symbol inside the same text section.
  Only forward aligned targets, bounded nonoverlapping metadata and the
  checked Alpha025 integer leaf lifter are accepted. BL, paired addends,
  external undefined symbols, PAGE/GOT/TLS relocations and arm64e reject.
  The original file is unchanged. Receipts distinguish original and patched
  text hashes and each relocation site. No arbitrary execution.
- `moonstone_alpha028_qualify.py` qualifies a fixed original synthetic and
  actual LLVM-generated Mach-O relocation object with DragonBridge and native
  Linux C. Optional `--osxcross-cc` generates the same fixed assembly object
  using a user-installed OSXCross target compiler. This path is not tested
  here because OSXCross and an SDK are not installed; no SDK is fetched.
- `moonstone_dynarmic_probe.cpp` implements a fixed original branch probe
  using the exact x86sim/dynarmic A64 API. It permits only four fixed guest
  instructions, no fastmem/page table/host address mapping, denies data
  accesses, syscalls, exceptions and interpreter fallbacks, and bounds steps.
  Four exact pinned interface headers were fetched to scratch and their Git
  blobs verified; actual C++20 compile-only with warnings-as-errors passed.
  No Dynarmic library or CMake is installed in this environment; no link or JIT
  execution result. The explicit CMake recipe is unexecuted here.
- `ALPHA028-EXTERNAL-SOURCES.md` records 40 verified public source references
  including x86Sim, Dynarmic, Qiling, LLVM, QEMU and the user-supplied OSXCross.
  No external runtime source was vendored. Darling/x86Sim runtime boundary
  remains a separate future integration, not a claimed working process launch.

## Verified local evidence (Linux x86-64)

- 43 prior Python source blobs matched exact GitHub Alpha027.
- Whole research unittest discovery: 238 passed, 0 failed, 0 skipped (six new).
- Inherited FAT64 qualification rerun: 64/64 native O0/O2 and 32/32 DragonBridge.
- New relocation qualification: two sources (original synthetic object and
  genuine LLVM19 AArch64 Apple Mach-O assembly object). 16/16 native O0/O2
  and 8/8 independent DragonBridge reference runs. Source SHA-256 of real
  object: ebaf037451edf0c59e73cadafa15b142a1b68df2b29210d38430a76cdee4c825.
- Dynarmic compile-only: 1 pass, no link/run.
- No OSXCross execution, Darling process launch, x86Sim launch, QEMU or Rust
  engine execution in this environment. No native Mac/Fedora/Deck hardware run.

## Run the checks

From the repository root:

    python3 -m unittest discover -s research/moonstone-arm64 -v
    python3 research/moonstone-arm64/moonstone_macho_reloc.py input.o --args 1 --out /tmp/alpha028-convert-fresh
    python3 research/moonstone-arm64/moonstone_alpha028_qualify.py --dragonbridge /absolute/path/to/verified/dragonbridge --llvm-library /absolute/path/to/libLLVM.so --out /tmp/alpha028-qualify-fresh

For the optional OSXCross fixture, use the same qualification command and
provide `--osxcross-cc /absolute/path/to/arm64-apple-darwinXX-clang` from your
own installed toolchain. It produces Mach-O, not Linux code; the Alpha028
lifter generates Linux-native C separately. The recommended upstream LLVM
flavor and authorized/open SDK setup are documented at
https://github.com/tpoechtrager/osxcross/blob/master/docs/building/osxcross.md .
No automatic SDK installation.

Optional standalone Dynarmic oracle: use a clean local checkout of
https://github.com/x86sim/dynarmic at
`ffe5789fc4df0f99aa30ab2f302faf3a2a72605b` including pinned submodules.
Do not run unreviewed dependency build scripts; the following is an explicit
opt-in build and has not been exercised in this environment:

    cmake -S research/moonstone-arm64/dynarmic-qualification -B /tmp/alpha028-dynarmic-fresh -DDYNARMIC_SOURCE=/absolute/path/to/dynarmic
    cmake --build /tmp/alpha028-dynarmic-fresh --parallel 1
    ctest --test-dir /tmp/alpha028-dynarmic-fresh --output-on-failure

The probe is a standalone executable, not linked into DragonSilicon itself.
Keep x86Sim and Darling in separate checkouts because of per-component
licensing and platform-specific runtime requirements.

## Remaining gates

Mach-O BL/call and paired relocations, PAGE21/PAGEOFF12, GOT/TLS, data,
undefined symbols, dyld binding/chained fixups, full register/FP/SIMD/flags/loop
coverage, arm64e pointer authentication, Darwin guest syscalls, frameworks,
actual x86Sim/Darling execution and physical Mac/Linux/Deck qualification.
Original 23 GB Mac archive is separate and still unrecovered.
No main merge.
