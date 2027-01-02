#!/usr/bin/env python3
"""Read-only code area, dependency-hint and conversion/rebuild queue scanner."""
from __future__ import annotations

import argparse
import ast
import hashlib
import json
import posixpath
import re
import sys
from collections import Counter
from pathlib import Path, PurePosixPath

from moonstone_convert import MAX_SOURCE, REGS, parse
from moonstone_inventory import scan_partition
from moonstone_elfmeta import MetadataInspector
from moonstone_portir import ADAPTERS, source_to_ir
from moonstone_linkplan import plan as link_plan
from moonstone_lab import ElfError, require
from moonstone_sort import SKIP, TREE_LABELS, classify_source

MAX_READ = 256 * 1024
MAX_TOTAL_READ = 32 * 1024 * 1024
MAX_HINTS = 100

ARCH_PATTERNS = {"arm64": r"\b(?:__aarch64__|aarch64|arm64|arm64-v8a)\b",
                 "arm32": r"\b(?:__arm__|arm32|armv7|armeabi-v7a)\b",
                 "x86_64": r"\b(?:__x86_64__|__amd64__|x86_64|amd64)\b",
                 "android": r"\b(?:__ANDROID__|android)\b", "linux": r"\b(?:__linux__|linux)\b"}


def area(path, kind):
    parts = set(PurePosixPath(path.lower()).parts[:-1])
    if kind == "build configuration":
        return "build"
    if kind == "device tree" or parts & {"dts", "devicetree", "dt-bindings"}:
        return "device_tree"
    if parts & {"drivers", "driver", "hal", "hardware", "vendor_dlkm", "system_dlkm"}:
        return "driver_or_hal"
    if parts & {"kernel", "arch", "mm", "fs", "net"}:
        return "kernel_or_arch"
    if parts & {"bionic", "libc", "linker", "runtime", "art", "libraries", "lib"}:
        return "runtime_or_library"
    if parts & {"init", "services", "service", "system_server", "frameworks"}:
        return "platform_service"
    if parts & {"tests", "test", "testing", "fixtures"}:
        return "tests"
    if parts & {"app", "apps", "packages", "ui", "userspace"}:
        return "application_or_userspace"
    return "unclassified_source"


def unique(items):
    return sorted(set(items))[:MAX_HINTS]


def dependencies(kind, source):
    if kind in ("C", "C++", "C/C++ header", "assembly", "device tree"):
        # Literal, single-line directives only. Conditional compilation and
        # comments/macros are not interpreted; these are hints, not a build graph.
        matches = re.findall(r'^\s*#\s*include\s*([<"])([^>"\r\n]+)[>"]', source, re.M)
        return [{"kind": "quoted_include" if delim == '"' else "system_include", "name": name}
                for delim, name in sorted(set(matches))[:MAX_HINTS]]
    if kind in ("Java", "Kotlin", "Rust"):
        pattern = r"^\s*(?:import\s+(?:static\s+)?|(?:pub\s+)?use\s+)([^;\n]+)"
        return [{"kind":"import_hint", "name": n} for n in unique(re.findall(pattern, source, re.M))]
    return []


