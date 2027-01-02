# Independent upstream qualification — 2027-01-02

This complements the source survey with executable, small-scope independent oracles. It generates an original 13-instruction Linux AArch64 ELF with one arithmetic result and write/exit syscalls; it does not execute any imported operating system image or arbitrary binary. No installations, network requests, dependencies, source vendoring, or changes to the DragonSilicon engine are performed.

| Lane | Evidence required |
| --- | --- |
| LLVM | Decode the 13 fixed words at the expected addresses and instruction sizes |
| Capstone | Independently decode the same words |
| LIEF | Inspect the generated ELF machine, entrypoint and segment count |
| QEMU user | Exit 0 and exact little-endian uint64 value 13 on stdout |

Run from repository root with Python 3.10+:

```sh
python3 -m unittest discover -s research/upstream-readiness -v
python3 research/upstream-readiness/oracle.py --out oracle-inventory
# Only after inspecting and trusting installed tools; use a fresh output directory.
python3 research/upstream-readiness/oracle.py --out oracle-evidence --approve-installed-tools --llvm-library /absolute/path/to/libLLVM.so
```

The inventory-only command creates the fixed specimen but does not load libraries or launch external tools. The second command accepts only the fixed specimen; use a trusted PATH and authorized installed libraries. Missing dependencies and non-approval exit 2, actual failure exits 1, four scoped passes exit 0. Output directories must be new. JSON preserves per-lane status.

Local evidence (Linux x86_64, 2027-01-02): 9 unit tests passed; installed LLVM 19 decoded all 13 instructions (addresses, lengths and accepted mnemonic aliases). Capstone, LIEF and QEMU were not installed; overall qualification incomplete. Decoder agreement is not operand correctness, engine equivalence, or execution proof.

See upstreams.json for research references and license caveats. FEX targets the opposite translation direction; Darling addresses Darwin runtime interfaces; osxcross builds for Darwin using a separately authorized SDK. None is Apple Rosetta, and none is assumed to provide Linux ARM64-to-x86 Darwin binary execution. Archived Dynarmic is a reference, not a new runtime dependency. Follow-up: connect these fixtures to DragonSilicon's actual translation path, compare architectural state and ABI effects, add versioned ELF relocation/TLS fixtures, then verify Mach-O/Darwin ABI separately on legitimate platform hosts. 
