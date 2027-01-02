#!/usr/bin/env python3
"""Read-only host capability receipt; presence is not runtime qualification."""
from __future__ import annotations

import json
import os
import platform
import shutil
import struct
import subprocess
import sys

TOOLS = ("rustc", "cargo", "clang", "cc", "gcc", "cmake", "ninja",
         "llvm-objcopy", "qemu-aarch64", "qemu-arm", "adb")


def normalise_machine(machine):
    value = machine.strip().lower()
    return {"amd64": "x86_64", "x86_64": "x86_64", "arm64": "aarch64",
            "aarch64": "aarch64", "i386": "x86", "i686": "x86",
            "x86": "x86", "armv7l": "arm", "armv7": "arm"}.get(value, "other_or_unknown")


def rosetta_status(system):
    if system != "Darwin":
        return "not_applicable"
    # Only this fixed read-only sysctl is run; do not execute discovered tools.
    try:
        proc = subprocess.run(["/usr/sbin/sysctl", "-in", "sysctl.proc_translated"],
                              capture_output=True, text=True, timeout=3, check=False)
    except (OSError, subprocess.TimeoutExpired):
        return "unknown"
    if proc.returncode == 0:
        return {"1": "translated", "0": "not_translated"}.get(proc.stdout.strip(), "unknown")
    return "unknown"


def snapshot():
    system, machine = platform.system(), platform.machine()
    return {
        "schema": "dragonsilicon-host-capabilities-v1",
        "system_reported": system, "machine_reported": machine,
        "architecture_family": normalise_machine(machine),
        "python_pointer_bits": struct.calcsize("P") * 8,
        "python_version": platform.python_version(),
        "python_implementation": platform.python_implementation(),
        "rosetta_status": rosetta_status(system),
        "tool_path_presence": {tool: bool(shutil.which(tool)) for tool in TOOLS},
        "nofollow_flag_available": hasattr(os, "O_NOFOLLOW"),
        "native_guest_execution_verified": False,
        "toolchain_execution_verified": False,
        "physical_device_qualified": False,
        "cross_compiler_qualified": False,
        "note": "OS/process identity and PATH observations only; no tool installation or device changes.",
    }


if __name__ == "__main__":
    print(json.dumps(snapshot(), indent=2, sort_keys=True))
    sys.exit(0)