class Inspector:
    def __init__(self):
        self.read = 0

    def __call__(self, row, stream, size):
        row = {**row, "area": area(row["path"], row["kind"]), "content_inspected": False,
               "syntax": "not_checked", "content_target_hints": [], "dependency_hints": [],
               "conversion_route": "manual_review", "findings": []}
        if size > MAX_READ or self.read + size > MAX_TOTAL_READ:
            row["findings"].append("content_budget_or_file_limit")
            return row
        stream.seek(0)
        data = stream.read(MAX_READ+1)
        self.read += len(data)
        if len(data) != size or len(data) > MAX_READ:
            row["findings"].append("size_mismatch_or_limit")
            return row
        try:
            src = data.decode("utf-8")
        except UnicodeDecodeError:
            row["findings"].append("non_utf8_content")
            return row
        if "\x00" in src:
            row["findings"].append("binary_or_nul_content")
            return row
        row["content_inspected"] = True
        row["sha256"] = hashlib.sha256(data).hexdigest()
        row["content_target_hints"] = [k for k,v in ARCH_PATTERNS.items() if re.search(v, src, re.I)]
        kind = row["kind"]
        row["dependency_hints"] = dependencies(kind, src)
        if kind == "Python":
            try:
                tree = ast.parse(src, filename=row["path"])
                row["syntax"] = "python_ast_parsed"
                imports = []
                for node in ast.walk(tree):
                    if isinstance(node, ast.Import):
                        imports.extend(n.name for n in node.names)
                    elif isinstance(node, ast.ImportFrom):
                        imports.append("."*node.level + (node.module or ""))
                row["dependency_hints"] = [{"kind": "python_import", "name": name} for name in unique(imports)]
            except (SyntaxError, ValueError, RecursionError) as exc:
                row["syntax"] = "python_parse_failed"
                row["findings"].append("syntax_error_at_line_" + str(getattr(exc, "lineno", None)))
        if kind == "assembly":
            candidates = []
            if size <= MAX_SOURCE:
                for isa in REGS:
                    try:
                        parse(src, isa)
                        candidates.append(isa)
                    except ElfError:
                        pass
            wide_candidates = []
            if size <= MAX_SOURCE:
                for isa in ADAPTERS:
                    try:
                        # The scanner cannot infer a callable signature. Only
                        # accept self-contained no-argument bodies automatically.
                        source_to_ir(src, isa, 0)
                        wide_candidates.append(isa)
                    except ElfError:
                        pass
            row["strict_converter_source_isas"] = candidates
            row["portable64_converter_source_isas"] = wide_candidates
            row["conversion_route"] = ("strict_arithmetic_ir_candidate" if len(candidates) == 1
                else "portable64_ir_candidate" if len(wide_candidates) == 1
                else "assembly_manual_review")
        elif kind in ("C", "C++", "C/C++ header", "Rust", "Go"):
            row["conversion_route"] = "source_rebuild_review"
            if re.search(r"\b(?:asm|__asm__|__asm|global_asm|core::arch|std::arch)\b", src):
                row["findings"].append("possible_inline_assembly_or_arch_intrinsic")
                row["conversion_route"] = "architecture_porting_review"
        elif kind in ("Java","Kotlin","Python","shell","AIDL"):
            row["conversion_route"] = "runtime_or_source_build_review"
        return row


def resolve_hints(sources):
    paths = {row["path"] for row in sources}
    by_suffix = {}
    # Index relative paths by basename; include paths are not necessarily
    # repository relative. Never claim absent external/conditional dependencies.
    for path in sorted(paths):
        by_suffix.setdefault(PurePosixPath(path).name, []).append(path)
    for row in sources:
        for hint in row.get("dependency_hints", []):
            if hint["kind"] != "quoted_include":
                continue
            name = hint["name"]
            rel = posixpath.normpath(posixpath.join(posixpath.dirname(row["path"]), name))
            if rel in paths:
                hint["resolution"] = "same_directory_relative_candidate"
                hint["candidates"] = [rel]
            else:
                matches = [p for p in by_suffix.get(PurePosixPath(name).name, [])
                           if p == name or p.endswith("/"+name)]
                hint["resolution"] = ("not_found_in_scanned_source_entries" if not matches else
                    "unique_tree_candidate" if len(matches) == 1 else "ambiguous_tree_candidates")
                hint["candidates"] = matches[:MAX_HINTS]


def binary_route(row):
    # Header kind is independent of ISA; a module, object or core dump is not
    # a userspace process candidate. Archive labels are hints, not identity.
    kind = row.get("elf_type")
    if row["container"] == "file" and row["path"].lower().endswith(".ko"):
        return "kernel_module_native_rebuild_review"
    if kind == "relocatable":
        return "relocatable_object_rebuild_review"
    if kind == "core":
        return "core_dump_diagnostic_only"
    if row.get("archive_abi_matches_header") is False:
        return "archive_abi_mismatch_review"
    if kind not in ("executable", "shared_or_pie"):
        return "unsupported_elf_type_review"
    if row["disposition"] == "translation_candidate":
        return "arm64_binary_translation_review"
    if row["disposition"] == "already_x86_64":
        return "x86_64_abi_review"
    if row["architecture"] == "arm" and row["elf_class"] == 32 and row["byte_order"] == "little":
        return "arm32_binary_runtime_review"
    if row["architecture"] == "x86" and row["byte_order"] == "little":
        return "x86_32_binary_abi_review"
    return "unsupported_binary_review"


