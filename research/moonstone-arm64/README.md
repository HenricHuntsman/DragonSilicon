# Moonstone × DragonSilicon — ARM64 translation lab, Alpha001

The aim is to bring ARM64 Android components to an x86-64 Moonstone guest by
building on DragonSilicon's existing ARM64-to-x86-64 block compiler and native
block runtime. This is a staged research lab, not a working Android binary
translator or an Android image release.

## What this stage does

- Read-only ELF inventory: distinguish AArch64, x86-64, ARM32 and other machines.
- Plan little-endian ARM64 ELF64 load segments, file-backed executable entry,
  dynamic interpreter, TLS and dynamic linking requirements; reject malformed
  or ambiguous ranges. No Android file is executed or modified.
- Generate four tiny, dependency-free ARM64 Linux ELF executables and extract
  their known arithmetic-only bodies. Compare QEMU reference exit values with
  the native DragonSilicon runtime's X0 and exact stopping address.
- Generate an AOT native block and verify the source prefix and output SHA-256
  against the engine manifest. Cold and warm block-run attempts must both agree
  with the reference. Retain per-case command results and source/native hashes.

Expected fixture results: addition 42, conditional branch 17, loop 15,
multiplication 63. QEMU runs the Linux exit syscall; DragonSilicon stops before
the syscall, which is **not** implemented by this lab. The output native.bin is
only an engine-ABI machine-code fragment, not a standalone x86-64 ELF.

## Reproduce on an x86-64 Linux development host

From the root of this repository, with its pinned Rust toolchain, LLVM 21,
Python 3.11+ and qemu-aarch64 installed:

```bash
python3 -m unittest discover -s research/moonstone-arm64 -v
cargo build --locked -p stela-dev
LAB=$(mktemp -d "${TMPDIR:-/tmp}/moonstone-arm64-XXXXXXXX")
python3 research/moonstone-arm64/moonstone_lab.py qualify \
  --engine target/debug/stela-dev --out "$LAB/qualification"
cargo test --locked --no-fail-fast -p stela-dev -p stela-compiler -p stela-engine -p stela-loader
```

The qualification directory must not exist beforehand. The hosted workflow runs
the same tests on an x86-64 Linux runner, using synthetic fixtures only.

## Inventory an existing extracted Moonstone directory

Set MOONSTONE_EXTRACTED_ROOT to an actual, already extracted local directory
from your own Moonstone research. Do not pass a disk, block device, partition
image or production system root. No mount or extraction step is included.

```bash
test -d "$MOONSTONE_EXTRACTED_ROOT"
python3 research/moonstone-arm64/moonstone_lab.py scan \
  "$MOONSTONE_EXTRACTED_ROOT" --max-files 20000 > "$LAB/elf-inventory.json"
# Inspect a specific regular ELF file if desired:
# python3 research/moonstone-arm64/moonstone_lab.py inspect /path/to/extracted/file
```

A scan exit status of 1 means the inventory is incomplete or encountered an
error; inspect the errors and truncation fields. The inventory omits hashes
for speed; individual inspect calls hash the file. Keep actual Android binaries
and sensitive local inventory paths private. Symlinks and special files are
skipped. Nothing in the lab writes to the input tree.

## Remaining runtime gaps

1. Use the inventory to establish whether ARM64 components actually exist in
   the target (do not translate binaries already built for x86-64).
2. Validate ELF segment maps, load bias, initial stack/auxv and checked guest
   memory. Validate ELF relocations, dynamic linker and TLS setup.
3. Implement and test the isolated Linux/Android syscall, signal and thread
   runtime; qualify Bionic, Binder and dynamic dependencies separately.
4. Establish a sandboxed guest-process harness and differential regression
   corpus before running real Android code.
5. Only after process-level gates pass, integrate with a disposable Moonstone
   VM and test service startup. Full Android boot, graphics and hardware
   validation are separate gates.

The development engine's raw block execution API requires trusted code and is
not a sandbox. **Never pass arbitrary extracted Android bytes to run-blocks.**
This lab generates its own deterministic inputs for native execution. It does
not write partitions, assemble images, bypass verified boot or alter security
policy. No whole-binary or Android compatibility result is implied by a
synthetic fixture pass.

