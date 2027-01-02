# Moonstone × DragonSilicon Alpha014 — Digitalis/Berberis adapter

**Scope:** this extends the exact Alpha013 Moonstone lab parent. It is not a full Android OS rebuild, a replacement for the Rust translator, or an integration of proprietary Android/Apple binaries. Digitalis is a separate, opt-in AOSP Android ARM64-to-x86-64 backend; the public Berberis AOSP project documents RISC-V64-to-x86-64. The Digitalis fork includes Berberis framework components. Keep all three evidence lanes separate.

## What was integrated

- Pinned local manifest overlay for a **fresh AOSP android16-qpr2-release** checkout. It replaces only the two projects replaced by the inspected Digitalis manifest and adds the entry and sample projects without agent-instruction linkfiles. All four project revisions are pinned. It does not pin the entire AOSP manifest or assert that current Moonstone Android 17/service ABI is compatible.
- Source preflight checks four clean Git project roots, eight exact implementation resource blob identities, and presence of selected AOSP dependencies. No builds, fetches, syncs or changes to source roots are performed.
- Read-only bundle inventory covers all 74 paths from the pinned ARM64 distribution list, checking machine/type and the bridge's defined visible NativeBridgeItf dynamic symbol. It calculates SHA-256; this is not a signature/trusted checksum or verification of product configs, dependencies, AVB or runtime.
- Native cross-check is the inherited DragonSilicon/Moonstone fixed ARM64 lifter and C rebuild, not Digitalis. The Digitalis runner takes the very same generated ARM64 ELFs; the independent Berberis runner takes a newly authored RV64I write/exit fixture. Both external lanes require explicitly approved native Linux x86-64 runner paths and a trusted SHA-256; passing only the local control never qualifies them. The runner path hash does not establish source-to-binary provenance.
- An original JNI test (Java native method + C source), intended for a future Android native-bridge lab; Java compilation alone is not ART or JNI execution. The actual bridge, NDK, D8 and guest execution require separate qualification.
- The Digitalis source product recipe sets ro.berberis.flags=disable-ir-check, and also enables native bridge executable handling. Do **not** blindly inherit that configuration into an existing Moonstone device. Review validation settings and keep validation enabled for a dedicated disposable product. Do not alter host binfmt, device partitions, verified boot, SELinux, running OS or real hardware.

## Local-first reproducibility

From DragonSilicon root:

```bash
python3 -m unittest discover -s research/moonstone-arm64 -v
LAB=$(mktemp -d "${TMPDIR:-/tmp}/moonstone-digitalis-XXXXXXXX")
python3 research/moonstone-arm64/moonstone_digitalis.py qualify --out "$LAB/qualification"
# Expected exit 2 if optional external runners are missing; inspect report.json.
python3 research/moonstone-arm64/moonstone_digitalis.py manifest > "$LAB/local-manifest.xml"
```

When ready, manually review the generated manifest in a fresh separate AOSP android16-qpr2-release repo checkout; use the same pinned content only if approved. Do not merge this overlay with Digitalis's own manifest (duplicate projects) or sync into an existing Moonstone source tree. The upstream full-product build requires substantial storage/toolchain and dependency closure; this lane does not initiate it. Source checkout must be clean and authorized. Validate before building:

```bash
python3 research/moonstone-arm64/moonstone_digitalis.py preflight --aosp-root "$DIGITALIS_AOSP_ROOT"
python3 research/moonstone-arm64/moonstone_digitalis.py audit --bundle "$TRUSTED_BUNDLE_DIR"
```

Use the Digitalis upstream build instructions for the pinned AOSP source tree and the named target, and store the actual repo manifest -r and build logs. After verifying the runner's build provenance and trusted SHA-256 independently, qualify the exact original fixtures (do not run arbitrary recovery binaries):

```bash
python3 research/moonstone-arm64/moonstone_digitalis.py qualify --out "$LAB/real-runners" \
  --approve-external-runners \
  --digitalis-runner "$DIGITALIS_ARM64_RUNNER" --digitalis-sha256 "$TRUSTED_DIGITALIS_SHA256" \
  --berberis-runner "$AOSP_RISCV64_RUNNER" --berberis-sha256 "$TRUSTED_BERBERIS_SHA256"
```

On native Linux x86-64 the expected runner names are berberis_program_runner_arm64 and berberis_program_runner_riscv64. Omit either lane if unavailable; its status stays blocked. External programs are not executed by default. No guest supplied by the user is runnable by this script. A real passing static fixture is not an Android app, ART, Bionic, HAL or boot pass.

### JNI follow-up

Build the Java class under digitalis-jni with an authorized JDK (Java 8 class target), then use authorized SDK D8 to create DEX; build native_probe.c using an authorized NDK aarch64-linux-android23-clang with -shared -fPIC and verify EM_AARCH64 plus the JNI export with readelf. Put the library in the arm64 guest ABI path of an isolated Android app/test harness; ensure the guest native bridge is actually used, independently establish host x86-64 and guest AArch64, and require MOONSTONE_JNI_RESULT=42. A Java-only or host-native run is not valid native-bridge qualification. The standalone main class is a fixture for that future harness, not a ready APK or a claim that dalvikvm automatically performs bridge routing.

### Local evidence

- 35 exact Alpha013 Python Git blobs verified; 209 inherited tests pass.
- 18 new Python tests; 227 total tests pass on Linux x86-64.
- 66 native x86-64 rebuild/executions from 33 fixed ARM64 functions (O0/O2) pass.
- Generated 33 ARM64 runner fixtures and one RV64I fixture; LLVM 19.1 decoded all 13 RV64I instructions. No RV64 execution.
- JDK compiler module compiled the JNI probe Java class, major 52; the installed compiler rejected --release 8, so fixed source used -source 8 -target 8. D8/ART/NDK unavailable.
- Synthetic x86-64 shared library with a named defined visible symbol verified the artifact checker; it is deliberately **not** a Digitalis native bridge.
- Digitalis and Berberis runners absent in this workspace; both actual execution lanes blocked. No original recovery image/boot or ARM64 application was executed. Pinned AOSP source tree, native bridge libraries, full Rust engine, and all physical target tests remain open.

Upstreams: https://github.com/DigitalisX64/digitalis ; https://github.com/DigitalisX64/platform_frameworks_libs_binary_translation ; https://github.com/DigitalisX64/manifest ; https://android.googlesource.com/platform/frameworks/libs/binary_translation/+/a88c2a7a2d39b0c26caed425b8e9c1a100157881. The pinned Digitalis implementation files inspected explicitly show Apache-2.0 notices; review the full tree and associated artifacts before reuse/redistribution. Neither third-party implementation nor binary was vendored.