def link_candidates(rows):
    # Same-tree, same-ISA candidate index only. Android linker namespaces,
    # visibility, versioning and runtime loading still have to be resolved.
    index = {}
    for row in rows:
        if row["container"] != "file":
            continue
        meta = row.get("loader_metadata", {})
        if (meta.get("status") != "inspected_program_headers" or
                meta.get("elf_type") != "shared_or_pie" or meta.get("interpreter") or
                row["path"].lower().endswith(".ko")):
            continue
        names = {PurePosixPath(row["path"]).name}
        if meta.get("soname"):
            names.add(meta["soname"])
        for name in names:
            key=(row["architecture"],row["elf_class"],row["byte_order"],name)
            index.setdefault(key, []).append(row["path"])
    for row in rows:
        meta=row["loader_metadata"]
        hints=[]
        for name in sorted(set(meta.get("needed", [])))[:MAX_HINTS]:
            paths=index.get((row["architecture"],row["elf_class"],row["byte_order"],name),[])
            hints.append({"needed":name,"candidate_count":len(paths),"candidates":paths[:MAX_HINTS],
                          "resolution":"same_isa_tree_candidates" if paths else "not_found_in_scanned_tree"})
        meta["dependency_candidate_hints"]=hints
        meta["dependency_hints_truncated"]=len(set(meta.get("needed",[])))>MAX_HINTS


def workbench(trees, max_files=20000):
    require(trees and all(label in TREE_LABELS for label in trees), "invalid tree labels")
    inspector = Inspector()
    binary_inspector = MetadataInspector()
    results = {}
    for label, path in sorted(trees.items()):
        report = scan_partition(path, max_files, source_classifier=classify_source,
                                source_inspector=inspector, binary_inspector=binary_inspector, skip_dirs=SKIP)
        sources = report["source_entries"]
        resolve_hints(sources)
        for row in report["entries"]:
            row["conversion_route"] = binary_route(row)
            row.setdefault("loader_metadata", {"status":"unresolved", "reason":"archive payload not inspected beyond ELF header", "dependency_graph_complete":False})
            row["area"] = ("archive_native_library" if row["container"] == "archive" else
                           area(row["path"], "binary"))
        link_candidates(report["entries"])
        report["dependency_closure_plan"] = link_plan(report["entries"])
        report["review_queue"] = {
            "source_not_inspected": sum(not r["content_inspected"] for r in sources),
            "source_syntax_failures": sum(r["syntax"] == "python_parse_failed" for r in sources),
            "binary_metadata_unresolved": sum(r["loader_metadata"]["status"] != "inspected_program_headers"
                                               for r in report["entries"]),
            "dependency_plan_blocked": len(report["dependency_closure_plan"].get("blocked", {}))
                if report["dependency_closure_plan"]["status"] == "candidate_graph_only" else None,
            "archive_abi_mismatches": report["coverage"]["archive_abi_mismatches"],
            "opaque_payloads": report["opaque_payload_count"],
            "native_runtime_verified": False,
        }
        report["area_counts"] = dict(Counter(row["area"] for row in sources + report["entries"]))
        report["route_counts"] = dict(Counter(row["conversion_route"] for row in sources + report["entries"]))
        report["content_inspected_count"] = sum(row["content_inspected"] for row in sources)
        results[label] = report
    return {"kind": "moonstone_code_rebuild_workbench", "trees": results,
            "source_bytes_read": inspector.read,
            "elf_metadata_bytes_read": binary_inspector.bytes_read,
            "filesystem_scan_complete": all(r["filesystem_scan_complete"] for r in results.values()),
            "source_content_complete_within_classified_entries": all(
                r["content_inspected_count"] == len(r["source_entries"]) for r in results.values()),
            "dependency_graph_complete": False, "all_payloads_inspected": False,
            "sources_changed": False, "executed": False}


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--tree", action="append", required=True, metavar="LABEL=DIR")
    ap.add_argument("--max-files", type=int, default=20000)
    args=ap.parse_args()
    try:
        trees={}
        for value in args.tree:
            require("=" in value, "tree must be LABEL=DIR")
            label, directory=value.split("=",1)
            require(label not in trees and directory, "duplicate label or empty path")
            trees[label]=Path(directory)
        report=workbench(trees,args.max_files)
        print(json.dumps(report,indent=2))
        return int(not report["filesystem_scan_complete"])
    except (OSError, ElfError) as exc:
        print(f"error: {exc}",file=sys.stderr)
        return 1


if __name__=="__main__":
    sys.exit(main())
