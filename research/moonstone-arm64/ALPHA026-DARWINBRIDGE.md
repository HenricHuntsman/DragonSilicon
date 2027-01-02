# Alpha026 DarwinBridge — upstream recovery and qualification

Base: Alpha025, commit `7e45189ba524b5c5c4bb18a0c8f36fd7355a6bba`.
This research increment is not a complete macOS runtime, Rosetta implementation,
or restoration of the missing 23 GB MacBook archive.

## Retrieved upstream source

The two LLVM files below are unmodified, separately licensed references, not
compiled or linked into DragonSilicon. Their Git blob IDs were checked against
the exact retrieved bytes. The associated LLVM license is preserved unchanged.
Do not mix them into the GPL code without a compatibility review.

| Upstream path | Exact Git blob | Local reference |
|---|---|---|
| [LLVM MachO.h](https://github.com/llvm/llvm-project/blob/main/llvm/include/llvm/BinaryFormat/MachO.h) | `7064899f82f7e7b71fa0edade71526349c30a51e` | upstream-reference/llvm/MachO.h |
| [LLVM MachO.def](https://github.com/llvm/llvm-project/blob/main/llvm/include/llvm/BinaryFormat/MachO.def) | `472f0c52b62e014c83448c69708ce057428e5831` | upstream-reference/llvm/MachO.def |
| [LLVM LICENSE.TXT](https://github.com/llvm/llvm-project/blob/main/llvm/LICENSE.TXT) | `fa6ac540007032cbd0ec772a1c72e6cb5527a4fe` | upstream-reference/llvm/LICENSE.TXT |

Verify locally using `git hash-object upstream-reference/llvm/MachO.h`, etc.
Links to upstream branches are mutable; blob IDs identify the observed content,
not an upstream release or commit. LLVM files are Apache-2.0 WITH LLVM-exception.

## Located but not imported

| Gap | Public reference | Observed blob | Next step |
|---|---|---|---|
| Mach-O object parsing | [LLVM MachOObjectFile.cpp](https://github.com/llvm/llvm-project/blob/main/llvm/lib/Object/MachOObjectFile.cpp) | c08b20aec85e32549ad458a363c13b65cc059fdf | compare bounds and relocation handling; not a drop-in dependency |
| Darwin loader | [Apple dyld MachOAnalyzer.cpp](https://github.com/apple-oss-distributions/dyld/blob/main/common/MachOAnalyzer.cpp) | bdf7f5ee11cccb61a7b083a2894d2e1b41ea483c | APSL-2.0 review; executable mapping, rebasing, binding and fixups |
| Darwin to Linux host APIs | [Darling host API bridge](https://github.com/darlinghq/darling-docs/blob/master/src/internals/calling-host-system-apis.md) | d42ef1126e849766c63d6d347f27dbc3d6938c67 | investigate ABI/runtime boundary; [Darling source](https://github.com/darlinghq/darling) has multiple components/licenses |
| Code-signature metadata | [LIEF CodeSignature.cpp](https://github.com/lief-project/LIEF/blob/main/src/MachO/CodeSignature.cpp) | d05d4f7b21e53728e12c148d439b32b29b66df72 | Apache-2.0 license review; inspection only |

These are independent projects, not missing files from Henric's MacBook.
No proprietary Rosetta, SDK, or macOS runtime binaries were retrieved.

## Original integration

`moonstone_macho.py` accepts a bounded thin baseline ARM64 Mach-O relocatable
object, isolates its single non-relocated instruction section and feeds the
existing Alpha025 checked lifter. Output: portable C, checked IR, conversion
receipt and source SHA-256 receipt. Symbol tables and non-text relocations are
not interpreted; the caller designates the whole section as one integer leaf
and supplies its argument count. Unsupported input fails closed. No execution
is performed by the conversion command.

From this directory:

    python3 -m unittest discover -v
    python3 moonstone_macho.py input.o --args 2 --out fresh-output

Qualification on Linux x86-64: 219 unit tests passed including 6 new tests,
192 truncated synthetic prefixes and 15 malformed field mutations. The
original synthetic add fixture passed 8 native cases at O0/O2. A previously
generated LLVM ARM64 Apple object (source SHA-256
`77a40ab650570fbe66593950969deef12599bf2ea45f588306b0e91f50f769da`)
also passed 8 native cases at O0/O2. That object was from the prior Studio
qualification and is not redistributed here. Native tests execute only these
original fixed add fixtures, not arbitrary binaries. GitHub hosted CI pending.

## Still missing

Universal slices, arm64e/PAC, Mach-O relocations and dyld imports/rebases,
Darwin syscalls/frameworks, general ARM64 ABI including calls, floating point,
flags, loops, full process launch; actual Mac, Steam Deck and Fedora hardware
qualification. Original personal source/archive backups still require a source
transfer and provenance inventory. Full Rust engine and OS boot are not claimed.
