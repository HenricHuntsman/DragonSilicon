#!/usr/bin/env python3
"""Read-only Moonstone ELF architecture inventory, including APK native libraries."""
from __future__ import annotations

import argparse
import json
import os
import stat
import struct
import sys
import zipfile
from collections import Counter
from pathlib import Path, PurePosixPath

from moonstone_lab import ELF_MAGIC, EM_AARCH64, EM_X86_64, EM_ARM, ElfError, require

PARTITIONS = ("system_a", "system_b", "vendor_a", "product_a", "system_ext_a",
              "system_dlkm_a", "vendor_dlkm_a")
MAX_ARCHIVE = 512 * 1024**2
MAX_MEMBERS = 100_000
MAX_CANDIDATES = 200_000
MAX_ARCHIVE_ENTRIES = 200_000
MAX_DIRECTORY_ENTRIES = 200_000
MAX_EXAMPLES = 100
EM_386 = 3
ELF_TYPES = {1: "relocatable", 2: "executable", 3: "shared_or_pie", 4: "core"}
APK_ABIS = {"arm64-v8a": "aarch64", "armeabi-v7a": "arm", "armeabi": "arm",
            "x86": "x86", "x86_64": "x86_64"}
OPAQUE_SUFFIXES = {".img", ".erofs", ".sparse", ".zip", ".tar", ".gz", ".xz",
                   ".zst", ".lz4", ".dex", ".vdex", ".odex", ".oat", ".jar"}
ARCHIVE_SUFFIXES = {".apk", ".apex", ".capex"}


def elf_arch(header):
    if not header.startswith(ELF_MAGIC):
        return None
    require(len(header) >= 24 and header[4] in (1, 2) and header[5] in (1, 2)
            and header[6] == 1, "invalid ELF identification")
    width = 64 if header[4] == 2 else 32
    endian = "<" if header[5] == 1 else ">"
    require(len(header) >= (64 if width == 64 else 52), "truncated ELF header")
    etype, machine, version = struct.unpack_from(endian + "HHI", header, 16)
    require(version == 1, "invalid ELF version")
    name = {EM_AARCH64: "aarch64", EM_X86_64: "x86_64", EM_ARM: "arm", EM_386: "x86"}.get(machine, f"machine-{machine}")
    require(machine not in (EM_AARCH64, EM_X86_64) or width == 64, "machine/class mismatch")
    require(machine not in (EM_ARM, EM_386) or width == 32, "machine/class mismatch")
    return {"architecture": name, "elf_class": width,
            "byte_order": "little" if endian == "<" else "big",
            "machine": machine, "elf_type": ELF_TYPES.get(etype, "other"), "disposition": ("translation_candidate" if name == "aarch64" and endian == "<"
                         else "already_x86_64" if name == "x86_64" and endian == "<" else "other_or_unsupported")}


def target_groups(rows):
    counts = {"arm64_translation_review": 0, "arm32_separate_runtime": 0,
              "x86_64_native_abi_review": 0, "x86_32_separate_abi_review": 0, "other_or_unsupported": 0}
    for row in rows:
        if row["disposition"] == "translation_candidate":
            group = "arm64_translation_review"
        elif row["architecture"] == "arm" and row["elf_class"] == 32 and row["byte_order"] == "little":
            group = "arm32_separate_runtime"
        elif row["disposition"] == "already_x86_64":
            group = "x86_64_native_abi_review"
        elif row["architecture"] == "x86" and row["byte_order"] == "little":
            group = "x86_32_separate_abi_review"
        else:
            group = "other_or_unsupported"
        counts[group] += 1
    return counts