## Alpha002 — checked reference loading and partition inventory

The reference loader now maps a restricted ARM64 ELF64 executable or
relative-only PIE into bounded Python-owned byte arrays. It checks segment
bounds, alignment, permissions, overlapping pages, entry mapping, zero-filled
BSS, and the `R_AARCH64_RELATIVE` relocation using an explicit page-aligned
load bias. Every relocation is validated before modification. The native
qualification extracts each fixture body from this checked memory model and
compares it with the original ELF bytes before invoking the existing compiler.

```bash
python3 -m unittest discover -s research/moonstone-arm64 -v
# Checked loading only; never executes the input:
python3 research/moonstone-arm64/moonstone_loader.py /path/to/known-static-arm64.elf
```

This is a reference implementation, not a native guest memory manager. It
rejects PT_INTERP, TLS, symbolic relocations, Android packed relocations, RELR,
shared libraries without an entry and unsupported dynamic tags. It is limited
to 64 MiB input and mapped memory; initial stack, auxv, signal delivery,
dynamic linking, syscall handling, and integration with a checked native
guest-process runtime are still required. A reference loader pass does not
mean an Android binary can run.

For an existing extracted partition tree:

```bash
python3 research/moonstone-arm64/moonstone_inventory.py \
  --partition "system_a=$MOONSTONE_EXTRACTED_ROOT" > architecture-inventory.json
```

For seven already verified EROFS image files named system_a.erofs,
system_b.erofs, vendor_a.erofs, product_a.erofs, system_ext_a.erofs,
system_dlkm_a.erofs and vendor_dlkm_a.erofs, run as a regular user in
a disposable development workspace with adequate free storage:

```bash
bash research/moonstone-arm64/inventory-original-erofs.sh "$HOME/work" "$HOME/work"
```

The wrapper extracts copies into a new directory without root, loop devices or
mounts. It does not preserve Android security metadata for rebuilding; it is
for architecture inspection only. It retains extraction logs and will stop on
a failed extraction. Do not use it to assemble an Android image. It reads
direct ELF headers and native APK/APEX ZIP entries by *actual* ELF machine,
not the directory's advertised ABI. Nested APEX images and compressed APEX
payloads are explicitly reported as unresolved, not inspected or executed.
Archive candidates outside named native entries are not claimed covered.
Keep the full local inventory private.

Alpha002 requires the existing Alpha001 synthetic runtime comparison and the
new loader and mixed-architecture inventory regression suite. Testing the
actual seven images is a separate local task; no images are included here.

## Alpha003 — reference process bootstrap and FP16 regression repairs

Alpha002's hosted loader, inventory and four native/QEMU fixture comparisons
passed. Its broader compiler suite reported seven failures on a host exposing
AVX512-FP16: one modeled fused-half NaN result differed from hardware, one
arithmetic coverage test exited on guarded zero lanes, and five Half-to-int
rounding tests exited on covered zero/subnormal values. Those are real
regression failures, not a successful whole workflow.

The candidate repairs preserve the native normal-lane arithmetic fast path
and retry the existing packed recipe before exiting on a guarded input, route
ordinary Half-to-integer conversions through the existing exact field recipe
(including on FP16 hosts), and correct the fused-operation model's NaN
precedence for a captured hardware case. The original tests remain enabled;
new deterministic replays compile on every host and execute native FP16 only
where the host supports the selected target. A runner without FP16 cannot
qualify the native hardware regression. Runner CPU capabilities are logged.
The Rust repairs require hosted verification.

The reference process bootstrap now constructs a checked, 16-byte-aligned
AArch64 initial stack with argc, argv, envp and auxv (including mapped program
headers, entry and page size). The model includes guard gaps, a reference TCB
and explicit TPIDR_EL0 value, not Android/Bionic TLS or real ELF PT_TLS setup.
The stack's AT_RANDOM bytes and time/PID values are deterministic test data.

