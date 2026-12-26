# DragonSilicon — Christmas engineering checkpoint

26 December 2026 (AEDT). Research documentation only; this does not change the source release or assert macOS/Android compatibility.

## Evidence by environment

- Public main before this note: [2db4c78](https://github.com/HenricHuntsman/DragonSilicon/commit/2db4c78a29f7eb5b97c0aa679af5b6ea7c9f2e29), Fedora Alpha005–012 test and storage notes.
- Separate [December 22–23 recovery branch](https://github.com/HenricHuntsman/DragonSilicon/tree/recovery/2026-12-22-23) preserves the Mac checkpoint. Historical Rosetta engine Fix02: 1,916 passed, zero failed, 28 ignored; unsupported wide-target assertion bypass means this is not native target execution proof. Fedora historical Alpha005 engine: 1,911 passed, zero failed, 28 ignored.
- Local Alpha024 Fix01, as recorded 24 December: cargo check completed; 27 CLI tests and 4 compiler thread tests reported passing (31 scoped tests; not a complete regression). Earlier command pipelines masked exit statuses, so use the test summaries and rerun with unmasked statuses.
- Later 24 December staged DragonXKilo Alpha008 run records exit 0 for cargo check, CLI build, CLI tests, compiler thread tests, version and a direct compile-block probe. This does not establish execution of a complete guest program or the entire compiler/engine suite.
- Earlier Alpha023 workflow tests reported 9 passed and 2 failed; specifically TPIDR_EL0 invalid encoding and MRS/MSR round-trip. The later scoped results are not evidence that both old workflow failures were resolved.

## Acceptance gates

1. Preserve the Mac and Fedora backups independently and review the exact Alpha024 source diff and manifest before publishing source.
2. Repeat full compiler/engine and workflow tests with actual exit status and explicit skip/ignore counts. Verify TPIDR_EL0 and BTI behavior, PC/SP mapping and alignment.
3. Use known restricted ARM64 fixtures and compare against reference execution; record stop reason, state and registers. Android process loading, Bionic/Binder, ELF relocations and guest boot are separate gates.
4. Keep prior Stela history, credits and license. No new source release or physical machine compatibility claim is made by this note.
