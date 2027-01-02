#!/usr/bin/env python3
"""Inventory Rust ignore annotations and actual libtest ignored-list rows.

Never executes an ignored test or treats a discovered test as a pass.
Source annotation detection is heuristic (including cfg_attr), not a Rust parser.
"""
from __future__ import annotations

import argparse
import collections
import json
import re
import subprocess
import sys
from pathlib import Path

ATTRIBUTE=re.compile(r'^\s*#\s*\[\s*(ignore\b|cfg_attr\b[^\n]*?\bignore\b)([^\n]*)')
REASON=re.compile(r'\bignore\s*=\s*"((?:[^"\\]|\\.)*)"')
FUNCTION=re.compile(r'\bfn\s+([A-Za-z_][A-Za-z_0-9]*)\s*\(')
LIST_ROW=re.compile(r'^([A-Za-z0-9_][^\r\n]*): (test|benchmark)$')
MAX_FILE=4*1024*1024
MAX_TOTAL=256*1024*1024


def category(reason):
    text=reason.lower()
    if re.search(r"isolation:\s*child",text):
        return "isolated_child_fixture"
    if re.search(r"oracle|hardware|macos|apple|rosetta|external|physical|device|requires linux|requires root|requires .*tool",text):
        return "external_or_platform_prerequisite"
    if re.search(r"bench|performance|timing|expensive|slow|stress|opt.in|long.running",text):
        return "opt_in_or_resource_intensive"
    return "unclassified_review_required"


def scan(root, paths):
    found=[]; total=0; skipped=[]
    for rel in sorted(set(paths)):
        path=Path(rel)
        if path.is_absolute() or ".." in path.parts or path.suffix!=".rs":
            raise ValueError("invalid tracked Rust path")
        p=root/path
        if p.is_symlink() or not p.is_file() or not p.resolve().is_relative_to(root.resolve()):
            skipped.append({"path":str(rel),"reason":"not a regular in-tree file"});continue
        size=p.stat().st_size
        if size>MAX_FILE:
            skipped.append({"path":str(rel),"reason":"file exceeds audit limit"});continue
        total+=size
        if total>MAX_TOTAL:raise ValueError("source byte budget exceeded")
        lines=p.read_text(encoding="utf-8").splitlines()
        for i,line in enumerate(lines):
            m=ATTRIBUTE.match(line)
            if not m:continue
            attr=m.group(0)
            # Include continuation lines for common multiline cfg_attr forms.
            if "]" not in attr:
                attr=" ".join(lines[i:i+12])
            why=REASON.search(attr)
            reason=why.group(1) if why else ""
            function=None
            for following in lines[i+1:i+24]:
                match=FUNCTION.search(following)
                if match:
                    function=match.group(1);break
            found.append({"path":str(rel),"line":i+1,"candidate_name":function,
                          "conditional":m.group(1).startswith("cfg_attr"),"reason":reason,
                          "category":category(reason),"status":"source_annotation_not_executed"})
    return {"source_candidates":found,
            "source_counts":dict(collections.Counter(x["category"] for x in found)),
            "source_files_skipped":skipped,"bytes_scanned":total}


def tracked(root):
    p=subprocess.run(["git","ls-files","-z","--","crates","xtask"],cwd=root,
                     capture_output=True,check=True)
    return [x for x in p.stdout.decode("utf-8").split("\0") if x.endswith(".rs")]


def compiled_listing(text):
    rows=[];binaries=[];current=None
    for line in text.splitlines():
        if re.match(r'^\s*(Running|Doc-tests)\s+',line):
            current=line.strip()
            binaries.append(current)
        m=LIST_ROW.fullmatch(line.strip())
        if m:
            rows.append({"name":m.group(1),"type":m.group(2),"test_binary":current,
                         "status":"listed_ignored_not_executed"})
    return {"compiled_ignored":rows,"compiled_rows":len(rows),"listed_binaries":binaries}


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--compiled-log",type=Path);p.add_argument("--list-exit-code",type=int)
    a=p.parse_args()
    try:
        if (a.compiled_log is None)!=(a.list_exit_code is None):
            raise ValueError("compiled listing requires log and exit code together")
        result=scan(a.root,tracked(a.root))
        result["kind"]="moonstone_rust_ignored_test_audit"
        result["ignored_tests_executed"]=False
        result["compiled_listing_available"]=a.compiled_log is not None
        if a.compiled_log:
            result.update(compiled_listing(a.compiled_log.read_text(encoding="utf-8",errors="replace")))
            result["compiled_list_exit_code"]=a.list_exit_code
        a.out.parent.mkdir(parents=True,exist_ok=True)
        with a.out.open("x",encoding="utf-8") as stream:json.dump(result,stream,indent=2);stream.write("\n")
        print(f"Rust ignore annotations: {len(result['source_candidates'])}; categories: {result['source_counts']}")
        if a.compiled_log:print(f"Compiled ignored listing: {result['compiled_rows']} rows (not executed); exit={a.list_exit_code}")
        return int(bool(result["source_files_skipped"] or (a.list_exit_code not in (None,0))))
    except (OSError,ValueError,subprocess.CalledProcessError) as exc:
        print(f"error: {exc}",file=sys.stderr);return 1


if __name__=="__main__":
    sys.exit(main())
