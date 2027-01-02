# Moonstone Alpha010: ELF reference linking and raw ARM64 lifting

This research layer is deliberately separate from a production Android dynamic linker and from DragonSilicon's native Rust translation engine. It neither runs supplied ELF objects nor claims to boot Moonstone.

## Link an explicit dependency closure

```bash
python3 moonstone_dynlink.py --root libconsumer.so \
  --object libconsumer.so=0x100000=libconsumer.so \
  --object libprovider.so=0x200000=libprovider.so
```

Supported: little-endian ELF64 ET_DYN for AArch64 or x86-64, explicit distinct page-aligned bases, bounded file-backed SysV hash and symbol tables, acyclic DT_NEEDED closure, limited global/weak/local symbols, RELA RELATIVE/ABS64/GLOB_DAT/JUMP_SLOT, RELR and Android APS2 RELA. Relocations are validated before writes, targets are writable non-executable pages, exact page-aligned RELRO is sealed after relocation; no host pointers are created. This model refuses mixed architectures, unresolved strong/ambiguous definitions, W+X, text relocations, unsupported metadata and cyclic dependency graphs. It does not implement ELF interposition, GNU hash-only binaries, GNU symbol versions, TLS, constructors, IFUNC, PLT lazy binding, unrecognized GNU properties, Android namespaces, interpreter loading, general RELRO rounding or Bionic.

Recognized GNU property notes are strictly parsed and reported, not enforced; this is not CET, BTI, PAC or GCS execution support.

## Lift raw AArch64 instruction bytes

```bash
python3 moonstone_binary_ir.py convert leaf.arm64 --args 2 --out output
python3 moonstone_binary_ir.py qualify --out qualification --qemu qemu-aarch64
python3 moonstone_dynlink_qualify.py --out elf-qualification
python3 -m unittest discover -s . -v
```

The lift converts bounded little-endian register-only 64-bit leaves with exact RET x30, MOVZ/MOVN, register MOV, ADD/SUB (immediate or unshifted register), AND/ORR/EOR (unshifted), and MUL. It emits verified portable IR, C source and source digest; user input is never executed by the converter. Only deterministic built-in fixtures execute during qualification. Native compilation chooses the compiler's host ISA; on x86-64 this is actual x86-64 code, on Apple Silicon it is native ARM64, not Rosetta. The optional QEMU oracle requires QEMU when requested and compares the original ARM64 result as eight little-endian bytes. Unsupported registers, flags, memory, branches, system instructions, stack, dynamic control transfer and general binary translation fail closed. Full ELF-to-ELF rewriting still needs ABI, memory and control-flow support and integration with the Rust engine. Mac ELF reference tests model Linux ELF, not Mach-O; Rosetta is a separate gate.

The real ELF qualification builds a freestanding consumer and provider using the native Linux x86-64 compiler, compares modeled bindings to independent nm export addresses, and verifies the relocated bytes without executing the supplied shared objects.


## Alpha011 — GNU hash and real RELRO

GNU hash tables now qualify without requiring a SysV table. Nonempty chains
must cover a contiguous symbol suffix, stay within the symbol budget, and
agree with the names, bucket assignments and Bloom filter. Dual-hash counts
must agree. An empty GNU table requires a SysV count or a bounded, matching
DYNSYM section extent (GNU-only objects with no independent extent are
refused). Hash table support does not implement ELF versioning or interposition.
Source reference: GNU hash format, https://sourceware.org/pipermail/binutils/2006-October/049450.html.

A RELRO interval can begin inside a LOAD page when its end is page-aligned.
The reference model removes write permission from all mapped bytes in those
pages after validation and relocation; it does not change host permissions.
Nonaligned ends and cross-region intervals still fail closed.

Compiler qualification supports all three hash styles with eager RELRO, and
an explicit AArch64 LLVM cross-build lane. Cross-built shared objects are
linked in the reference model only, never executed. Run:

```sh
python3 research/moonstone-arm64/moonstone_dynlink_qualify.py --out gnu-relro --hash-style gnu --relro
python3 research/moonstone-arm64/moonstone_dynlink_qualify.py --out arm-gnu-relro --cc clang-21 --nm llvm-nm-21 --target aarch64 --hash-style gnu --relro
python3 research/moonstone-arm64/moonstone_skip_audit.py --root . --out rust-ignore-audit.json
```

The Rust audit source inventory is heuristic and the compiled ignored-test
listing is separate. Neither executes ignored tests or converts a cancelled,
skipped, or ignored test to a pass. Review benchmark cost and external
hardware/oracle requirements before choosing any ignored test to run.


### Alpha011 Fix01 — control-flow lifting

The raw ARM64 leaf lifter now supports 64-bit CBZ, CBNZ and unconditional B
to a strictly forward, in-range instruction boundary. It translates each
machine instruction address to the correct IR index, including instructions
that expand to multiple IR operations. Multiple reachable RET x30 paths are
supported. The existing acyclic IR verifier rejects unreachable code,
uninitialized values at branch joins, backward branches, loops, out-of-range
targets, 32-bit conditional forms and general calls. Qualification adds both
taken and not-taken paths, including a join following expanded instructions.
Memory operands, indirect control flow, flags and full ABI support remain open.


### Alpha011 Fix02 — reviewed skipped diagnostics

The audit distinguishes isolated child fixtures from external-oracle and
manual opt-in entries. The four Linux task/RT-mutex isolation children were
reviewed in the exact checkout: their established parent runners invoke the
children individually and verify exactly one named pass. They require the
hosted kernel fixture feature; do not remove their isolation markers.
Three previously ignored compiler/engine diagnostics are allowlisted for
hosted CI with tiny, internally produced ARM64 bytes: region census,
density dump and chain dump. Each must execute exactly one named Rust test
and produce the expected diagnostic evidence. No timing benchmark, external
oracle, raw device, proprietary image or host stress run is substituted.