The synthetic SVC boundary offers bounded in-memory read/write, exit and
exit_group, getpid/gettid and clock_gettime. Invalid guest memory is refused
with EFAULT; unknown syscalls return ENOSYS. No host syscalls are forwarded, no
Android code executes in the reference model, and no network or device is
exposed. The qualification now consumes the actual translated X0 into this
modeled exit service on each cold/warm case, checks it against QEMU's exit
value, and labels the exit wrapper's X8 register setup as synthetic. It does
not claim a natively executed complete ELF.

```bash
python3 -m unittest discover -s research/moonstone-arm64 -v
# Reference bootstrap only — use a known static fixture, not a dynamic Android process:
python3 research/moonstone-arm64/moonstone_process.py /path/to/static-fixture.elf
```

### Remaining compatibility gates (not yet implemented)

- Actual owner-provided Moonstone ELF inventory, including nested APEX images.
- A checked native guest virtual address space and trap/resume bridge; route
  native memory operations through an enforceable, isolated guest domain.
- ARM64 static PT_TLS layout and Android/Bionic thread initialization,
  including real TPIDR_EL0, errno, thread lifecycle and synchronization.
- Dynamic linker, symbol/version resolution, DT_NEEDED dependency graph,
  Android packed relocations/RELR, RELRO, and library namespace policy.
- Further syscalls (mmap, munmap, mprotect, brk, futex, signals, file/device
  abstractions, Binder, and threads) implemented with explicit guest policy.
- Android process, service, graphics and hardware qualification inside a
  disposable x86-64 guest; no claims of production security or verified boot.

All 56 offline Python tests passed before the Alpha003 review. Rust compiler
repairs and native fixture-to-reference-syscall handoff await hosted results.

## Alpha004 — platform and ISA sorting, virtual memory and native trap resume

Source provenance and executable architecture are separate dimensions. Googlebook/
Android and Linux source trees are provided by the operator. Source types (C/C++,
assembly, Rust, Kotlin, Java, device trees, AIDL and build files) and target hints
are classified by filename/path; they are not evidence of a compiled target.
Actual ELF class, machine and byte order determine the binary queue:

| Queue | Next step |
| --- | --- |
| Little-endian AArch64 ELF64 | Inspect ABI, dependencies and supported instructions before DragonSilicon translation. |
| Little-endian ARM ELF32 | Separate ARM32/AArch32 runtime work; never feed these to the ARM64 translator. |
| Little-endian x86-64 ELF64 | Check Linux/Android ABI and dependencies; no ISA translation required. |
| Other machine or byte order | Review separately; no assumed compatibility. |

The report is read-only and lists local relative paths and aggregate counts.
It does not move, copy, execute or rebuild source files. It skips common VCS
metadata, node_modules and Python caches; generated/build directories otherwise
remain in scope. It cannot infer Android or Linux ABI from architecture alone.
Nested images and uninspected archive members remain unresolved.

```bash
# Set these variables to your actual checked-out source directories first.
python3 research/moonstone-arm64/moonstone_sort.py \
  --tree "googlebook=$GOOGLEBOOK_SOURCE" \
  --tree "linux=$LINUX_SOURCE" > source-target-inventory.json
```

Optional explicit labels: arm32, arm64, x86_64, shared. Labels record where
the operator obtained code; actual ELF bytes override path hints. Keep the
full inventory private. The seven-partition extractor also reports these
binary target groups. A source inventory does not substitute for inspecting
actual kernel modules, runtime libraries, APK-contained ELFs or APEX images.

The reference virtual memory model adds bounded anonymous private mmap, brk,
munmap and mprotect, including zero initialization, page ownership, cross-page
access checks, and atomic mutation validation. No executable anonymous maps,
fixed-address maps, file-backed mappings or host pointers/syscalls are allowed.
This is Python reference memory, not an enforcement mechanism for native code.

The new hosted native SVC qualification runs only six generated, trusted
fixtures without native memory accesses: four arithmetic cases and two
multi-SVC cases. It checks real X8, X0 and SVC instruction/return PC receipts,
then invokes the reference service and resumes the engine with the returned
register state. QEMU provides the independent final exit-value reference.
Native qualification is pending until that hosted workflow passes. Mocked
receipts test the contract but are not native execution evidence.

