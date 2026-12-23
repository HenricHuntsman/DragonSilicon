# Mac live-source verification — 23 December 2026 AEDT

User-operated read-only Terminal checks were reconciled against the saved archives and GitHub recovery checkpoint.

- Latest Alpha013 source: 5952 archive file matches, zero changed, zero missing, zero added under the audited scope. All 51 modified Rust blobs match the GitHub source manifest.
- Original Mac source: 5949 archive matches, two changed Rust files and one extra restored compiler test. All three SHA-256 digests match the two separately saved Alpha005 Mac evidence ZIPs and the complete Alpha013 archive exactly: checked_memory.rs, checked_memory/tests.rs and stela-compiler/src/target/tests.rs. No additional source changes found in the audited scope.
- All eight substantive live TestReports log SHA-256 hashes match saved Alpha004/005 backups. The six Alpha005 logs are now retained here, with home-account components redacted where present, and original hashes supplied. The two Alpha004 logs were already preserved. Finder metadata is not engineering evidence.
- This verifies source and test evidence, not generated build directories excluded from the source comparison, not a fresh build, and not private Kilo state. The latest Kilo database is newer than the December 22 backup; an updated private backup is still required before removal if retaining session history. No raw session/database contents are published.

The live source audit and original archive checks are independent of the GitHub checkpoint. Do not treat these results as a blanket authorization to erase the borrowed Mac.
