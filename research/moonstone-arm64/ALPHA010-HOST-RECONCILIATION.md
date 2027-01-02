# DragonSilicon Alpha010 — host qualification and 45-path reconciliation

Date: 2 January 2027 AEDT. Exact parent: Alpha009 Fix01
`f339fc437d43ffe82ef300c0e064e48d96c37258` (draft PR #12).
Original recovery `421128eae5640a8cff9700b702da012fd9e61b72`.
No merge to main and no hardware writes.

## Review outcome

All 45 remaining paths have individually reconciled exact current/recovery Git
blob identities. Ten current source paths contain forward changes; 35 retain the
newer source because their old delta only adds architecture/OS test exclusions.
This is a source review, not a claim that 45 sources were rewritten or all
runtime semantics work. Including six previously advanced paths, sixteen of
51 legacy paths have modernization candidates, and 35 preserve the newer
source with qualification still required. The exact new register records every
path, before/recovery/after object ID, reason and intended qualification lane.

- Driver clock: keep calibrated x86 TSC and platform-injected counter; provide
  explicit monotonic nanoseconds only in hosted non-x86 test-support builds.
  Do not introduce the older silent zero counter. The peer card fixture now
  reads the same Clock as the driver. Production non-x86 needs its own
  calibrated counter, not the hosted fixture.
- Native execution: only Linux x86 tests may use the explicit SIGILL models;
  elsewhere actual CPU capability determines admission. Non-x86 cannot admit
  the emitted x86-64 mapping. Isolate the named native-only DSB/event/context
  fixture paths, keeping other machine and memory assertions enabled.
- Checked-memory literal tests: a missing atomic-load16 capability may take
  only the exact typed unsupported-finalization path with unchanged guest
  state. Capable hosts still must complete the original exact assertions.
- SME/SVE: typed host refusal can run a separate compile-only recipe without
  changing or installing it on the actual machine. Native preparations,
  modeled compilations and guest-undefined outcomes have distinct counters;
  add an independent wide-recipe compile check without weakening the existing
  native process-memory assertions.
- Independent Rust integration tests cover arithmetic byte generation,
  checked-memory compiler metadata, invalid input, memory-policy boundaries,
  cache preparation without execution evidence and explicit non-x86 refusal.
- A new workflow has four actual-host portable lanes (Linux x86-64, Windows
  x86-64, Linux ARM64, macOS ARM64), separate Linux x86 native/model suites and
  a confirmed Rosetta x86-64 lane. It must fail if the expected process
  architecture or translated state cannot be verified. Existing general CI
  and the QEMU translation lab remain unchanged.

## Local qualification

- 45/45 exact Git index source identities; 90/90 original/recovery blob
  identities matched archived sources before the change.
- 170/170 Python tests, including seven register regressions (no skips).
- 12/12 trusted GCC source rebuild comparisons; 26/26 typed IR native comparisons.
- Python bytecode compilation, YAML parse and whitespace checks passed.
- Rust / rustfmt / QEMU / actual Mac and ARM64 hosts were unavailable in the
  local workspace. New Rust source changes and workflow tests require hosted
  results. A parse/check of workflow configuration is not compilation.

Parent Fix01: general format, Windows/Linux Rust Clippy and tests, and
Windows/Linux portable input checks succeeded; macOS remained queued at the
time of review (run 53269620927); dedicated translation run 53269620866 was
still in progress. Prior separate Alpha009 translation run 53267167894
completed successfully. These parent results are not Alpha010 passes.

## Run on a trusted full checkout

```sh
python3 research/moonstone-arm64/moonstone_legacy_audit.py --root .
python3 -m unittest discover -s research/moonstone-arm64 -v
cargo fmt --all -- --check
cargo test --locked -p stela-compiler --test alpha010_portable
cargo test --locked -p stela-engine --test alpha010_portable
cargo test --locked -p stela-driver-base --lib test_clock::tests
```

On x86-64 Linux, continue full compiler/engine/driver suites and the separate
trusted QEMU lab. On native ARM64, compiler output is data only: this engine
emits x86-64 machine code and has no native ARM64 execution backend. On Apple
Silicon, translated x86 process evidence is Rosetta evidence, not ARM native
execution. Android Bionic/TLS, Binder/HAL, real images, physical hardware and
complete OS boot remain open. Do not claim them from synthetic results.

### Fix01: hosted formatting correction

Alpha010 initial run 53271351857: Linux and Windows portable input jobs
passed; rustfmt failed on the portable compiler integration test and scalable
test match layout. Fix01 applies the exact logged formatting changes, refreshes
the one affected legacy Git blob identity, and reruns the local checks.
New hosted Rust and actual ARM/Mac results remain separate from the initial run.