Remaining gates: actual seven-image and source inventory; classify kernel/
userspace ABIs and dependencies; native memory isolation; static/dynamic TLS
and Bionic linker; thread/futex, signals, file and Binder policy; verified
Android services and boot in an isolated guest. No live device or complete
Android binary has been qualified by this stage.

## Alpha005 — code scan, rewrite, check and rebuild framework

The read-only workbench adds source content inspection to Alpha004's ELF and
filename inventory. It identifies likely code areas (kernel/architecture,
drivers/HAL, platform services, runtime/library, applications, tests, build
files, device trees). It records Python AST parse errors, literal dependency
hints, architecture conditional/intrinsic hints and candidate conversion
routes. It never executes the scanned source, reads arbitrary build scripts
as commands, or edits the original tree. Content inspection is bounded;
path and token classifications are heuristic, not compiler analysis. Quoted
includes and import hints are not a complete preprocessor or dependency graph.

Direct ELF files additionally receive bounded program-header inspection for
ELF type, interpreter, DT_NEEDED, SONAME, RPATH/RUNPATH, PT_TLS and RELRO
presence. Same-architecture library candidates are listed by basename/SONAME.
This is not proof of symbol or ABI compatibility. Archive-native libraries,
nested APEX images, ET_REL section metadata, ABI versions, symbol resolution,
relocations and Android linker namespaces remain separate qualification gates.

The first actual source-to-source converter parses a deliberately restricted
leaf routine into a checked, architecture-independent 32-bit arithmetic IR.
Input languages: ARM64 (w0–w3), ARM32 A32 (r0–r3), x86-64 (Intel syntax,
eax/ecx/edx/r8d). Output routes: ARM64, ARM32, x86-64 and portable C.
Supported operations: mov, add, sub and return, with conservative immediate
encoding limits and initialized-register checks. No user input arguments,
flags-dependent control flow, calls, memory accesses, syscalls, directives,
labels, inline assembly, vector or 64-bit arithmetic are accepted. Generated
assembly may use a scratch register and is not necessarily re-importable into
the strict input grammar. Outputs are new files with SHA-256 receipts, never
in-place edits. Unsupported transformations are refused, not silently guessed.

```bash
# Scan your own actual source checkout; set the path first.
python3 research/moonstone-arm64/moonstone_workbench.py \
  --tree "googlebook=$GOOGLEBOOK_SOURCE" --tree "linux=$LINUX_SOURCE" \
  > code-rebuild-inventory.json

# Convert an isolated body in the supported subset, without executing it.
python3 research/moonstone-arm64/moonstone_convert.py convert \
  --from arm64 --to x86_64 --source /path/to/leaf-body.s \
  --out "$HOME/work/converted-leaf-new"

# Build/run internally generated synthetic fixtures only.
python3 research/moonstone-arm64/moonstone_convert.py qualify \
  --out "$HOME/work/qualification-new"
```

Review and compile the generated source only in a controlled build context.
The CLI does not execute user-provided source. The qualification compiled
six trusted synthetic cases to native x86-64 assembly and C and compared
their full 32-bit results with known values (12/12 native local builds).
The hosted workflow adds eight ARM32/ARM64 cross-build/QEMU comparisons
using clang-21/lld-21; these are pending hosted confirmation. 93 offline
Python tests passed locally. Alpha004's prior native SVC resume step failed
in hosted CI; detailed job logs were not yet available at review time.
Do not interpret diagnostic improvements as a repair of that failure.

### Compatibility oversight register

