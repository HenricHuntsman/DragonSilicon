# DragonSilicon Alpha025 — cross-engine qualification (2027-01-02)

Source parent: Moonstone Alpha012, exact Git commit a43a11476845ec2d552e7f1811edb0f9dc2b8522 (PR #17). This is a development branch of the hosted Stela-named crate lineage, not a byte-for-byte merge of the separate reconstructed Alpha024 renamed workspace. The original December Mac/Deck 23 GB inventory remains outstanding.

## Public reference audit (documentation, not imported code)

| Project / source | Documented concept | Local Alpha025 outcome / remaining gate |
|---|---|---|
| https://github.com/kromych/stela | upstream AArch64 translation, cache, hardware layer | preserve attribution; native Rust path separate from portable fixture lifter; full OS boot not tested |
| https://github.com/gbfdhenr/Arm2x86 | claimed A32/A64/Thumb, JIT/AOT, ELF/JNI, caching | compare claims only; no independently verified build or speed; A32, JNI, SMC and cache parity open |
| https://github.com/yuzu-revived/dynarmic | ARM recompiler and bring-your-own memory callbacks | independent future core comparison; atomics, exception and memory model coverage open |
| https://github.com/qemu/qemu | CPU/system emulation | existing oracle wrapper retained; actual QEMU unavailable locally |
| https://github.com/unicorn-engine/unicorn | instrumented multi-ISA CPU execution | future independent state/exception fixtures; not installed/run |
| https://github.com/zhkl0228/unidbg | native library and JNI emulation | future Android JNI/ELF acceptance; no application emulation here |
| https://github.com/goffioul/ax86-nb-qemu | Android-x86 native bridge prototype | native bridge interface integration remains open |
| https://github.com/revng/revng | architecture-neutral IR and analysis | portable checked integer IR already exists; general CFG, ABI and lifted calls remain open |
| https://github.com/microsoft/llvm-mctoll | x86-64 and ARM32 ELF lifting | reference for static lifting; not evidence of AArch64 support |
| https://github.com/FEX-Emu/FEX | x86 guests on ARM64 (opposite ISA direction) | transferable test ideas, not a replacement translator |
| https://android.googlesource.com/platform/frameworks/libs/binary_translation | public Berberis RISC-V to x86-64 | Android interface patterns only, not ARM translator parity |
| https://support.arm.com/documentation/ddi0487/md/-Part-C-The-AArch64-Instruction-Set/-Chapter-C6-A64-Base-Instruction-Descriptions/-C6-2-Alphabetical-list-of-A64-base-instructions/-C6-2-487-UBFM | ISA semantics for 64-bit bitfield moves | original bounded lowering, independent bitwise oracle |

No external source copied or executed. Project feature claims are README-level observations, not independent benchmarks or a licence clearance. Before importing any dependency, pin an exact revision, inspect licence and attribution obligations, review source, and qualify on trusted fixed fixtures.

## Implemented

* Exact 64-bit MOVK with previous-register read and halfword preservation.
* 64-bit UBFM semantics for all 4,096 immr/imms combinations, including immediate LSL/LSR and extraction/insertion aliases.
* LSLV/LSRV (64-bit, modulo-64 shift count); TBZ/TBNZ forward-only, bit 0–63; exact NOP.
* Fixed register subset x0–x6; scratch r7 reserved. No uninitialized operands, backward branch, out-of-range target, branch bypassing stack restore, unsupported 32-bit variants, other HINTs (including BTI), or operation budget bypass. No flag/CPSR, signed arithmetic shifts, XZR/SP expansion, indirect control flow, TLS, SIMD or privileged guest operations added.
* Acyclic validated portable C remains distinct from actual native Rust JIT/AOT. Code generation is not qualification; only built-in synthetic fixture runs execute generated code.

## Fresh local evidence (Debian Linux x86-64, Python 3.12, GCC)

* 40 exact parent research files materialized from GitHub and verified against Git blob IDs.
* 201/201 baseline unit tests; 213/213 updated tests (12 new tests, including all 4096 UBFM immediate combinations, 20 MOVK combinations, 260 variable shift comparisons, 256 bit-branch cases).
* 62/62 actual native x86-64 C rebuild/execution comparisons (31 fixtures at O0/O2); QEMU not installed or run.
* Three real versioned x86-64 ELF DSO pairs (SysV, GNU and both hashes, RELRO); 3 modeled relocations each, 9 total; no Android dynamic loading.
* Python compileall succeeds. Rust, QEMU user/system, Apple-native Rosetta, D8/ART, real input binaries and physical Deck test unavailable; no skipped result promoted to pass. Existing PR stack and ignored-test gates unchanged.

## Acceptance queue

1. Run the existing hosted workflow against this exact head (QEMU oracle on all fixtures, native Rust regressions and existing suites).
2. Compare broader instruction semantics: NZCV/conditional branches, W-register zero extension, signed shifts, register 31 distinctions, MRS/MSR TLS, barriers, atomics/exclusives, vector/FP/NEON and exceptions.
3. Add independent ELF version/TLS/IFUNC/loader and AAPCS64 call-frame fixtures, then JNI/Bionic/Binder and ART runtime qualification.
4. Recover original December inventory, reconcile separately renamed Alpha024 source against hosted branch; never replace newer code with old snapshots. Fedora PC, Steam Deck, native Apple Silicon and confirmed Rosetta runs remain separate.
5. Obtain authorized compatible Moonstone images, perform diskless/isolated boot qualification and collect real serial/userspace evidence. No production deployment or full OS boot claim.

Run from repository root:
```sh
cd research/moonstone-arm64
python3 -m unittest discover -v
D=$(mktemp -d)
python3 moonstone_binary_ir.py qualify --out "$D/lift" --cc gcc
# only with installed trusted emulator:
python3 moonstone_binary_ir.py qualify --out "$D/qemu" --cc gcc --qemu qemu-aarch64
```
