# Moonstone Alpha012 — full guest acceptance remains separate

Alpha012 qualifies owned ELF and raw instruction fixtures. It does not build,
replace or run a recovered Android image. The available Alpha084 Fix01 recovery
kit contains scripts, tests and prior receipts, not the original images,
authorized donor, rebuilt candidate, QEMU, kernel or ramdisk. The actual
Alpha084 candidate assembly and boot must happen on the user's Fedora host.
The previous PID 1 invalid-opcode failure and security service waits cannot
be declared resolved by fixture tests.

Use the verified Moonstone-Alpha084-Fix01 kit already in your Library. Follow
its metadata, EROFS rebuild approval and candidate assembly steps before
attempting QEMU. Do not reuse a failed/partial candidate, mount or flash a
physical device, repurpose real credentials, or change host security settings.
Use the lab's existing unverified-development-only profile only within its
isolated snapshot guest; it is not a signed production recovery.

    cd ~/Moonstone-Alpha084-Fix01
    sha256sum -c SHA256SUMS
    LAB="$HOME/work/moonstone-lab-candidate"
    python3 preflight.py --work "$HOME/work" --candidate-dir "$LAB"
    python3 boot_lab.py \
      "$LAB/eight-lab.raw" "$LAB/lab-candidate.json" \
      "$HOME/work/Moonstone-Alpha057-lab/build/qemu-system-x86_64" \
      "$HOME/work/Moonstone-Alpha079-9I8ZPm7J/arch/x86/boot/bzImage" \
      "$HOME/work/Moonstone-Alpha018-9xzy152o/ramdisk.cpio" \
      "$HOME/work/ms012-boot01" --seconds 240 --lab-unverified

Adjust the paths to your actual verified artifacts. The output directory must
be new. This runs one vCPU with TCG, no NIC, snapshot mode, isolated TPM, and
no real disk. The kit validates candidate/ramdisk digests and records the
QEMU/kernel digests and serial evidence. Do not run alongside heavy builds;
stop if the host becomes unusually hot. If a boot marker appears, independently
run the kit's guest-check script *inside the isolated Android guest* and record
its exit status and output. KeyMint, Keystore2, Gatekeeper, SecureClock and
SharedSecret registration is not functional security qualification.

| Gate | Evidence required |
|---|---|
| Recovery sources | Original, candidate and manifest hashes; EROFS schema approval |
| Kernel + init | Exact kernel and initrd hashes; no panic/illegal opcode; serial second-stage marker |
| Android guest | Serial boot marker AND separate in-guest sys.boot_completed, /data and enforcing SELinux |
| Services | Guest Binder registration; matching KeyMint/Gatekeeper VTS and Keystore CTS results |
| Translation | Actual ARM64 inventory, dependencies, full supported ABI/memory/syscall requirements |
| Platform | Graphics, storage, audio, input, Mac/Rosetta, physical device tests separately |
| Skipped tests | Exact compiled ignored list, platform eligibility, reviewed diagnostics; no blanket unignore |

For evidence review, share result.json, inputs.sha256, serial.log,
command.json, qemu.log, the independent guest-check output and exit
status; redact personal paths or identifiers only as required. A timeout,
cancelled workflow, missing SDK/device, or failed registration remains open,
never passed. Do not use synthetic logs as actual guest evidence.
