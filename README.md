<h1 align="center"><img src="assets/dragonsilicon-logo.svg" width="112" alt="DragonSilicon"><br>DragonSilicon</h1>

<p align="center"><strong>0.6.0-alpha.23 — rebrand candidate</strong><br>ARM64 → x86-64 · Guest execution · DragonHub</p>

> Alpha023 is a development candidate, not a verified release. See [current status](docs/ALPHA023.md) and [credits](CREDITS.md). The historical Alpha003 research notes below remain for continuity; their version and test results describe earlier revisions, not the Alpha023 candidate.


<p align="center">
  <a href="https://github.com/HenricHuntsman/DragonSilicon/pull/2">Current development</a> ·
  <a href="https://github.com/HenricHuntsman/DragonSilicon/issues">Issues</a> ·
  <a href="https://github.com/HenricHuntsman/DragonSilicon/releases">Releases</a> ·
  <a href="LICENSE">License</a>
</p>

[Fedora lab notes · Alpha005–012](docs/fedora-alpha012.md) cover the local ARM64 tests, UART console and two-boot storage check.

**An independent DragonHub research continuation of Stela**, with the original source history and GPL-2.0-or-later attribution preserved.

The inherited architecture is a translation-based Apple Silicon layer for x86-64 PCs. It is a UEFI boot
program with an arm64-to-x86-64 translator, a Metal driver for NVIDIA GPUs and
a model of Apple silicon hardware. Stela currently presents itself as an M2 Mac mini.

> [!WARNING]
> DragonSilicon is experimental. No new bootable binary or successful x86-64 macOS boot has been independently verified by this fork. The inherited Stela architecture and hardware requirements below are not a new compatibility guarantee.

## Project dashboard

| Component | Last reported research evidence |
|---|---|
| Native reference environment | Apple M2, ARM64 macOS; Rust 1.99.1 |
| Format library | 115 passed, 0 failed |
| Loader library | 368 passed, 0 failed, 10 ignored |
| Compiler library | Native debug build succeeded; lib-test compilation blocked (48 errors) |
| Execution engine | Native debug build succeeded; lib-test compilation blocked (31 errors) |
| Installer CLI | Native macOS debug build and help/status invocation verified in local log |
| OverSeen audit | Ten ignored test prerequisites identified; FAT32 writer and UEFI build path located |
| Restore-image extraction | Tooling identified; real extraction not yet verified |
| x86-64 UEFI boot | Not independently verified |
| Artifact recovery and publishing | Candidate tools on the Alpha 003 branch |

