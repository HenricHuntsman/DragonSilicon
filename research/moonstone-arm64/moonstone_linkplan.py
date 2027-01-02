"""Dependency-candidate closure and build-order planner; not a dynamic linker."""
from __future__ import annotations

import heapq
from collections import Counter, defaultdict, deque

MAX_NODES=20000
MAX_EDGES=100000


def plan(rows):
    """Only same-tree unique same-ISA candidates qualify as graph edges.

    Unresolved metadata, missing/ambiguous names, dependency cycles and their
    dependents stay blocked. A complete candidate graph is not symbol/ABI
    validation and is never a runnable-process claim.
    """
    direct=[r for r in rows if r["container"]=="file"]
    if len(direct)>MAX_NODES:
        return {"status":"limit_exceeded","node_count":len(direct),"runtime_verified":False}
    nodes={r["path"]:r for r in direct}
    if len(nodes)!=len(direct):
        return {"status":"duplicate_path","runtime_verified":False}
    deps={name:set() for name in nodes}
    reverse=defaultdict(set); blockers={name:[] for name in nodes}
    edges=0
    for name,row in nodes.items():
        meta=row.get("loader_metadata",{})
        if meta.get("status")!="inspected_program_headers":
            blockers[name].append({"reason":"metadata_unresolved"})
            continue
        if meta.get("elf_type")=="relocatable":
            blockers[name].append({"reason":"relocatable_section_and_module_dependencies_unchecked"})
        elif name.lower().endswith(".ko"):
            blockers[name].append({"reason":"kernel_module_native_rebuild_required"})
        elif meta.get("elf_type") not in ("executable", "shared_or_pie"):
            blockers[name].append({"reason":"unsupported_process_elf_type"})
        if meta.get("dependency_hints_truncated"):
            blockers[name].append({"reason":"dependency_hint_limit"})
        hints=meta.get("dependency_candidate_hints",[])
        if len(hints)!=len(set(meta.get("needed",[]))):
            blockers[name].append({"reason":"dependency_hint_coverage_incomplete"})
        for hint in hints:
            count=hint["candidate_count"]
            if count!=1 or len(hint["candidates"])!=1:
                blockers[name].append({"reason":"missing_candidate" if count==0 else "ambiguous_candidate",
                                       "needed":hint["needed"],"candidate_count":count})
                continue
            dep=hint["candidates"][0]
            if dep not in nodes:
                blockers[name].append({"reason":"candidate_outside_graph","needed":hint["needed"]})
                continue
            if dep not in deps[name]:
                edges+=1
                if edges>MAX_EDGES:
                    return {"status":"limit_exceeded","node_count":len(nodes),"runtime_verified":False}
                deps[name].add(dep);reverse[dep].add(name)
    # Propagate direct blockers to dependents without expanding unbounded paths.
    queue=deque(sorted(n for n,b in blockers.items() if b))
    blocked=set(queue)
    while queue:
        n=queue.popleft()
        for consumer in sorted(reverse[n]):
            if consumer not in blocked:
                blocked.add(consumer);blockers[consumer].append({"reason":"blocked_dependency","provider":n})
                queue.append(consumer)
    # Kahn dependency-first ordering; remaining nodes may be in a cycle OR
    # depend on a cycle, not necessarily cycle members themselves.
    viable=set(nodes)-blocked
    remaining={n:len(deps[n]) for n in viable}
    ready=[n for n,count in remaining.items() if count==0]
    heapq.heapify(ready);order=[]
    while ready:
        n=heapq.heappop(ready);order.append(n)
        for consumer in sorted(reverse[n]):
            if consumer in remaining:
                remaining[consumer]-=1
                if remaining[consumer]==0: heapq.heappush(ready,consumer)
    cycle_related=sorted(viable-set(order))
    for n in cycle_related: blockers[n].append({"reason":"cycle_or_depends_on_cycle"})
    return {"status":"candidate_graph_only","node_count":len(nodes),"edge_count":edges,
            "archive_nodes_excluded":len(rows)-len(direct),"dependency_first_candidates":order,
            "blocked":{n:b for n,b in sorted(blockers.items()) if b},
            "reason_counts":dict(Counter(b["reason"] for bs in blockers.values() for b in bs)),
            "runtime_verified":False,"symbol_version_and_namespace_checks_complete":False}
