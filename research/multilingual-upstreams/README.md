# International upstream research: ARM64 translation (2027-01-02)
 
## Priority: Digitalis / public AOSP Berberis
 
User-provided search surfaced Digitalis. Independently verified the entry project and Android-specific implementation at fixed commits. This is a potential Android native bridge, not a general Linux or macOS translator. Public AOSP Berberis documents RISC-V64-to-x86-64; Digitalis supplies an ARM64 backend. Intel Houdini is proprietary and is not a dependency or source import.

- Entry, documentation: https://github.com/DigitalisX64/digitalis/tree/91ce858703d28950dfe494eb18b6a2058dcd6569
- Implementation: https://github.com/DigitalisX64/platform_frameworks_libs_binary_translation/tree/4ebe5818ad31c8fc270d1254cf86094d0576294b
- Build manifest: https://github.com/DigitalisX64/manifest/tree/c04ff674ee0926fe79e690b20493c7b2f0e380b4
- ARM64 samples: https://github.com/DigitalisX64/sample_hello_digitalis/tree/91ea774daeb59299316645e8275c5586f45c43e3
- Goldfish target: https://github.com/DigitalisX64/device_generic_goldfish/tree/a77b104ce33e75c91c2ed9b83cadcecdb92c04da
- Public framework: https://android.googlesource.com/platform/frameworks/libs/binary_translation

The source map records 28 verified file paths and Git blob IDs from the implementation tree. File contents have not been imported or executed. Entry project attribution states Apache-2.0; implementation metadata does not identify a license, so verify each source notice before any reuse.

| Scope | Qualification target (not yet run) |
| --- | --- |
| decoder | defined and undefined instruction coverage; compare LLVM and QEMU |
| light translator | actual machine-code execution, flags, exclusives and guest state |
| heavy optimizer | deterministic memory and CPU-state differential tests |
| x86 backend | condition branches, register liveness and native code emission |
| guest ABI | integer/vector arguments, stack alignment, return values, callbacks |
| loader | ELF relocations, versioning, TLS, loader boundaries |
| native bridge | real ART JNI on Android x86-64 using a fixed AArch64 library |

Keep three pathways separate: native Linux guest user-mode binary, ARM64 Android JNI library on x86-64 Android, and Darwin Mach-O/ABI conversion. No result from one proves the others. Do not install bridge libraries into a running device or edit verified boot. Start with a scratch copy / emulator and an original fixture, then add scoped trusted tests; no hardware stress.

## Other source discoveries

- GitLab attesor metadata https://gitlab.com/attesor/attesor describes Linux AArch64-to-x86-64 translation; actual tree and license inaccessible. Do not assume it matches a similarly named GitHub project.
- GitLab QEMU https://gitlab.com/qemu-project/qemu is the established cross-architecture execution reference; no duplicate checkout required.
- Chinese LATX https://gitee.com/open-loongarch/lat describes x86-to-LoongArch translation, not our direction. GPLv2 per README; research cache and ABI only.
- Remill https://github.com/lifting-bits/remill/tree/66c488c9911fd9b368e4d0c9647d74239f8bba8b lifts instructions to LLVM IR; not complete ABI translation.
- Arm2x86 https://github.com/gbfdhenr/Arm2x86/tree/6b24c8687673562d598fd7654ec5fe5055dce285 describes relevant direction; license and actual implementation coverage need review.
- AArchX https://github.com/mont127/AArchX/tree/e35a9aaf362f3f0d80f02912a8bdcc0e2ccd52ca is x86-to-ARM64 macOS; not ARM64-to-x86, and Apple libraries must not be copied.
- Chinese ArkCompiler https://gitcode.com/openharmony/arkcompiler_runtime_core/tree/a0ee610de2477f592dae2e278f13dea64e35f90d is an ABC bytecode/runtime reference, not DEX or native ISA translation.
- Sourceware dynamic linker guidance: https://snapshots.sourceware.org/glibc/trunk/2026-04-15_23-51_1776297061/manual/html_node/Dynamic-Linker-Hardening.html

Codeberg and SourceHut were blocked by robots, freedesktop GitLab returned access denied, and Collabora GitLab was blocked by robots. Forgejo documentation was accessible, not a private instance. No alternate host restrictions bypassed.
