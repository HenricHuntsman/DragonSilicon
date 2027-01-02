#!/usr/bin/env python3
"""Stage a typed-IR repair proposal with exact source hashes and regression vectors."""
from __future__ import annotations

import argparse
import difflib
import hashlib
import json
import re
import sys
from pathlib import Path

from moonstone_convert import read_source
from moonstone_lab import ElfError, require
from moonstone_portir import evaluate, emit_c, parse_json

MAX_CASES=128


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_cases(text, program):
    def unique(items):
        result={}
        for key,value in items:
            require(key not in result,"duplicate test JSON key")
            result[key]=value
        return result
    cases=json.loads(text, object_pairs_hook=unique)
    require(isinstance(cases,list) and 1<=len(cases)<=MAX_CASES,"invalid regression vector count")
    seen=set(); mask=(1<<program["bits"])-1
    for case in cases:
        require(isinstance(case,dict) and set(case)=={"args","expected"},"invalid regression vector")
        args=case["args"]; expected=case["expected"]
        require(isinstance(args,list) and len(args)==program["args"] and
                all(type(a) is int and 0<=a<=mask for a in args),"invalid regression arguments")
        require(type(expected) is int and 0<=expected<=mask,"invalid expected result")
        key=tuple(args); require(key not in seen,"duplicate argument vector")
        seen.add(key)
    return cases


def stage(baseline,candidate,cases_text,expected_sha,out):
    require(re.fullmatch(r"[0-9a-f]{64}",expected_sha) is not None,"expected SHA-256 required")
    require(sha(baseline)==expected_sha,"baseline hash mismatch; do not apply stale repair")
    require(baseline!=candidate,"candidate is identical to baseline")
    # Restrict to valid typed IR on both sides; a parser-failure fix needs a
    # different reviewed mechanism and cannot be treated as proven here.
    before=parse_json(baseline); after=parse_json(candidate)
    require((before["bits"],before["args"])==(after["bits"],after["args"]),
            "repair changes typed interface")
    cases=read_cases(cases_text,before)
    results=[]
    for case in cases:
        old=evaluate(before,case["args"]); new=evaluate(after,case["args"])
        expected=case["expected"]
        results.append({**case,"baseline":old,"candidate":new,"baseline_matches":old==expected,
                        "candidate_matches":new==expected})
    baseline_failures=sum(not r["baseline_matches"] for r in results)
    candidate_failures=sum(not r["candidate_matches"] for r in results)
    regressions=sum(r["baseline_matches"] and not r["candidate_matches"] for r in results)
    # Never call these finite vectors full semantic equivalence, and never
    # auto-apply a patch. No original source path is written.
    status=("candidate_rejected" if candidate_failures else
            "candidate_fixed_vectors_review_required" if baseline_failures else
            "no_reproduced_defect_review_required")
    diff="".join(difflib.unified_diff(
        baseline.splitlines(keepends=True),candidate.splitlines(keepends=True),
        fromfile="original/program.json",tofile="candidate/program.json"))
    report={"kind":"moonstone_ir_repair_review","status":status,
            "baseline_sha256":sha(baseline),"candidate_sha256":sha(candidate),
            "vectors_sha256":sha(cases_text),"baseline_failures":baseline_failures,
            "candidate_failures":candidate_failures,"regressions":regressions,
            "results":results,"full_equivalence_verified":False,"native_execution":False,
            "original_modified":False,"automatic_apply":False}
    out.mkdir(parents=True,exist_ok=False)
    (out/"review.diff").write_bytes(diff.encode("utf-8"))
    (out/"review.json").write_bytes((json.dumps(report,indent=2)+"\n").encode("utf-8"))
    # Rejected proposals get evidence only, not a build-ready candidate.
    if not candidate_failures:
        (out/"candidate.json").write_bytes(candidate.encode("utf-8"))
        (out/"candidate.c").write_bytes(emit_c(after).encode("utf-8"))
    return report


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline",type=Path,required=True); ap.add_argument("--candidate",type=Path,required=True)
    ap.add_argument("--vectors",type=Path,required=True); ap.add_argument("--expected-baseline-sha256",required=True)
    ap.add_argument("--out",type=Path,required=True); a=ap.parse_args()
    try:
        report=stage(read_source(a.baseline),read_source(a.candidate),read_source(a.vectors),
                     a.expected_baseline_sha256,a.out)
        print(json.dumps(report,indent=2));return 1 if report["candidate_failures"] else 0
    except (OSError,ValueError,RecursionError) as e:
        print(f"error: {e}",file=sys.stderr);return 1


if __name__=="__main__":
    sys.exit(main())
