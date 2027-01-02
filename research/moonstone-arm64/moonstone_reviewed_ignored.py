#!/usr/bin/env python3
"""Run only reviewed, bounded Rust compiler diagnostics on built-in bytes.

Do not run the full ignored suite, timing benchmarks or external oracles.
No user ELF, device input, kernel or host settings are used.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
from pathlib import Path

from moonstone_lab import require, sha, words

CASES=(
    ("stela-compiler","x86_64::block::tests::region_census_of_real_code","census"),
    ("stela-engine","machine::engine::density::density_dump","density"),
    ("stela-engine","machine::engine::density::chain_dump","chain"),
)
RAW=words([0xd2800540,0x91000400,0x8b000000,0xd65f03c0])


def exact_pass(name,result):
    # A filter can exit 0 while executing zero tests. Named execution and
    # one-pass result are both mandatory.
    return result["exit_code"]==0 and f"test {name} ... ok" in result["stdout"].splitlines() and bool(
        re.search(r"^test result: ok\. 1 passed; 0 failed; 0 ignored;",result["stdout"],re.M))


def verify_output(kind,stdout,out):
    if kind=="census":
        return bool(re.search(r"\bruns [1-9][0-9]* allocated \d+ clean \d+ rejected \d+ plain \d+",stdout))
    if out is None or not out.is_file() or not 0<out.stat().st_size<=65536:return False
    rows=out.read_text().splitlines()
    if kind=="density":
        parts=rows[0].split() if len(rows)==1 else []
        return len(parts)==5 and parts[0]=="1000" and parts[1]=="1" and parts[2].isdigit() and int(parts[2])>0 and bool(re.fullmatch(r"(?:[0-9a-f]{2})+",parts[3]))
    if kind=="chain":
        return len(rows)==5 and {r.split()[0] for r in rows}=={"link","cell","probe","stamped","lookup"} and all(
            len(r.split())==2 and re.fullmatch(r"(?:[0-9a-f]{2})+",r.split()[1]) for r in rows)
    return False


def qualify(root,out,cargo):
    engine=shutil.which(cargo)
    require(engine,"Cargo missing")
    root=root.resolve();out=out.resolve()
    out.mkdir(parents=True,exist_ok=False)
    raw=out/"fixture.arm64";raw.write_bytes(RAW)
    sample=out/"density-input.txt";sample.write_text(f"1000 1 {RAW.hex()}\n",encoding="ascii")
    results=[]
    for package,selector,kind in CASES:
        env=os.environ.copy()
        for key in ("STELA_CENSUS","STELA_CENSUS_SYSTEM","DENSITY_IN","DENSITY_OUT"):
            env.pop(key,None)
        target=None
        if kind=="census":env["STELA_CENSUS"]=f"{raw}:0:{len(RAW):x}:1000"
        else:
            target=out/(kind+".txt")
            env["DENSITY_OUT"]=str(target)
            if kind=="density":env["DENSITY_IN"]=str(sample)
        cmd=[engine,"test","--locked","-p",package,"--lib",selector,"--","--exact","--ignored",
             "--test-threads=1","--show-output","--format=pretty","--color=never"]
        try:
            p=subprocess.run(cmd,cwd=root,env=env,text=True,capture_output=True,timeout=300)
            result={"exit_code":p.returncode,"stdout":p.stdout,"stderr":p.stderr}
        except subprocess.TimeoutExpired as exc:
            result={"exit_code":124,"stdout":"","stderr":f"timeout: {exc.timeout} seconds"}
        passed=exact_pass(selector,result) and verify_output(kind,result["stdout"],target)
        results.append({"package":package,"test":selector,"fixture":kind,"passed":passed,
                        "proof_of_output":verify_output(kind,result["stdout"],target),
                        "command":cmd,**result})
        print(f"{selector}: {'PASS' if passed else 'FAIL'}")
        if not passed:print(result["stdout"][-4000:]+result["stderr"][-4000:],file=sys.stderr)
    report={"kind":"reviewed_ignored_diagnostics","fixture_sha256":sha(RAW),"synthetic_only":True,
            "passed":sum(x["passed"] for x in results),"failed":sum(not x["passed"] for x in results),
            "all_ignored_executed":False,"cases":results}
    (out/"qualification.json").write_text(json.dumps(report,indent=2)+"\n")
    return int(bool(report["failed"]))


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True)
    p.add_argument("--cargo",default="cargo");a=p.parse_args()
    try:sys.exit(qualify(a.root,a.out,a.cargo))
    except (OSError,ValueError) as exc:
        print(f"error: {exc}",file=sys.stderr);sys.exit(1)
