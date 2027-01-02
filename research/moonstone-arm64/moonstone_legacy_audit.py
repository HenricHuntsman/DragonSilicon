#!/usr/bin/env python3
"""Read-only Alpha010 exact blob reconciliation; not an execution receipt."""
from __future__ import annotations

import argparse
import csv
import json
import re
import subprocess
from collections import Counter
from pathlib import Path, PurePosixPath

REGISTER = Path(__file__).with_name("alpha010-legacy-register.csv")
HASH = re.compile("[0-9a-f]{40}")
STATUSES = {"modernized_candidate", "retained_current"}


def read_register(path, expected_count=45):
    with Path(path).open(newline="", encoding="utf-8") as source:
        rows = list(csv.DictReader(source))
    if len(rows) != expected_count:
        raise ValueError("incorrect path count")
    seen = set()
    for row in rows:
        p = PurePosixPath(row["path"])
        if (not row["path"].startswith("crates/") or p.suffix != ".rs"
                or p.is_absolute() or ".." in p.parts or str(p) != row["path"]
                or row["path"] in seen):
            raise ValueError("invalid or duplicate Rust path")
        seen.add(row["path"])
        for key in ("alpha009_blob", "recovery_blob", "alpha010_blob"):
            if not HASH.fullmatch(row[key]):
                raise ValueError("invalid Git blob identity")
        status = row["disposition"]
        if status not in STATUSES:
            raise ValueError("invalid disposition")
        if (row["alpha009_blob"] != row["alpha010_blob"]) != (status == "modernized_candidate"):
            raise ValueError("disposition conflicts with source identity")
        if not row["lane"].strip() or not row["reason"].strip():
            raise ValueError("missing review reason")
    return rows


def git_blob(root, path):
    # Read the Git index object: exact binary source identity even when the
    # working copy uses a different platform's newline convention.
    value = subprocess.run(["git", "-C", str(root), "rev-parse", "--verify", ":" + path],
                           check=True, capture_output=True, text=True, timeout=10)
    return value.stdout.strip()


def audit(root, rows, reader=git_blob):
    failures = []
    for row in rows:
        try:
            actual = reader(root, row["path"])
        except (OSError, subprocess.SubprocessError) as error:
            failures.append({"path": row["path"], "reason": type(error).__name__})
            continue
        if actual != row["alpha010_blob"]:
            failures.append({"path": row["path"], "expected": row["alpha010_blob"],
                             "actual": actual})
    return {"paths_reviewed": len(rows), "dispositions": dict(Counter(r["disposition"] for r in rows)),
            "identity_checks_passed": len(rows) - len(failures), "failures": failures,
            "native_execution_verified": False, "os_boot_verified": False}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--register", type=Path, default=REGISTER)
    args = parser.parse_args()
    result = audit(args.root, read_register(args.register))
    print(json.dumps(result, indent=2, sort_keys=True))
    return 1 if result["failures"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