| Gate | Required evidence | State at Alpha005 review |
| --- | --- | --- |
| Original-source/partition scope | Exact owned source snapshots, all seven image hashes, architecture and content reports; nested APK/APEX inventory | Open, actual inputs unavailable here |
| Build graph and generated files | Compile commands, include flags, Android.bp/Soong/Kbuild dependencies, generated headers, toolchain/SDK locks | Partial dependency hints only |
| Source conversion semantics | Types, memory, flags, branches, ABI/calling convention, stack, SIMD, atomic/FP behavior and differential execution | Only strict 32-bit arithmetic leaf subset |
| 64-bit versus 32-bit | ELF class plus per-ISA calling convention, TLS, pointer sizes and syscall ABI | Classification only; ARM32 binary runtime not implemented |
| Library compatibility | DT_NEEDED and symbol/version checks, relocations, namespaces, loader TLS and initialization order | Direct-file metadata/candidate hints only |
| Native guest isolation | Enforce memory mappings, permissions and syscall policy for arbitrary translated instructions | Reference Python memory only; native isolation unqualified |
| Kernel/driver compatibility | Exact kernel release, configs, module vermagic/symbol versions, device-tree/HAL and hardware abstractions | Open; cannot translate kernel modules by ISA alone |
| Android security/service compatibility | Real guest linker, Binder, SELinux policy, property service, init, graphics and audio | Open |
| Regression and release | Native and QEMU parity, actual hardware where required, repeatable build receipts, clean rollback, isolated boot | Partial synthetic tests; no Android boot claim |

## Alpha006 — typed portable IR, dependency closure and staged repair review

The second converter exposes an explicit versioned 32/64-bit unsigned integer
IR with up to four function arguments, eight virtual registers, sixteen
statically addressed local slots and at most 256 instructions. It supports
add/sub/mul, logical operations, modulo-width shifts, loads/stores of local
slots, comparisons, forward conditional/unconditional branches and returns.
A forward dataflow validator intersects initialized register and memory
states at each join. It rejects unknown instructions, undefined reads, bad
widths, non-forward branches and paths that do not terminate. No arbitrary
memory accesses, native pointers, syscalls, indirect branches, guest stack,
external calls, flags-dependent x86 branches, floating point, SIMD or threads.

Strict new ARM64 and System V x86-64 source adapters accept selected 64-bit
register instructions (ARM64 also accepts forward CBZ/CBNZ). They map the
first four integer arguments and architectural return registers to neutral
IR. These are small leaf-body adapters, not complete assemblers or ABI
emulators; no calling existing code, stack frames or ABI preservation
beyond the declared argument/result interface. The generated C implements
the checked IR. Original files are never modified or executed. The source
scanner only advertises the new route for self-contained no-argument
bodies, because it cannot infer a callable signature from an arbitrary file.
ARM32 source assembly remains supported by Alpha005's restricted subset;
the neutral IR additionally targets compiler-generated ARM32 for 32-bit
programs, with 64-bit-on-A32 cross qualification explicitly open.

```bash
python3 research/moonstone-arm64/moonstone_portir.py convert \
  --from arm64 --args 2 --source /path/to/supported-leaf.s \
  --out "$HOME/work/portable-leaf-new"
python3 research/moonstone-arm64/moonstone_portir.py qualify \
  --out "$HOME/work/portable-fixtures-new"
```

The workbench also produces a same-tree dependency-candidate closure and
dependency-first order from direct ELF metadata. Missing/ambiguous libraries,
unresolved metadata, relocatable modules, graph resource limits and cycles
or their dependents stay blocked. An ordered candidate is not an actual
resolved linker, verified ABI or executable. No archive/nested APEX
dependency coverage is implied.

The staged repair tool accepts an exact typed-IR baseline, candidate and
expected-result vectors. It requires the baseline SHA-256, refuses a changed
interface or duplicate vectors, records before/after results and regressions,
and writes a review diff and immutable-input evidence in a new directory.
A failed candidate receives no generated C; a passing candidate is still
review-required. No automatic patch application, whole-program equivalence,
generic AI repair, compilation or native execution is claimed by this tool.
It is a review gate that an external coding agent can use.

```bash
python3 research/moonstone-arm64/moonstone_repair.py \
  --baseline original.json --candidate proposed.json --vectors regression-vectors.json \
  --expected-baseline-sha256 "$(sha256sum original.json | cut -d' ' -f1)" \
  --out "$HOME/work/repair-review-new"
```

