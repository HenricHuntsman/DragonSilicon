# Fedora lab notes · Alpha005–012

These are results reported from local runs on 22 December 2026. The Alpha numbers identify experiments. They do not imply that their harnesses or changes are in the default branch.

| Experiment | Observed result |
|---|---|
| 005 | 41 stela-dev tests passed. Source archive integrity checked. |
| 006 Fix01 | Three ARM64 addition cases agreed with QEMU. |
| 007 | Eight cases agreed with QEMU and Python, including two 64-byte memory comparisons. |
| 008 | Release build matched 12 reference cases. QEMU had lower median wall times at one million loop iterations. |
| 009 | 18 cases matched. A ten-million-iteration integer loop produced mixed results across 12 rounds per cache condition. |
| 010 | ARM64 test kernel reached UART with MMU enabled under x86 UEFI and QEMU TCG. Exit 33 indicated expected idle. |
| 011 | Interactive serial commands changed and read a scratch cell. Guest returned to idle. |
| 012 | Four text files matched across two QEMU processes. A scratch cell set to seven reset to zero. |

## Timing context

Ryzen 5 5600XT, Fedora x86-64, kernel 7.3.9-300.fc45.x86_64, QEMU 11.1.3. Alpha009 used 16 MUL/ADD pairs per trip plus a decrement and branch. End-to-end times include startup, translation and output.

| DragonSilicon cache | Alpha009 median | QEMU median | Alpha009 paired wins |
|---|---:|---:|---:|
| Fresh | 140.569 ms | 140.789 ms | 5/12 |
| Reused | 140.208 ms | 140.747 ms | 8/12 |

Neither sample reached the 75% paired agreement threshold. QEMU started fresh each time.

## Limits

The Alpha012 volume supports 32 short text files of up to 80 printable ASCII characters each. These tests did not demonstrate a general filesystem, native hardware boot, Android or macOS startup, or accelerated graphics.
