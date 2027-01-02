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