Local evidence: 113 offline unit tests and 26/26 native synthetic C rebuilds
(13 cases, GCC -O0 and -O2) with full-width result comparison. Hosted typed
IR C-to-ARM64/ARM32 cross-build/QEMU tests are required before cross results
are asserted. Alpha005's earlier source-to-source native/cross step passed
on GitHub. Alpha003's full hosted Rust suite passed on a runner without
AVX512-FP16, so the original FP16 hardware-specific repair is not fully
qualified. Alpha004/005's native SVC-resume step failed and full job logs
were not yet available; the Alpha006 workflow uploads short qualification
receipts before the lengthy Rust suite. Do not infer a repair of this
failure. Mainline and actual Moonstone inputs are unchanged.

Remaining major gates: real source/partition inventory; richer compiler AST
and generated build graph; general machine-code/IR lifting; native guest
memory isolation; dynamic linker and TLS/relocation/symbol namespaces;
real ARM32 binary execution; syscall, thread, signals, Binder and service
compatibility; kernel modules and hardware/HAL qualification; isolated
actual Android boot; AI candidate generation and end-to-end reviewed
rollback. These remain explicit blockers, not implemented by the synthetic
IR and candidate-planning work.

## Alpha007 — isolate syscall errors; standard RELR and TLS template analysis

The SHA-256-verified Alpha006 GitHub Actions artifact from run 53227651758
(artifact 18436463089) establishes: four ARM64 arithmetic/native-QEMU
fixtures passed; native SVC qualification was 5/6, with only
`resume_ebadf` failing before native execution. QEMU returned exit 37 rather
than 42. The old fixture called write with an invalid descriptor AND a null
buffer; 37 is consistent with QEMU returning EFAULT (-14 + 51), not the
expected EBADF (-9 + 51). This was a mixed-invalid-input test, not proven
native resume failure. The other resumed ENOSYS fixture passed. Alpha006 also
passed 12 native and 8 cross source rebuilds, 26 native and 16 cross portable
IR rebuilds, and the Linux/macOS/Windows CI jobs. Alpha004/005 Rust
regression steps passed, though their overall workflows failed at the SVC
qualification step.

Alpha007 isolates errno conditions:
- EBADF: descriptor -1, mapped readable ELF entry, one byte.
- EFAULT: valid stdout descriptor, null buffer, one byte.
- Successful write: valid stdout descriptor and mapped readable ELF entry,
  containing a known ASCII space. Verify output bytes as well as exit status.
- ENOSYS and previous arithmetic fixtures remain.
The receipt contract now checks the real native X1/X2 pointer and count on
write, final output agreement between modeled syscall service and QEMU, and
includes the observed QEMU exit value on failure. All generated fixtures
still use only fixed instructions, with no native guest memory dereference.
The observed 5/6 result is from Alpha006; corrected eight-fixture native
qualification requires a fresh hosted run.

The reference ARM64 ELF64 loader now supports standard DT_RELR /
DT_RELRSZ / DT_RELRENT tables. It decodes direct offsets and 63-slot bitmap
entries, reads implicit addends from mapped reference memory, rejects invalid
alignment, backwards entries, invalid targets, duplicates across RELA and
RELR and budget/overflow violations, and validates both tables before
performing any relocation write. All targets must be writable,
non-executable reference regions. No guest instructions are executed.
This supersedes the earlier Alpha002 restriction on standard RELR only.
Android-specific APS2 packed relocations, symbolic/dynamic linker support,
native memory isolation, PT_INTERP, actual PT_TLS runtime and RELRO
enforcement remain unsupported. Monotonic RELR entries and bounded memory
are conservative reference policy, not full ELF linker coverage.

The read-only ELF metadata scanner reports TLS initialized size, zero-fill
size, alignment and initialized-data hash, validating file range and unique
LOAD backing. It also records standard RELA/RELR and Android packed
relocation table metadata hints without treating the actual entries as
validated. TLS template presence does not implement a real thread pointer,
Bionic layout, dynamic TLS or thread service.

Local verification: 128 offline tests pass; source syntax and workflow
configuration validated. The new loader/metadata tests are synthetic,
including mixed RELA/RELR, BSS targets, direct and consecutive bitmap
entries and rejected malformed tables. Real Googlebook/Moonstone images
are still unavailable in this environment.

