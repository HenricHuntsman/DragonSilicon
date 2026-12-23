# DragonSilicon recovery checkpoint — 22–23 December 2026 (AEDT)

This is a source-preservation branch, not a validated release. The main branch already records Fedora Alpha005–012; no Fedora files, licenses, upstream submodules or CI settings are replaced by this recovery.

## Source provenance

- Compared ZIP entries in the Alpha004 Mac live-source archive and Alpha013Complete.zip against the original ds.tar.gz (research Alpha003).
- All 51 modified Rust files match the baseline Git blobs from both main and the research branch. Alpha004 contains 44 changes; all 44 are byte-identical in Alpha013. Alpha013 adds seven further Rust changes.
- Alpha013All(1).zip shares the same 51 modified files. It lacks the compiler target/tests.rs present in the complete archive and the baseline. We preserve the existing tracked test file and submodule links; a ZIP omission is not a deletion.
- An archive-only Mesa path entry is excluded; no upstream submodule is replaced. Archived file hashes and Git blob manifests are included.
- The source tree here is the exact **modified Rust subset** from Alpha013Complete.zip over current main, not a claim that the entire Mac filesystem or generated binaries are reproduced.

## Historical tests (not rerun here)

| Test stage | Passed | Failed | Ignored |
| --- | ---: | ---: | ---: |
| Dec 22 Mac Alpha004 Rosetta engine (earlier reported run) | 1893 | 23 | 28 |
| Dec 23 Alpha013 baseline full engine | 1903 | 13 | 28 |
| Dec 23 Alpha013 MXCSR candidate full engine | 1910 | 6 | 28 |
| Dec 23 Alpha013 Fix01 verification full engine | 1915 | 1 | 28 |
| Dec 23 Alpha013 Fix02 full engine (saved terminal transcript) | 1916 | 0 | 28 |

The raw Fix01 run's remaining failure was checked_entry_owns_source_and_executes_same_snapshot_domain. The later saved session transcript records that test passing, then the full Fix02 regression reaching 1916 passed, zero failed, 28 ignored in 270.34 s. The archives contain the exact five-line Fix02 source addition relative to Fix01: it conditionally bypasses the native execution assertion for an unsupported wide target on Rosetta. This represents host-capability-aware test coverage, not proof of native wide-target execution, atomicity or identical cross-platform behavior. The raw Final Fix02 log was not archived separately; a minimal sanitized transcript extract and source delta are included. Re-run this checked-out branch independently. Alpha014 Mac compiler log shows 1526 tests started, then ends during environment_free_float_to_integer_matches_the_reference; its isolated conversion log reports running for over 60 seconds. No final compiler success or hang diagnosis is asserted.

The evidence directory contains historical test logs with home-account components redacted. Full original archives are preserved separately. The Python launchers were syntax-parsed, not executed; they document the platform-specific experiments. Fedora Alpha012 boot results are separate work: an ARM64 guest, UART and sample persistence experiment, not a full operating-system boot. No current build, CI or performance claim is made.

## Next verification

1. Check out this branch on each platform; use real host feature detection and preserve architectural semantics.
2. Rerun the outstanding scalable memory case and full engine suite on Rosetta and native Fedora.
3. Reproduce the Alpha014 compiler conversion test with explicit timeout and collect final result.
4. Verify original licenses, dependencies, and submodule checkout. Merge only after reviewed cross-platform regression results.

Private Kilo data, raw conversation/session exports, local credentials, personal files, build outputs and unrelated assets are not included.
