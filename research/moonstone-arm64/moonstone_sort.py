#!/usr/bin/env python3
"""Read-only Googlebook/Android and Linux source/ELF classification."""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path, PurePosixPath

from moonstone_inventory import scan_partition, target_groups
from moonstone_lab import ElfError, require

TREE_LABELS = {"googlebook", "linux", "arm32", "arm64", "x86_64", "x86_32", "shared"}
SKIP = {".git", ".hg", ".svn", "node_modules", "__pycache__"}
LANGUAGES = {
    ".c": "C", ".h": "C/C++ header", ".cpp": "C++", ".cc": "C++",
    ".cxx": "C++", ".hpp": "C++", ".hh": "C++", ".s": "assembly",
    ".asm": "assembly", ".rs": "Rust", ".py": "Python", ".java": "Java",
    ".kt": "Kotlin", ".kts": "Kotlin", ".sh": "shell", ".go": "Go",
    ".dts": "device tree", ".dtsi": "device tree", ".aidl": "AIDL",
    ".rc": "possible init/resource configuration", ".mk": "build configuration",
    ".bp": "build configuration", ".gradle": "build configuration",
    ".cmake": "build configuration",
}
BUILD_NAMES = {"Makefile", "Kbuild", "Kconfig", "CMakeLists.txt", "Cargo.toml",
               "Android.bp", "Android.mk", "meson.build", "build.gradle",
               "settings.gradle", "pyproject.toml"}


def classify_source(rel):
    path = PurePosixPath(rel)
    language = ("build configuration" if path.name in BUILD_NAMES else
                LANGUAGES.get(path.suffix.lower()))
    if language is None:
        return None
    tokens = set(re.split(r"[^a-z0-9_]+", rel.lower()))
    hints = []
    for label, names in (
        ("arm64", {"arm64", "aarch64"}), ("arm32", {"arm", "arm32", "armeabi", "armv7", "armv7l"}),
        ("x86_64", {"x86_64", "amd64"}), ("x86_32", {"i386", "i486", "i586", "i686", "x86_32"}),
        ("x86_family", {"x86"}), ("android", {"android", "googlebook", "gbos"}),
        ("linux", {"linux"})):
        if tokens & names:
            hints.append(label)
    return {"path": rel, "kind": language, "path_target_hints": hints}


def sort_trees(trees, max_files=20000):
    require(trees and all(label in TREE_LABELS for label in trees), "invalid tree labels")
    results = {}
    for label, root in sorted(trees.items()):
        result = scan_partition(root, max_files, source_classifier=classify_source, skip_dirs=SKIP)
        result["origin_label"] = label
        result["origin_label_verified_os_abi"] = False
        result["source_kind_counts"] = dict(Counter(row["kind"] for row in result["source_entries"]))
        result["source_path_hint_counts"] = dict(Counter(
            hint for row in result["source_entries"] for hint in row["path_target_hints"]))
        results[label] = result
    return {"kind": "moonstone_source_and_binary_target_inventory",
            "trees": results, "target_groups": target_groups(
                row for result in results.values() for row in result["entries"]),
            "source_classification": "filename_and_path_hints_only_not_compiler_target",
            "binary_classification": "ELF_class_machine_byte_order_only_not_runtime_compatibility",
            "filesystem_scan_complete": all(r["filesystem_scan_complete"] for r in results.values()),
            "all_payloads_inspected": False, "executed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--tree", action="append", required=True, metavar="LABEL=DIR",
                        help="label: " + ", ".join(sorted(TREE_LABELS)))
    parser.add_argument("--max-files", type=int, default=20000)
    args = parser.parse_args()
    try:
        trees = {}
        for value in args.tree:
            require("=" in value, "tree must be LABEL=DIR")
            label, directory = value.split("=", 1)
            require(label not in trees and directory, "duplicate label or empty directory")
            trees[label] = Path(directory)
        result = sort_trees(trees, args.max_files)
        print(json.dumps(result, indent=2))
        return 0 if result["filesystem_scan_complete"] else 1
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