## Alpha008 — accountable inventory and architecture-specific rebuild routing

Alpha007 qualified synthetic native SVC trap/resume (8/8) and the standard
RELR reference loader; it did not qualify arbitrary guest binaries. Alpha008
strengthens the intake before the real guest-process integration:

- Distinguish ELF32 i386 from ARM32, ARM64 and x86-64. Origin labels and
  filename hints remain provenance, not proof of an ABI.
- Report actual skipped directories, symlinks, special files, unclassified
  files, unreadable/malformed inputs, native ZIP candidates without ELF
  headers, other archive entries and opaque image/DEX/archive payloads.
  File outcome counts cover each encountered file entry; directory descendants
  that were not visited are unknown. Archive entry counts describe attempted
  inspection, not committed ELF rows if an archive fails.
- Bound total archive entries (including non-native members) and directory
  entries, as well as the existing file/native member limits. Reason examples
  and opaque payload lists are capped at 100; counts are retained separately.
- Compare known APK ABI directory labels with actual little-endian ELF
  headers. Mismatches require review; they are not silently converted.
- Keep kernel modules, relocatable objects, core dumps and unsupported ELF
  types out of userspace process work queues. This is routing, not a rebuild
  or real kernel-module ABI check.
- Dependency candidates must be inspected shared/PIE objects without PT_INTERP;
  ordinary executables and .ko files cannot satisfy a DT_NEEDED by name alone.
  This is still a candidate filter, not symbol/version/namespace resolution.
- Explicitly distinguish scanning the supplied partitions from having all
  seven expected partitions present. No claim of full payload coverage.
- The workbench reports unresolved metadata, syntax failures, uninspected
  source content, opaque payloads and blocked dependency-plan nodes.

Run on **already extracted, owner-controlled copies**, not a live system root:

```bash
python3 -m unittest discover -s research/moonstone-arm64 -v
python3 research/moonstone-arm64/moonstone_workbench.py \
  --tree "googlebook=$MOONSTONE_EXTRACTED_ROOT" \
  --max-files 200000 > moonstone-alpha008-inventory.json
```

The inventory may contain local filenames; review and redact before sharing.
No file is converted, modified, downloaded or executed. The filesystem walk
does not promise a race-proof sandbox for concurrently modified trees.
Compressed kernel modules, image internals, DEX bytecode and nested APEX
payloads are still unparsed. `target_groups` and `translation_candidates` are
ISA-only counts, not process eligibility. Use `route_counts`,
`coverage`, `review_queue`, and the per-entry metadata for triage.

### Next integration gate

Reuse `crates/stela-engine/src/execution/checked_memory.rs` (the existing
`CheckedMemoryBlock` compiler/fault boundary) rather than allowing arbitrary
raw `stela-dev run-blocks` code or replacing the Rust engine. Connect a
bounded guest-memory map and trap/PC/register state to the process service;
qualify fixed load/store, permission faults, page boundaries, atomics and
resumed SVC against an independent reference first. The Python reference
memory model is not this native integration. Rust toolchain and QEMU are
required for that qualification.

Additional gates: packed APS2 relocations; real ELF symbols and linker
namespaces; RELRO; Bionic TLS; descriptor table/path namespace and thread,
signal and futex semantics; ARM32 and x86-32 ABI qualification; actual target
VM kernel/modules, Binder, init, SELinux, ART and graphics. Preserve verified
boot and security checks. None is implied by a clean inventory or fixture run.

## Alpha012 — versioned symbols and bounded leaf stack ABI

The non-executing reference linker checks bounded GNU version symbol, definition
and requirement tables (including name hashes and declared dependency identity).
It chooses exact named versions for explicit imports; unversioned imports may
only select non-hidden/default definitions. It rejects ambiguous matches,
malformed metadata, unsupported weak version requirements and absolute symbols
other than exact GNU version markers. It records symbol/version on relocations.
It does not implement general loader/interposition semantics, TLS, initialization
callbacks, IFUNC, Bionic or arbitrary external native execution.

