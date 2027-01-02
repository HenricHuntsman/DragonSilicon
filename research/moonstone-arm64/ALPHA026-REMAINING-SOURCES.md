# Alpha026 — Remaining component source inventory (2027-01-02)

Discovery follow-up to PR #19. This identifies candidate public implementations for the remaining gaps, not an assertion that the DragonSilicon features work. A file was counted as located only when GitHub returned its blob ID and content/header. Branch links are mutable; recorded Git blob IDs identify observed bytes, not pinned project commits. No Apple proprietary binaries, game content, or private backup files were sourced. Five complete LLVM files are stored unchanged as a separately licensed reference collection (see upstream-reference/llvm/LICENSE.TXT); all other entries below are links only. Do not compile or link this collection into the GPL project before dependency/license review.

## Public upstream sources — 37 unique files

| Gap | Source | Git blob ID | Action |
|---|---|---|---|
| Universal | [llvm/llvm-project/llvm/lib/Object/MachOUniversal.cpp](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Object/MachOUniversal.cpp) | `31bb2a619ff33485f74e6df7fb1909ce5f271fc9` | Imported unchanged: upstream-reference/llvm/MachOUniversal.cpp |
| Relocations | [llvm/llvm-project/lld/MachO/Arch/ARM64.cpp](https://github.com/llvm/llvm-project/blob/main/lld/MachO/Arch/ARM64.cpp) | `3b276e2bcde50f6491841eafa736f1f68d1c6a2b` | Imported unchanged: upstream-reference/llvm/lld-ARM64.cpp |
| ABI | [llvm/llvm-project/llvm/lib/Target/AArch64/AArch64CallingConvention.td](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Target/AArch64/AArch64CallingConvention.td) | `5ad6045c09f509eb0755b6653293ab158fedd46c` | Imported unchanged: upstream-reference/llvm/AArch64CallingConvention.td |
| Fixups | [apple-oss-distributions/dyld/common/MachOFile.cpp](https://github.com/apple-oss-distributions/dyld/blob/main/common/MachOFile.cpp) | `4e4fcc1346279d5cc91d73fb12b95401b6b4a210` | Reference only |
| Loader | [apple-oss-distributions/dyld/dyld/Loader.cpp](https://github.com/apple-oss-distributions/dyld/blob/main/dyld/Loader.cpp) | `a69b28be111c9855762d439610116ab23e55e649` | Reference only |
| Chained fixup layout | [apple-oss-distributions/dyld/include/mach-o/fixup-chains.h](https://github.com/apple-oss-distributions/dyld/blob/main/include/mach-o/fixup-chains.h) | `d5e1b3bdf8e4e2dcec2359313a8f3146efbd64b0` | Reference only |
| Flags, branches and floating point | [qemu/qemu/target/arm/tcg/translate-a64.c](https://github.com/qemu/qemu/blob/master/target/arm/tcg/translate-a64.c) | `d2167d1c2804d076a47596a703da941056438003` | Reference only |
| PAC | [qemu/qemu/target/arm/tcg/pauth_helper.c](https://github.com/qemu/qemu/blob/master/target/arm/tcg/pauth_helper.c) | `3d83ca4c3c69beb5cd438305476efacf9844f27b` | Reference only |
| ARM64 decode helpers | [qemu/qemu/target/arm/tcg/translate-a64.h](https://github.com/qemu/qemu/blob/master/target/arm/tcg/translate-a64.h) | `35f8d4f82e3876bf9441956cf43b50a53487d4e7` | Reference only |
| Linux guest syscall dispatch | [qemu/qemu/linux-user/aarch64/cpu_loop.c](https://github.com/qemu/qemu/blob/master/linux-user/aarch64/cpu_loop.c) | `e7f643d69d5617bd94223fe2a0df630bf40778b7` | Reference only |
| Mach-O loader | [darlinghq/darling/src/startup/mldr/mldr.c](https://github.com/darlinghq/darling/blob/master/src/startup/mldr/mldr.c) | `3795f5833a10224edd0256e2cedb3e7e739f9beb` | Reference only |
| Runtime modules | [darlinghq/darling/.gitmodules](https://github.com/darlinghq/darling/blob/master/.gitmodules) | `00bf19063b557adad4997f1f0597740fddf2d5ca` | Reference only |
| Host ABI bridge | [darlinghq/darling-docs/src/internals/calling-host-system-apis.md](https://github.com/darlinghq/darling-docs/blob/master/src/internals/calling-host-system-apis.md) | `d42ef1126e849766c63d6d347f27dbc3d6938c67` | Reference only |
| Binary lifting | [revng/revng/README.md](https://github.com/revng/revng/blob/develop/README.md) | `f4e29f5d41429b760784fbf61a0a4954da7eec96` | Reference only |
| Reverse-direction comparison | [FEX-Emu/FEX/FEXCore/Readme.md](https://github.com/FEX-Emu/FEX/blob/main/FEXCore/Readme.md) | `97f02b80b4dadf563089358824820cac3de90801` | Reference only |
| CPU emulator oracle | [unicorn-engine/unicorn/README.md](https://github.com/unicorn-engine/unicorn/blob/master/README.md) | `9f6454df1991fe842aebcc38f135eb8ea8db677a` | Reference only |
| ARM calling convention | [ARM-software/abi-aa/aapcs64/aapcs64.rst](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst) | `ab395cd999a2708b32cdcf69a743eae0db2a5b7e` | Reference only |
| ELF PAC ABI comparison | [ARM-software/abi-aa/pauthabielf64/pauthabielf64.rst](https://github.com/ARM-software/abi-aa/blob/main/pauthabielf64/pauthabielf64.rst) | `807c7bfce25d45747c5358629c74a2b0b76ae967` | Reference only |
| Darwin syscall numbers | [apple-oss-distributions/xnu/bsd/kern/syscalls.master](https://github.com/apple-oss-distributions/xnu/blob/main/bsd/kern/syscalls.master) | `c08a74c6db77561e0c6f37b82f3efea71c87b673` | Reference only |
| Mach traps | [apple-oss-distributions/xnu/osfmk/mach/mach_traps.h](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/mach/mach_traps.h) | `69280efb98d017a8d9793c4204b6f2b3cd8684b3` | Reference only |
| ARM64 exceptions | [apple-oss-distributions/xnu/osfmk/arm64/exception_asm.h](https://github.com/apple-oss-distributions/xnu/blob/main/osfmk/arm64/exception_asm.h) | `799d22c46a444e3db1766dcbef2bf2716fabc2cc` | Reference only |
| Foundation | [swiftlang/swift-corelibs-foundation/README.md](https://github.com/swiftlang/swift-corelibs-foundation/blob/main/README.md) | `5770ced9f8be454914213c85ea2492b123bdef00` | Reference only |
| Runtime | [darlinghq/darling/README.md](https://github.com/darlinghq/darling/blob/master/README.md) | `988b555de20888c962b70bd244994e1641743f5d` | Reference only |
| x86 host codegen | [qemu/qemu/tcg/x86_64/tcg-target.c.inc](https://github.com/qemu/qemu/blob/master/tcg/x86_64/tcg-target.c.inc) | `3fca0693e2b5d7fd2cb7f2d1100842b3862124f3` | Reference only |
| ARM64 instruction encoding | [qemu/qemu/target/arm/tcg/a64.decode](https://github.com/qemu/qemu/blob/master/target/arm/tcg/a64.decode) | `b5de5d5a0279beec170af7cd29afba6ce992f29f` | Reference only |
| CPU helpers | [qemu/qemu/target/arm/tcg/helper-a64.c](https://github.com/qemu/qemu/blob/master/target/arm/tcg/helper-a64.c) | `fdfa220574f228fe02cbfca6d2577b5037f371b5` | Reference only |
| Darwin server | [darlinghq/darlingserver/README.md](https://github.com/darlinghq/darlingserver/blob/9ff620edd88d0e7e8496680bfbcb71dcd10ce4e8/README.md) | `5f990da58229ee97ffdcb6aa8c681f87e6c4aa07` | Reference only |
| Mach trap definitions | [darlinghq/darlingserver/duct-tape/xnu/osfmk/mach/arm/traps.h](https://github.com/darlinghq/darlingserver/blob/9ff620edd88d0e7e8496680bfbcb71dcd10ce4e8/duct-tape/xnu/osfmk/mach/arm/traps.h) | `7102db36941bdb048727658265ee873b2e1237b8` | Reference only |
| Reverse-direction experimental bridge | [darlinghq/darling/src/startup/mldr-macos/PROVENANCE.md](https://github.com/darlinghq/darling/blob/fc2efa202b795fc2076765cae2427444484fe3af/src/startup/mldr-macos/PROVENANCE.md) | `ac556733f42a4ba24b23b28af3437fba6683a756` | Reference only |
| ARM64 ABI lowering | [llvm/llvm-project/llvm/lib/Target/AArch64/AArch64ISelLowering.cpp](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Target/AArch64/AArch64ISelLowering.cpp) | `d0f39bfa7158d82d3a4ca20e8806b8b2a3354319` | Reference only |
| x86-64 call ABI | [llvm/llvm-project/llvm/lib/Target/X86/X86CallingConv.td](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Target/X86/X86CallingConv.td) | `d7a249962ee8f0a2a685b4a04e122898f672cd74` | Imported unchanged: upstream-reference/llvm/X86CallingConv.td |
| ARM64 instruction definitions | [llvm/llvm-project/llvm/lib/Target/AArch64/AArch64InstrInfo.td](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Target/AArch64/AArch64InstrInfo.td) | `cd0e6566b34d7983d83e97b6d2248dabf6359cae` | Reference only |
| Chained fixup parser | [apple-oss-distributions/dyld/mach_o/ChainedFixups.cpp](https://github.com/apple-oss-distributions/dyld/blob/main/mach_o/ChainedFixups.cpp) | `7d0bdcfadee81f9a9686c76164ea29d966d1c17f` | Reference only |
| Mach-O binary parsing | [lief-project/LIEF/src/MachO/BinaryParser.cpp](https://github.com/lief-project/LIEF/blob/main/src/MachO/BinaryParser.cpp) | `b3a066acfcf76e7f2851fe81d28c640cad39deae` | Reference only |
| Foundation licensing | [swiftlang/swift-corelibs-foundation/LICENSE](https://github.com/swiftlang/swift-corelibs-foundation/blob/main/LICENSE) | `f92d51a416e81fe24ff2d5ecf387e44b20cfeec5` | Reference only |
| Mach-O loader build | [darlinghq/darling/src/startup/mldr/CMakeLists.txt](https://github.com/darlinghq/darling/blob/master/src/startup/mldr/CMakeLists.txt) | `7bb12cc0b64cfa392b23c4f093ce9c83f677e11d` | Reference only |
| Universal header | [llvm/llvm-project/llvm/include/llvm/Object/MachOUniversal.h](https://github.com/llvm/llvm-project/blob/main/llvm/include/llvm/Object/MachOUniversal.h) | `edc518845e8e4cc8c9f1ef3ac4eca30d64c80d84` | Imported unchanged: upstream-reference/llvm/MachOUniversal.h |

## License checkpoints

- llvm/llvm-project: Apache-2.0 WITH LLVM-exception.
- apple-oss-distributions/dyld: APSL-2.0 in observed headers.
- apple-oss-distributions/xnu: mixed; APSL headers and syscall-table provenance require review.
- qemu/qemu: per-file GPL/LGPL/permissive headers; review before use.
- darlinghq/darling: GPL-3.0-or-later loader; mixed dependencies.
- darlinghq/darling-docs: documentation license review.
- darlinghq/darlingserver: mixed, including APSL-derived headers.
- revng/revng: license review required.
- FEX-Emu/FEX: license review required.
- unicorn-engine/unicorn: license review required.
- ARM-software/abi-aa: CC-BY-SA-4.0 AND Apache-Patent-License.
- swiftlang/swift-corelibs-foundation: Apache-2.0; review exceptions and scope.
- lief-project/LIEF: Apache-2.0.

## Existing DragonHub work: do not recreate unnecessarily

DragonBridge is an adjacent C++ ARM64 Linux ELF interpreter, not a Mach-O runtime. Its saved bug register reports 25/25 QEMU differential cases and 3/3 CTest cases historically; this is not a fresh test run. The current test script can return success on skip, and compares exit codes rather than complete process state; verify actual runs, stdout, stop reasons and skip counts before integrating. No standalone LICENSE was found at the tested DragonBridge path, so these sources are not copied into DragonSilicon here.

| Repository | Source (branch) | Git blob ID |
|---|---|---|
| DragonBridge | [src/main.cpp](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/src/main.cpp) | `614e9c69928bc834ad9e05db17d36378e554d73a` |
| DragonBridge | [tests/run_tests.sh](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/tests/run_tests.sh) | `fc35d23bd51e910b6d7ed2ada5ea5580a10e04c7` |
| DragonBridge | [BUGS.md](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/BUGS.md) | `344828d3ccaa1854bafd58b1b3bc6b251ecbb23d` |
| DragonBridge | [CMakeLists.txt](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/CMakeLists.txt) | `6fd26ffc78c9ad19d8f1b3bd2db00a71f41f3e2a` |
| DragonHub-Research | [Reports/recovery/2026-12-22-23/README.md](https://github.com/HenricHuntsman/DragonHub-Research/blob/main/Reports/recovery/2026-12-22-23/README.md) | `688fda3b58751d1183b85188c5fc9382be7f3bf6` |
| DragonSilicon | [docs/christmas-checkpoint-2026-12-26.md](https://github.com/HenricHuntsman/DragonSilicon/blob/main/docs/christmas-checkpoint-2026-12-26.md) | `ec44119dd8f37eb16bfd41a90ccb9e2b7b80284e` |
| DragonSilicon | [.gitmodules](https://github.com/HenricHuntsman/DragonSilicon/blob/main/.gitmodules) | `219ea2c9a2fe200a34dc341f502f4735a2caf16c` |
| DragonBridge | [src/arm64.hpp](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/src/arm64.hpp) | `01e4de532510f8d6559af03226291da052eab7c1` |
| DragonBridge | [src/interp.hpp](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/src/interp.hpp) | `a091b38ea76cd83973ccbab2636e73158321ba2c` |
| DragonBridge | [src/syscall.hpp](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/src/syscall.hpp) | `b2a8a712c0eef0288154875ceba74450eed2d928` |
| DragonBridge | [src/elf.hpp](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/src/elf.hpp) | `b87263b08d925de1732abab458ac3459e431a879` |
| DragonBridge | [tests/dynamic_test.sh](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/tests/dynamic_test.sh) | `19e676d7249d2b7f17d4bac16951c5febe3de404` |
| DragonBridge | [tests/busybox_test.sh](https://github.com/HenricHuntsman/DragonBridge/blob/release/alpha-005/tests/busybox_test.sh) | `b389b89dca2a5c69ec4f8dfd2027008fd34503fd` |

Live comparison of DragonSilicon main vs [recovery/2026-12-22-23](https://github.com/HenricHuntsman/DragonSilicon/tree/recovery/2026-12-22-23) shows divergent history, 118 reported changed paths including 51 Rust paths. This is existing Mac/Fedora checkpoint work, not proof of complete local Mac backup. Preserve both sides; review individual changes and avoid blindly merging the whole branch. The current MacNativeGames README concerns native ARM64 graphics experiments, not a general macOS-to-Linux translation implementation; no game-specific assets, code, keys or data are imported.

## Integration order and acceptance gates

1. Universal Mach-O: implement bounded architecture selection and reject malformed/overlapping slices; compare known LLVM fixtures.
2. Relocations: support typed ARM64 object relocations with range/alignment checks and synthetic link fixtures. Keep ELF and Mach-O separate.
3. CPU and ABI: use QEMU AArch64 decoder and x86 backend as independent reference; DragonBridge executable state model as another local comparator. Validate calls, flags, loops, FP/SIMD and memory at each stage. FEX is the opposite direction (x86 to Arm); not a drop-in Arm-to-x86 backend.
4. Dynamic loading: distinguish dyld chained fixups, symbol binding, Mach-O load commands, PAC and the arm64e ABI. Do not treat an ELF PAC ABI document as an arm64e Darwin spec.
5. Runtime: Darwin system calls and Mach IPC need explicit compatibility handling; Linux guest syscall handlers are not Darwin handlers. Darling runs native-architecture Mach-O plus runtime compatibility, not proof of full ARM64-to-x86 translation.
6. Foundation/frameworks and process boot: independent integration and qualification. Mac hardware, Steam Deck, Fedora and QEMU are separate evidence gates.

The 23 GB original MacBook transfer remains unverified and cannot be reconstructed from third-party source. The five configured DragonSilicon git submodules (Linux, Mesa, LLVM, libdrm, XNU) are already listed in .gitmodules; recover their original gitlink revisions, not arbitrary current upstream heads. No tests were run in this discovery-only follow-up; Alpha026's previously reported 219 local tests are unchanged.
