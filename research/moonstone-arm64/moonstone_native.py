#!/usr/bin/env python3
"""Native SVC trap/resume qualification of internally generated ARM64 fixtures.

The underlying raw engine is not a sandbox. No arbitrary ELF or user-supplied
code path is accepted by this module; all instructions are fixed arithmetic,
branches, register moves and SVC, without guest native memory operations.
The process service handles traps in reference memory only.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
from pathlib import Path

from moonstone_lab import (ENTRY, FIXTURES, EXIT_WRAPPER, ElfError, add, make_elf,
                           movz, require, run_command, sha, words)
from moonstone_process import Process, MASK64, SVC0

SVC_WORD = 0xd4000001


def fixture_cases():
    # Each expected trap is (offset from entry, syscall number, incoming X0,
    # expected service result). Negative errno is represented in X0 as u64.
    for name, (encoding, expected) in FIXTURES.items():
        body = words(encoding)
        yield name, body, expected, [(len(body)+4, 93, expected, 0)]
    # Independently isolate the descriptor error from the pointer error.
    # MOVZ X1,#0x40,LSL#16; ADD X1,X1,#0x100 -> readable ELF entry.
    require(ENTRY == 0x400100, "fixture address encoding changed")
    pointer = [0xD2A00801, add(1, 1, 0x100)]
    # MOVN X0,#0 gives -1, not a potentially inherited descriptor.
    body = words([0x92800000, *pointer, movz(2, 1), movz(8, 64),
                  SVC_WORD, add(0, 0, 51)])
    yield "resume_ebadf", body, 42, [(20, 64, MASK64, -9), (len(body)+4, 93, 42, 0)]
    # Valid stdout and invalid pointer: EFAULT, separate from EBADF.
    body = words([movz(0, 1), movz(1, 0), movz(2, 1), movz(8, 64),
                  SVC_WORD, add(0, 0, 56)])
    yield "resume_efault", body, 42, [(16, 64, 1, -14), (len(body)+4, 93, 42, 0)]
    # Valid descriptor and readable pointer; first byte of MOVZ X0,#1 is ASCII space.
    body = words([movz(0, 1), *pointer, movz(2, 1), movz(8, 64),
                  SVC_WORD, add(0, 0, 41)])
    require(body[:1] == b" ", "fixture stdout byte changed")
    yield "resume_write", body, 42, [(20, 64, 1, 1), (len(body)+4, 93, 42, 0)]
    body = words([movz(8, 65535), SVC_WORD, add(0, 0, 55)])
    yield "resume_enosys", body, 17, [(4, 65535, 0, -38), (len(body)+4, 93, 17, 0)]


WRITE_ARGS = {"resume_ebadf": (ENTRY, 1), "resume_efault": (0, 1),
              "resume_write": (ENTRY, 1)}
STDOUT = {"resume_write": " "}


def uint(value, width=64):
    return type(value) is int and 0 <= value < 1 << width


def check_registers(state):
    require(isinstance(state, dict) and set(state) == {"x", "sp", "nzcv", "v", "fpcr", "fpsr"},
            "unexpected native register schema")
    require(isinstance(state["x"], list) and len(state["x"]) == 31 and all(uint(v) for v in state["x"]),
            "invalid native X registers")
    require(uint(state["sp"]) and uint(state["nzcv"], 32) and state["nzcv"] & ~0xf0000000 == 0,
            "invalid native SP or NZCV")
    require(uint(state["fpcr"], 32) and uint(state["fpsr"], 32), "invalid native FP status")
    require(isinstance(state["v"], list) and len(state["v"]) == 32 and
            all(isinstance(q, list) and len(q) == 2 and all(uint(v) for v in q) for q in state["v"]),
            "invalid native vector state")


def check_trap(report, payload, expected_pc, syscall, incoming_x0, sp, write_args=None):
    require(report.get("kind") == "native_block_run" and report.get("source_sha256") == sha(payload)
            and report.get("guest_base") == ENTRY, "native trap source identity mismatch")
    require(report.get("pc") == expected_pc, "wrong native trap PC")
    require(payload[expected_pc-ENTRY:expected_pc-ENTRY+4] == SVC0, "trap PC is not generated SVC #0")
    outcome = report.get("outcome", {})
    reason = outcome.get("reason", {})
    require(reason.get("kind") == "synchronous_trap" and outcome.get("blocks_executed", 0) > 0,
            "native execution did not stop at a synchronous trap")
    trap = reason.get("trap", {})
    require(trap.get("kind") == "supervisor_call" and trap.get("immediate") == 0 and
            trap.get("instruction_pc") == expected_pc and trap.get("exception_return_pc") == expected_pc+4,
            "native SVC trap metadata mismatch")
    state = report.get("state")
    check_registers(state)
    require(state["sp"] == sp and state["x"][8] == syscall and state["x"][0] == incoming_x0,
            "native syscall register/stack mismatch")
    if write_args is not None:
        require(syscall == 64 and tuple(state["x"][1:3]) == write_args,
                "native write pointer/count mismatch")
    require(report.get("complete_binary_verified") is False, "unexpected whole binary claim")
    return state


def run_case(name, body, expected, traps, engine, qemu, case):
    require(any((name, body, expected, traps) == row for row in fixture_cases()),
            "not an internally generated fixture")
    case.mkdir()
    elf = make_elf(body)
    payload = body + EXIT_WRAPPER
    proc = Process.bootstrap(elf)
    require(proc.memory.read(ENTRY, len(payload), 1, True) == payload, "loaded fixture bytes mismatch")
    elf_path, raw = case/"fixture.elf", case/"fixture.arm64"
    elf_path.write_bytes(elf)
    elf_path.chmod(0o700)
    raw.write_bytes(payload)
    reference = run_command([qemu, str(elf_path)], case)
    row = {"name": name, "expected_exit": expected, "elf_sha256": sha(elf),
           "payload_sha256": sha(payload), "qemu": reference, "native_traps": [], "status": "failed"}
    try:
        require(reference["exit_code"] == expected,
                f"QEMU exit mismatch: expected {expected}, got {reference['exit_code']}")
        require(reference["stdout"] == STDOUT.get(name, "") and reference["stderr"] == "",
                "QEMU fixture output mismatch")
        # The SP is just a register value here: the fixed generated code never
        # accesses guest memory or native host stack addresses.
        state = {"x": [0]*31, "sp": proc.sp, "nzcv": 0, "v": [[0,0] for _ in range(32)],
                 "fpcr": 0, "fpsr": 0}
        for i, (offset, syscall, incoming, service_result) in enumerate(traps):
            state_file = case/f"state-{i}.json"
            state_file.write_text(json.dumps(state))
            start_pc = proc.pc
            execution = run_command([str(engine), "run-blocks", str(raw), "--guest-base", hex(ENTRY),
                                     "--entry", hex(start_pc), "--state", str(state_file),
                                     "--block-budget", "100", "--cache-dir", str(case/"cache")], case)
            receipt = {"entry_pc": start_pc, "execution": execution}
            row["native_traps"].append(receipt)
            require(execution["exit_code"] == 0,
                    "native trap run failed: " + execution["stderr"][-1000:].strip())
            report = json.loads(execution["stdout"])
            native_state = check_trap(report, payload, ENTRY+offset, syscall, incoming, proc.sp,
                                      WRITE_ARGS.get(name) if syscall == 64 else None)
            proc.pc = report["pc"]
            proc.registers = list(native_state["x"])
            result = proc.dispatch_svc()
            require(result == service_result and proc.pc == ENTRY+offset+4,
                    "reference syscall return or resume PC mismatch")
            receipt["service_return"] = result
            receipt["resume_pc"] = proc.pc
            # Only the reference service's X0 changes; all architecture state
            # from the actual native run is passed into the next invocation.
            state = {**native_state, "x": list(proc.registers)}
        require(proc.exit_status == expected and proc.exit_status == reference["exit_code"],
                "final reference/native/QEMU exit result mismatch")
        require(bytes(proc.stdout) == reference["stdout"].encode("ascii") and
                bytes(proc.stderr) == reference["stderr"].encode("ascii"),
                "reference/native/QEMU output mismatch")
        row["handoff"] = proc.report(elf)
        row["native_x8_verified"] = True
        row["native_resume_count"] = len(traps)-1
        row["status"] = "passed"
    except (OSError, ValueError, KeyError, IndexError, TypeError, subprocess.TimeoutExpired) as exc:
        row["error"] = str(exc)
    return row


def qualify(engine, qemu, out):
    require(platform.machine() in ("x86_64", "AMD64"), "requires x86-64 host")
    require(engine.is_file() and os.access(engine, os.X_OK), "missing executable stela-dev")
    qemu = shutil.which(qemu)
    require(qemu is not None, "missing qemu-aarch64")
    qemu = str(Path(qemu).resolve())
    out.mkdir(parents=True, exist_ok=False)
    rows = []
    for name, body, expected, traps in fixture_cases():
        try:
            row = run_case(name, body, expected, traps, engine, qemu, out/name)
        except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
            row = {"name": name, "status": "failed", "error": str(exc)}
        rows.append(row)
        print(name+": "+row["status"]+(f" ({row.get('error')})" if row["status"] != "passed" else ""), flush=True)
        if row["status"] == "failed":
            # Generated fixture receipts only; expose the actual mismatching
            # PC/trap/register values without dumping unrelated execution data.
            for receipt in row.get("native_traps", []):
                execution = receipt.get("execution", {})
                try:
                    observed = json.loads(execution.get("stdout", ""))
                    state = observed.get("state", {})
                    registers = state.get("x", [])
                    diagnostic = {"entry_pc":receipt.get("entry_pc"),"pc":observed.get("pc"),
                                  "reason":observed.get("outcome",{}).get("reason"),
                                  "x0":registers[0] if len(registers)>0 else None,
                                  "x8":registers[8] if len(registers)>8 else None,
                                  "sp":state.get("sp"),"nzcv":state.get("nzcv")}
                    print("  synthetic native receipt: "+json.dumps(diagnostic), flush=True)
                except (ValueError, TypeError, AttributeError, IndexError):
                    pass
    passed = sum(row["status"] == "passed" for row in rows)
    report = {"kind": "moonstone_native_svc_resume_qualification", "passed": passed,
              "failed": len(rows)-passed, "android_compatible": False,
              "arbitrary_native_execution_supported": False, "cases": rows}
    (out/"qualification.json").write_text(json.dumps(report, indent=2)+"\n")
    return int(passed != len(rows))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", type=Path, required=True)
    parser.add_argument("--qemu", default="qemu-aarch64")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    try:
        return qualify(args.engine.resolve(), args.qemu, args.out.resolve())
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