The raw little-endian ARM64 lift accepts one canonical leaf frame (16–128 bytes,
multiple of 16), matching restoration immediately before every RET, and aligned
64-bit SP-relative unsigned immediate STR/LDR in the allocated frame. Forward
branches cannot skip restoration; loads require definitely initialized slots on
all incoming paths. The portable C result supports only up to four integer
arguments (guest x0–x3, return x0) and compiler-selected host C ABI. No arbitrary
guest pointers, external calls, saved-register frames, floating-point/vector
ABI, stack arguments, or full ELF-to-ELF translation. The Rust checked-memory
suite independently exercises the two fixed stack bodies, with RET replaced by
a branch to an explicit engine boundary; their source and native identities
are recorded. It does not execute untrusted recovery binaries.

Reproduce from repo root:

    python3 -m unittest discover -s research/moonstone-arm64 -v
    D=$(mktemp -d); python3 research/moonstone-arm64/moonstone_dynlink_qualify.py --out "$D/elf" --hash-style gnu --relro --versioned
    python3 research/moonstone-arm64/moonstone_binary_ir.py qualify --out "$D/lift" --qemu qemu-aarch64
    cargo test --locked -p stela-engine --lib moonstone_checked_memory_stack_abi_roundtrip -- --nocapture

The hosted cross-link lane uses clang-21/lld and llvm-nm-21. The Mac lane runs
the same portable fixtures on its actual runner architecture; that is not
Rosetta or macOS Android boot verification. See BOOT-ACCEPTANCE-ALPHA012.md for
the separate actual Moonstone guest gate and skip classifications.

References: [LSB ELF symbol versioning](https://refspecs.linuxbase.org/LSB_3.0.0/LSB-PDA/LSB-PDA/symversion.html);
[Arm AAPCS64](https://github.com/ARM-software/abi-aa/blob/main/aapcs64/aapcs64.rst).

## Alpha013 — eight integer arguments and byte-accurate mixed-width memory

Raw lift now produces versioned portable IR v2 (64-bit register storage, nine
internal registers including an inaccessible scratch register, eight integer
inputs x0–x7 and x0 return). The original v1 typed IR/source adapters and
four-input contract are retained. v2 makes byte-addressed little-endian stack
loads/stores explicit for 1/2/4/8-byte naturally aligned unsigned accesses,
including partial writes, mixed-width aliasing and byte-level definite
initialization across joins. Native C uses explicit unsigned shifts, not host
pointer casts, and never executes an input binary. ARM64 W-register arithmetic,
logical operations, MOVZ/MOVN/MOVK, and CBZ/CBNZ zero-extend/test the correct
width (only supported unshifted integer instruction forms). Full-width oracle
arguments use MOVZ/MOVK. All raw fixture inputs are owned fixed bytes.

Qualification adds 15 raw vectors and tests for malformed width, alignment,
unsupported opcodes, frame overflow, partial initialization and scratch aliasing.
Two additional native Rust checked-memory tests exercise the fixed mixed-width
stack overwrite and eight-register leaf (RET replaced with a branch to an
explicit boundary). For actual AArch64 instruction differential verification,
run the existing raw-lift qualification with qemu-aarch64. The existing general
macOS CI lane, which previously completed successfully for Rust, now also runs
the Python suite and native portable C fixtures; the separate Mac workflow is
retained for manual retries. Actual host architecture is recorded. Neither path
establishes Rosetta or Android guest compatibility.

Still out of scope: arbitrary pointers, signed/extending loads, unaligned
accesses, stack arguments, external calls, flags, SIMD/FP, exceptions, Bionic
TLS, Binder/ART and full OS boot. See BOOT-ACCEPTANCE-ALPHA012.md for the
independent recovery candidate and serial/guest qualification gates.

## Alpha014 — Digitalis / Berberis integration lane

See [Digitalis/Berberis Alpha014](DIGITALIS-BERBERIS-ALPHA014.md) for the pinned AOSP overlay, standalone runner adapter, JNI fixture and explicitly separate local/external/Android qualification results. The original Alpha013 translator stays unchanged. No recovery images or third-party implementations are included.