The **483 passing tests** are inherited native library tests reported in the local development session, not a claim that a new DragonSilicon distribution or its translator is production-ready. See [Alpha 003 evidence and limitations](https://github.com/HenricHuntsman/DragonSilicon/blob/research/dragon-silicon-alpha-003/docs/dragon-silicon/ALPHA-003.md).

## DragonSilicon development

**Project identity:** DragonSilicon — Apple Silicon translation research under DragonHub.

**Current research version:** Alpha 003 (draft validation branch). Original Stela code and workspace version 0.5.0 remain intact. Crate names and executable names are retained during the research phase to avoid breaking the build. The original icon is preserved in the assets directory as part of the project's heritage.

| Research stage | Status |
|---|---|
| Alpha 001 — source recovery | Baseline preserved |
| Alpha 002 — architecture and tooling | Published on main |
| Alpha 003 — native library validation and artifact recovery | [Draft PR #2](https://github.com/HenricHuntsman/DragonSilicon/pull/2) |
| Alpha 004 — restore-image extraction | Planned |
| Alpha 005 — translation validation | Planned |

The local Apple Silicon reference session reported 115 format-library tests and 368 loader-library tests passing, with 10 ignored and no failures in those two suites. The compiler and engine native library builds succeeded, but their lib-test builds reported 48 and 31 compilation errors. Some diagnostics indicate x86-64-specific execution tests on the ARM64 reference host. The full UEFI build was requested in the 13:29 AEDT session, with no result supplied. Instruction translation and UEFI boot verification remain pending. The precise test revision and independent process exit codes still need capture.

- [Alpha 002 research notes](docs/dragon-silicon/ALPHA-002.md)
- [Alpha 003 development and test evidence](https://github.com/HenricHuntsman/DragonSilicon/pull/2)
- [OverSeen 001 — dependency and portable boot audit](https://github.com/HenricHuntsman/DragonSilicon/blob/research/dragon-silicon-alpha-003/docs/dragon-silicon/OVERSEEN-001.md)
- [OverSeen 002 — UEFI build checkpoint](https://github.com/HenricHuntsman/DragonSilicon/blob/research/dragon-silicon-alpha-003/docs/dragon-silicon/OVERSEEN-002.md)
- [Preserved Stela baseline](https://github.com/HenricHuntsman/DragonSilicon/commit/dc33db43f057d8563ce976a38afdd35de999ea22)

## Heritage and research boundaries

DragonSilicon builds on the work of the original Stela contributors (original repository: [tylertms/Stela](https://github.com/tylertms/Stela)). This is an independent continuation, not an official upstream or Apple-endorsed project. The original LICENSE, NOTICE, third-party notices and Git history remain in place. Keep proprietary Apple firmware and private machine identifiers local; follow applicable software licenses.

Use the research verification checklist before attempting installation. Initial diagnostics must not erase or repartition physical disks. No new executable release has been published by DragonSilicon.

## Start here — research checkout

For existing local Stela clones, keep your files and history. From the existing checkout, inspect the remote and working tree first:

```sh
git remote -v
git status --short
```

If origin points to the former HenricHuntsman/Stela fork, update only that remote:

```sh
git remote set-url origin https://github.com/HenricHuntsman/DragonSilicon.git
git fetch origin
```

The local directory does not need to be renamed. For a new checkout:

```sh
git clone --depth=1 https://github.com/HenricHuntsman/DragonSilicon.git
cd DragonSilicon
```

For the current experimental tools and test evidence, see [Alpha 003 research branch](https://github.com/HenricHuntsman/DragonSilicon/tree/research/dragon-silicon-alpha-003/docs/dragon-silicon) and [PR #2](https://github.com/HenricHuntsman/DragonSilicon/pull/2). These tools are not yet merged. Run scoped native library tests before attempting a full distribution build. No proprietary firmware or private session databases should be committed.

## Translator

An ahead-of-time and just-in-time compiler translates arm64e code to x86-64.
It covers more than 3,000 AArch64 instruction encodings, maps guest registers
to host registers and caches translated code.

## NVIDIA driver

The Metal driver compiles AIR, Metal's shader IR, directly to NIR, Mesa's IR,
and supports the Metal3 and Apple7 GPU families.

## Hardware requirements

| Part | Requirement |
|---|---|
| CPU | Intel or AMD x86-64-v2 (Intel Nehalem, AMD Bulldozer or newer). AVX2 and AVX-512 are used when present. |
| Memory | 8 GB or more. |
| Firmware | 64-bit UEFI with Secure Boot off. |
| GPU | NVIDIA GeForce GTX 16 or RTX 20, 30, 40 or 50 series. |
| Disk | NVMe, or SATA in AHCI mode. 60 GB or more for macOS: a GPT partition or a whole disk to erase. |
| USB stick | 8 GB for the Online installer, 32 GB for the Offline installer. |
| Ethernet | Intel I225, I226, I210, I211, I350, 82574L, 82575, 82576, 82579, 82580, I217, I218, I219.<br>Realtek RTL8111, RTL8168, RTL8169, RTL8411, RTL8125, RTL8126, Killer E2600, E3000.<br>Broadcom BCM5720, BCM5761, BCM5762.<br>Aquantia AQC100, AQC107, AQC108, AQC109, AQC111, AQC112, AQC113, AQC114, AQC115C, AQC116C.<br>Qualcomm Atheros AR8131, AR8132, AR8151, AR8152, AR8161, AR8162, AR8171, AR8172, Killer E2200, E2400, E2500.<br>USB: Realtek RTL8152, RTL8153, RTL8156, ASIX AX88179, AX88178A, AX88772, CDC ECM and NCM. |
| Wi-Fi | None currently supported. |
| Bluetooth | None currently supported. |
| Audio | None currently supported. |
| USB | xHCI (USB 3) and EHCI controllers, hubs, USB disks. |
| Input | USB keyboards and mice. PS/2 keyboards, mice and Synaptics or Elantech touchpads. |

## Historical Stela installation instructions

The following instructions describe the inherited Stela workflow, not a verified DragonSilicon release. Upstream downloads may be unavailable. Do not use these commands for initial research or on a disk containing valuable data.

1. Download `stela` from the
   [releases page](https://github.com/tylertms/Stela/releases).
2. Run `sudo ./stela` (Linux, macOS) or double-click `stela.exe`
   (Windows).
3. Choose the USB stick and the installer, then confirm. This erases the USB
   stick.
4. Boot the PC from the USB stick.

## Historical Stela update instructions

Download the new `stela`, plug the USB stick in and run:

```sh
sudo ./stela update
```

On Windows, open Terminal with Run as administrator and run:

```
.\stela.exe update
```

## Historical Stela boot-log instructions

If Stela does not work, plug the USB stick into any computer with `stela` and
save the boot log. Review and redact a copy of `log.txt` before including it in a [DragonSilicon issue](https://github.com/HenricHuntsman/DragonSilicon/issues). Do not publish credentials, private identifiers or proprietary firmware. Save it before you
start Stela again many times: the log keeps the start of each of the last
eight boots, but only the latest part of a long run.

```sh
sudo ./stela log --output log.txt
```

On Windows, open Terminal with Run as administrator and run:

```
.\stela.exe log --output log.txt
```

## Build

You need [Rust](https://rustup.rs), git, Python 3.10 or newer, and LLVM 21,
22 or 23 with Clang, LLD and libclang. On macOS, Xcode's Apple clang 21 or
newer also works.

```sh
git clone https://github.com/HenricHuntsman/DragonSilicon.git
cd DragonSilicon
cargo xtask dist
```

This writes `target/release/stela`. The first build fetches and compiles
Linux, Mesa and LLVM sources and takes a long time.

## Legal

Stela contains no Apple software. You are responsible for following Apple's
software license agreement and terms of use.

Stela's code is GPL-2.0-or-later. See [LICENSE](LICENSE) and [NOTICE](NOTICE).

## Community and contributions

Use the [DragonSilicon issue tracker](https://github.com/HenricHuntsman/DragonSilicon/issues) for reproducible bugs, proposals and test evidence. Use [pull requests](https://github.com/HenricHuntsman/DragonSilicon/pulls) for reviewable changes; keep original attribution and licenses intact.

When reporting a result, include the Git revision, host architecture, compiler/toolchain, relevant command, exit status and pass/fail counts. Redact private logs and keep Apple payloads local.

Historical Stela community link: [Discord](https://discord.gg/aSkwrJEMYc) (availability and affiliation with DragonSilicon are not established).