def scan_partition(root, max_files=20000, *, source_classifier=None, source_inspector=None, binary_inspector=None, skip_dirs=()):
    root = Path(root)
    require(root.is_dir() and not root.is_symlink(), "partition root must be a real directory")
    require(0 < max_files <= 200000, "max-files must be 1..200000")
    rows, errors, opaque, sources = [], [], [], []
    seen = archives = members_seen = archive_entries = directory_entries = 0
    file_outcomes, directory_skips, archive_outcomes = Counter(), Counter(), Counter()
    examples = {}
    opaque_count = 0
    limits = set()

    def note(counts, reason, path):
        counts[reason] += 1
        bucket = examples.setdefault(reason, [])
        if len(bucket) < MAX_EXAMPLES:
            bucket.append(path)

    def record_opaque(items):
        nonlocal opaque_count
        opaque_count += len(items)
        opaque.extend(items[:max(0, MAX_EXAMPLES-len(opaque))])

    for current, dirs, files in os.walk(root, followlinks=False,
            onerror=lambda ex: errors.append({"error": type(ex).__name__})):
        kept = []
        for name in sorted(dirs):
            if directory_entries >= MAX_DIRECTORY_ENTRIES:
                limits.add("directory_entry_limit")
                break
            directory_entries += 1
            path = Path(current) / name
            rel = path.relative_to(root).as_posix()
            if name in skip_dirs:
                note(directory_skips, "configured_directory_exclusion", rel)
            elif path.is_symlink():
                note(directory_skips, "symlink_directory", rel)
            else:
                kept.append(name)
        dirs[:] = kept
        if limits:
            break
        for name in sorted(files):
            if seen >= max_files:
                limits.add("file_limit")
                break
            if members_seen >= MAX_CANDIDATES or archive_entries >= MAX_ARCHIVE_ENTRIES:
                limits.add("archive_scan_limit")
                break
            seen += 1
            p = Path(current) / name
            rel = p.relative_to(root).as_posix()
            outcome = "file_error"
            try:
                mode = p.lstat().st_mode
                if not stat.S_ISREG(mode):
                    outcome = "symlink_file" if stat.S_ISLNK(mode) else "special_file"
                    continue
                fd = os.open(p, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
                with os.fdopen(fd, "rb") as f:
                    before = os.fstat(f.fileno())
                    require(stat.S_ISREG(before.st_mode), "not a regular file")
                    header = f.read(64)
                    arch = elf_arch(header)
                    file_rows, file_opaque = [], []
                    source = None
                    if arch:
                        direct = {"path": rel, "container": "file", **arch}
                        if binary_inspector is not None:
                            direct["loader_metadata"] = binary_inspector(f, before.st_size, arch)
                        file_rows.append(direct)
                        outcome = "elf_header_identified"
                    elif p.suffix.lower() in ARCHIVE_SUFFIXES:
                        archives += 1
                        require(before.st_size <= MAX_ARCHIVE, "archive exceeds inspection size limit")
                        archive_limited = False
                        with zipfile.ZipFile(f) as z:
                            entries = z.infolist()
                            require(len(entries) <= MAX_MEMBERS, "archive member count exceeds limit")
                            names = set()
                            for item in entries:
                                if archive_entries >= MAX_ARCHIVE_ENTRIES or members_seen >= MAX_CANDIDATES:
                                    limits.add("archive_scan_limit")
                                    archive_limited = True
                                    break
                                archive_entries += 1
                                member = item.filename
                                key = {"path": rel, "member": member}
                                if item.is_dir():
                                    note(archive_outcomes, "archive_directory", key)
                                    continue
                                if member in ("apex_payload.img", "original_apex", "original_apex.zip"):
                                    file_opaque.append({**key, "reason": "nested image requires separate offline inspection"})
                                    note(archive_outcomes, "archive_nested_payload", key)
                                    continue
                                if not member.lower().endswith(".so") and not member.startswith("lib/"):
                                    if PurePosixPath(member).suffix.lower() in OPAQUE_SUFFIXES | ARCHIVE_SUFFIXES:
                                        file_opaque.append({**key, "reason": "non-native archive payload requires separate inspection"})
                                        note(archive_outcomes, "archive_opaque_payload", key)
                                    else:
                                        note(archive_outcomes, "archive_member_not_native_inspected", key)
                                    continue
                                members_seen += 1
                                member_outcome = "archive_native_member_error"
                                try:
                                    require(member not in names, "duplicate native archive member")
                                    names.add(member)
                                    require(not item.flag_bits & 1, "encrypted native archive member")
                                    with z.open(item) as src:
                                        nested = elf_arch(src.read(64))
                                    if nested:
                                        parts = member.split("/")
                                        declared = parts[1] if len(parts) >= 3 and parts[0] == "lib" else None
                                        matches = (APK_ABIS[declared] == nested["architecture"] and
                                                   nested["byte_order"] == "little") if declared in APK_ABIS else None
                                        file_rows.append({**key, "container": "archive", **nested,
                                                          "declared_archive_abi": declared,
                                                          "archive_abi_matches_header": matches})
                                        member_outcome = "archive_elf_header_identified"
                                    else:
                                        member_outcome = "archive_native_candidate_not_elf"
                                finally:
                                    note(archive_outcomes, member_outcome, key)
                        outcome = "archive_partially_scanned" if archive_limited else "archive_header_scan_finished"
                    else:
                        if source_classifier is not None:
                            source = source_classifier(rel)
                            if source is not None and source_inspector is not None:
                                source = source_inspector(source, f, before.st_size)
                        if source is not None:
                            outcome = "source_classified"
                        elif p.suffix.lower() in OPAQUE_SUFFIXES:
                            outcome = "opaque_file"
                            file_opaque.append({"path": rel, "reason": "payload format requires separate offline inspection"})
                        else:
                            outcome = "unclassified_regular_file"
                    after = os.fstat(f.fileno())
                    require((before.st_size, before.st_mtime_ns, before.st_ctime_ns) ==
                            (after.st_size, after.st_mtime_ns, after.st_ctime_ns), "input changed during inventory")
                    rows.extend(file_rows)
                    record_opaque(file_opaque)
                    if source is not None:
                        sources.append(source)
            except (OSError, ValueError, RuntimeError, zipfile.BadZipFile, NotImplementedError) as exc:
                outcome = "file_error"
                errors.append({"path": rel, "error": str(exc)})
            finally:
                note(file_outcomes, outcome, rel)
        if limits:
            break
    truncated = bool(limits)
    return {"files_seen": seen, "archives_seen": archives, "native_members_seen": members_seen,
            "architecture_counts": dict(Counter(r["architecture"] for r in rows)),
            "target_groups": target_groups(rows),
            "source_entries": sources,
            "skipped_directory_names": sorted(skip_dirs),
            "translation_candidates": sum(r["disposition"] == "translation_candidate" for r in rows),
            "target_groups_scope": "header_architecture_only_not_execution_eligibility",
            "already_x86_64": sum(r["disposition"] == "already_x86_64" for r in rows),
            "entries": rows, "errors": errors, "opaque_payloads": opaque,
            "opaque_payload_count": opaque_count,
            "coverage": {"file_outcomes": dict(file_outcomes), "directory_skips": dict(directory_skips),
                         "directory_entries_seen": directory_entries,
                         "archive_entries_seen": archive_entries, "archive_entry_outcomes": dict(archive_outcomes),
                         "examples_by_reason": examples, "example_limit_per_reason": MAX_EXAMPLES,
                         "limits_hit": sorted(limits),
                         "unvisited_descendant_counts_known": False,
                         "archive_outcomes_are_attempts_not_committed_rows": True,
                         "archive_abi_mismatches": sum(r.get("archive_abi_matches_header") is False for r in rows)},
            "filesystem_scan_complete": not truncated and not errors,
            "all_payloads_inspected": False,
            "truncated": truncated, "executed": False}


def inventory(partitions, max_files=20000):
    require(partitions and all(p in PARTITIONS for p in partitions), "invalid partition labels")
    results = {name: scan_partition(root, max_files) for name, root in partitions.items()}
    counts = Counter()
    for result in results.values():
        counts.update(result["architecture_counts"])
    return {"kind": "moonstone_partition_architecture_inventory",
            "architecture_counts": dict(counts),
            "platform_provenance": "owner_supplied_android_partition_labels_not_elf_os_abi",
            "target_groups": target_groups(row for result in results.values() for row in result["entries"]),
            "translation_candidates": sum(r["translation_candidates"] for r in results.values()),
            "already_x86_64": sum(r["already_x86_64"] for r in results.values()),
            "opaque_payloads": sum(r["opaque_payload_count"] for r in results.values()),
            "partitions": results, "missing_partitions": sorted(set(PARTITIONS) - partitions.keys()),
            "all_expected_partitions_present": set(partitions) == set(PARTITIONS),
            "partition_coverage_complete": set(partitions) == set(PARTITIONS) and
                all(r["filesystem_scan_complete"] for r in results.values()),
            "filesystem_scan_complete": all(r["filesystem_scan_complete"] for r in results.values()),
            "all_payloads_inspected": False, "executed": False}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--partition", action="append", required=True, metavar="NAME=DIR")
    parser.add_argument("--max-files", type=int, default=20000)
    args = parser.parse_args()
    try:
        directories = {}
        for value in args.partition:
            require("=" in value, "partition must be NAME=DIR")
            name, directory = value.split("=", 1)
            require(name not in directories and directory, "duplicate or empty partition")
            directories[name] = Path(directory)
        report = inventory(directories, args.max_files)
        print(json.dumps(report, indent=2))
        return 0 if report["filesystem_scan_complete"] else 1
    except (OSError, ElfError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
