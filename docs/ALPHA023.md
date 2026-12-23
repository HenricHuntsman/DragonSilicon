# DragonSilicon 0.6.0-alpha.23 — integration candidate

![DragonSilicon logo](../assets/dragonsilicon-logo.svg)

Experimental Rust cross-architecture binary translation and execution research: ARM64 to x86-64, guest processor state, memory, and OS compatibility.

Local Fedora evidence: Alpha014 engine regression 1,911 passed / 0 failed / 28 ignored; Alpha019 compile-only 442 successful prefixes / 471 probes; Alpha020 BTI build and 11 synchronization tests; Alpha021 thread-register decoder build and 4 tests. These are historical results, not Alpha023 validation. Guarded BTI semantics, TPIDR_EL0 runtime completion, full compiler regression and real Android/macOS execution remain unverified.

Alpha023 introduces the new name and crate identifiers; the rebrand must be built and tested on the current local integration source before release. See [credits](../CREDITS.md) and original NOTICE and LICENSE.

Repository description: Experimental Rust ARM64-to-x86-64 translation, guest execution and OS compatibility research by DragonHub; independent continuation of Stela.
