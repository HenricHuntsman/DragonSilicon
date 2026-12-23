#!/usr/bin/env python3
"""DragonSilicon Alpha003 Apple M2 repair replay v2, reconstructed from updated Dec 22 log.

Not a substitute for successful Rust compilation or executing the native tests on
x86-64. Only applies the exact logged text edits; never guesses if code diverged.
"""
import argparse
import collections
import datetime
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

PATCHES = json.loads('[{"path":"crates/stela-compiler/src/x86_64/amx_routine.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests;"},{"path":"crates/stela-compiler/src/x86_64/amx_transfer.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests;"},{"path":"crates/stela-compiler/src/x86_64/block.rs","old":"#[cfg(test)]\\nmod lazy_flags_tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod lazy_flags_tests;"},{"path":"crates/stela-compiler/src/x86_64/block.rs","old":"#[cfg(test)]\\nmod vector_cache_tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod vector_cache_tests;"},{"path":"crates/stela-compiler/src/x86_64/pinned.rs","old":"#[cfg(test)]\\nmod tests {\\n    use super::*;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {\\n    use super::*;"},{"path":"crates/stela-compiler/src/x86_64/register_read.rs","old":"#[cfg(test)]\\nmod tests {\\n    use super::*;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {\\n    use super::*;"},{"path":"crates/stela-compiler/src/x86_64/asm/vector_extensions.rs","old":"#[cfg(test)]\\nmod scalable_tests;\\n\\n#[cfg(test)]\\nmod tests {","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod scalable_tests;\\n\\n#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {"},{"path":"crates/stela-compiler/src/x86_64/simd/sha512.rs","old":"#[cfg(test)]\\nmod tests {\\n    use super::*;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {\\n    use super::*;"},{"path":"crates/stela-compiler/src/x86_64/simd/sha3.rs","old":"#[cfg(test)]\\nmod tests {\\n    use super::*;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {\\n    use super::*;"},{"path":"crates/stela-compiler/src/x86_64/simd/shifts.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests;"},{"path":"crates/stela-driver-base/src/test_clock.rs","old":"/// Make this thread\'s counter virtual, continuing from the real counter so\\n/// deadlines taken before the first guard keep their meaning.\\npub fn virtualize() -> Guard {\\n    STATE.with(|state| {\\n        let mut current = state.get();\\n        if current.guards == 0 {\\n            // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n            current.now = current.now.max(unsafe { core::arch::x86_64::_rdtsc() });\\n        }\\n        current.guards += 1;\\n        state.set(current);\\n    });\\n    Guard(PhantomData)\\n}","new":"/// Make this thread\'s counter virtual, continuing from the real counter so\\n/// deadlines taken before the first guard keep their meaning.\\npub fn virtualize() -> Guard {\\n    STATE.with(|state| {\\n        let mut current = state.get();\\n        if current.guards == 0 {\\n            current.now = current.now.max(initial_counter());\\n        }\\n        current.guards += 1;\\n        state.set(current);\\n    });\\n    Guard(PhantomData)\\n}\\n\\n#[cfg(target_arch = \\"x86_64\\")]\\nfn initial_counter() -> u64 {\\n    // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n    unsafe { core::arch::x86_64::_rdtsc() }\\n}\\n\\n#[cfg(not(target_arch = \\"x86_64\\"))]\\nfn initial_counter() -> u64 {\\n    0\\n}"},{"path":"crates/stela-driver-base/src/lib.rs","old":"    /// The raw counter moved by this thread\'s offset; the raw counter\\n    /// itself on every other test thread.\\n    fn corrected() -> u64 {\\n        // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n        let raw = unsafe { core::arch::x86_64::_rdtsc() };\\n        raw.wrapping_add(OFFSET.with(core::cell::Cell::get))\\n    }\\n\\n    #[test]\\n    fn the_clock_reads_the_platforms_counter_where_one_is_named() {\\n        // Seconds at any real rate: a raw read would stay far below it.\\n        const OFFSET_TICKS: u64 = 1 << 50;\\n        on_counter(corrected);\\n        OFFSET.with(|offset| offset.set(OFFSET_TICKS));\\n        // SAFETY: as in `corrected`.\\n        let before = unsafe { core::arch::x86_64::_rdtsc() };\\n        let ticks = Clock::ticks();\\n        let clock = Clock {\\n            ticks_per_microsecond: 1,\\n        };\\n        let micros = clock.try_now_us().unwrap();\\n        // SAFETY: as in `corrected`.\\n        let after = unsafe { core::arch::x86_64::_rdtsc() };\\n        OFFSET.with(|offset| offset.set(0));\\n        let range = before.wrapping_add(OFFSET_TICKS)..=after.wrapping_add(OFFSET_TICKS);","new":"    /// The raw counter moved by this thread\'s offset; the raw counter\\n    /// itself on every other test thread.\\n    fn corrected() -> u64 {\\n        raw_counter().wrapping_add(OFFSET.with(core::cell::Cell::get))\\n    }\\n\\n    #[cfg(target_arch = \\"x86_64\\")]\\n    fn raw_counter() -> u64 {\\n        // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n        unsafe { core::arch::x86_64::_rdtsc() }\\n    }\\n\\n    #[cfg(not(target_arch = \\"x86_64\\"))]\\n    fn raw_counter() -> u64 {\\n        0\\n    }\\n\\n    #[cfg(target_arch = \\"x86_64\\")]\\n    #[test]\\n    fn the_clock_reads_the_platforms_counter_where_one_is_named() {\\n        // Seconds at any real rate: a raw read would stay far below it.\\n        const OFFSET_TICKS: u64 = 1 << 50;\\n        on_counter(corrected);\\n        OFFSET.with(|offset| offset.set(OFFSET_TICKS));\\n        // SAFETY: as in `corrected`.\\n        let before = unsafe { core::arch::x86_64::_rdtsc() };\\n        let ticks = Clock::ticks();\\n        let clock = Clock {\\n            ticks_per_microsecond: 1,\\n        };\\n        let micros = clock.try_now_us().unwrap();\\n        // SAFETY: as in `corrected`.\\n        let after = unsafe { core::arch::x86_64::_rdtsc() };\\n        OFFSET.with(|offset| offset.set(0));\\n        let range = before.wrapping_add(OFFSET_TICKS)..=after.wrapping_add(OFFSET_TICKS);"},{"path":"crates/stela-engine/src/machine/engine/tests.rs","old":"mod arena;\\nmod context_id;\\nmod cycles_native;\\nmod exits;\\nmod fast_ipi_native;\\nmod floating_point_traps;\\nmod instructions_native;\\nmod native_exceptions;\\nmod one_sided;\\nmod permission_kept;\\nmod process_switching;\\nmod pstate_features;\\nmod recovery;\\nmod retire_cost;\\nmod shared_code;\\nmod sharing;\\nmod stage2_syndrome;\\nmod table_base;\\nmod tagged;\\nmod thread_switch;\\nmod timer_native;","new":"mod arena;\\nmod context_id;\\n#[cfg(target_arch = \\"x86_64\\")]\\nmod cycles_native;\\nmod exits;\\n#[cfg(target_arch = \\"x86_64\\")]\\nmod fast_ipi_native;\\nmod floating_point_traps;\\n#[cfg(target_arch = \\"x86_64\\")]\\nmod instructions_native;\\n#[cfg(target_arch = \\"x86_64\\")]\\nmod native_exceptions;\\nmod one_sided;\\nmod permission_kept;\\nmod process_switching;\\nmod pstate_features;\\nmod recovery;\\nmod retire_cost;\\nmod shared_code;\\nmod sharing;\\nmod stage2_syndrome;\\nmod table_base;\\nmod tagged;\\nmod thread_switch;\\n#[cfg(target_arch = \\"x86_64\\")]\\nmod timer_native;"},{"path":"crates/stela-engine/src/memory/binding/lifecycle.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\"))]\\nmod tests;"},{"path":"crates/stela-engine/src/machine/engine/parallel/tests.rs","old":"/// A DSB completes natively while this PE has no maintenance outstanding,\\n/// in any state and across derived state changes, and exits to the engine\\n/// once a post or an open code page cell leaves it something to complete;\\n/// the engine\'s DSB completes that and reopens the native path.\\n#[test]\\nfn native_dsb_completes_only_without_outstanding_maintenance() {","new":"/// A DSB completes natively while this PE has no maintenance outstanding,\\n/// in any state and across derived state changes, and exits to the engine\\n/// once a post or an open code page cell leaves it something to complete;\\n/// the engine\'s DSB completes that and reopens the native path.\\n#[cfg(target_arch = \\"x86_64\\")]\\n#[test]\\nfn native_dsb_completes_only_without_outstanding_maintenance() {"},{"path":"crates/stela-engine/src/floating/tests.rs","old":"#[cfg(all(feature = \\"std\\", target_arch = \\"x86_64\\"))]\\nmod changed_native;\\nmod fused_native;\\nmod half_conversion_native;\\nmod traps;","new":"#[cfg(all(feature = \\"std\\", target_arch = \\"x86_64\\"))]\\nmod changed_native;\\n#[cfg(all(feature = \\"std\\", target_arch = \\"x86_64\\"))]\\nmod fused_native;\\n#[cfg(all(feature = \\"std\\", target_arch = \\"x86_64\\"))]\\nmod half_conversion_native;\\nmod traps;"},{"path":"crates/stela-compiler/src/x86_64/block.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests;"},{"path":"crates/stela-engine/src/machine/engine/tests.rs","old":"/// SEVL and a WFE that finds an event set complete natively on the event\\n/// register in any state and across derived state changes; a WFE that finds\\n/// it clear exits for the engine to wait.\\n#[test]\\nfn event_instructions_complete_natively_on_the_event_register() {","new":"/// SEVL and a WFE that finds an event set complete natively on the event\\n/// register in any state and across derived state changes; a WFE that finds\\n/// it clear exits for the engine to wait.\\n#[cfg(target_arch = \\"x86_64\\")]\\n#[test]\\nfn event_instructions_complete_natively_on_the_event_register() {"},{"path":"crates/stela-engine/src/machine/engine/tests.rs","old":"/// CLREX completes natively on the frame\'s monitor while the engine holds\\n/// none of its own, in any state; with an engine monitor it exits for the\\n/// engine to clear it.\\n#[test]\\nfn clrex_completes_natively_while_the_monitor_lives_in_the_frame() {","new":"/// CLREX completes natively on the frame\'s monitor while the engine holds\\n/// none of its own, in any state; with an engine monitor it exits for the\\n/// engine to clear it.\\n#[cfg(target_arch = \\"x86_64\\")]\\n#[test]\\nfn clrex_completes_natively_while_the_monitor_lives_in_the_frame() {"},{"path":"crates/stela-engine/src/machine/engine/tests.rs","old":"    #[cfg(host_memory)]\\n    fn context_entry(&mut self, code: NativeCode) -> Option<usize> {","new":"    #[cfg(all(host_memory, target_arch = \\"x86_64\\"))]\\n    fn context_entry(&mut self, code: NativeCode) -> Option<usize> {"},{"path":"crates/stela-driver-storage/src/rtsx/tests.rs","old":"    /// The counter the host\'s clock reads, virtual under `test_clock`.\\n    fn ticks() -> u64 {\\n        crate::test_clock::read().unwrap_or_else(|| {\\n            // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n            unsafe { core::arch::x86_64::_rdtsc() }\\n        })\\n    }","new":"    /// The counter the host\'s clock reads, virtual under `test_clock`.\\n    fn ticks() -> u64 {\\n        crate::test_clock::read().unwrap_or_else(|| {\\n            #[cfg(target_arch = \\"x86_64\\")]\\n            {\\n                // SAFETY: RDTSC has no memory effects; x86-64 always has it.\\n                unsafe { core::arch::x86_64::_rdtsc() }\\n            }\\n            #[cfg(not(target_arch = \\"x86_64\\"))]\\n            {\\n                0\\n            }\\n        })\\n    }"},{"path":"crates/stela-driver-storage/src/rtsx/tests.rs","old":"            #[cfg(not(target_arch = \\"x86_64\\"))]\\n            {\\n                0\\n            }","new":"            #[cfg(not(target_arch = \\"x86_64\\"))]\\n            {\\n                0u64\\n            }"},{"path":"crates/stela-engine/src/platform/cpu.rs","old":"/// Tests also run blocks on the instructions the host\'s SIGILL models provide.\\n#[cfg(all(feature = \\"std\\", test))]\\npub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {\\n    stela_compiler::x86_64::modeled::host().supports(target)\\n}","new":"/// Tests also run blocks on the instructions the host\'s SIGILL models provide.\\n#[cfg(all(feature = \\"std\\", test, target_arch = \\"x86_64\\"))]\\npub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {\\n    stela_compiler::x86_64::modeled::host().supports(target)\\n}"},{"path":"crates/stela-engine/src/platform/cpu.rs","old":"/// Tests also run blocks on the instructions the host\'s SIGILL models provide.\\n#[cfg(all(feature = \\"std\\", test, target_arch = \\"x86_64\\"))]\\npub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {\\n    stela_compiler::x86_64::modeled::host().supports(target)\\n}","new":"/// Tests also run blocks on the instructions the host\'s SIGILL models provide.\\n#[cfg(all(feature = \\"std\\", test, target_arch = \\"x86_64\\"))]\\npub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {\\n    stela_compiler::x86_64::modeled::host().supports(target)\\n}\\n/// On non-x86_64 hosts in tests, only targets the host itself supports.\\n#[cfg(all(feature = \\"std\\", test, not(target_arch = \\"x86_64\\")))]\\npub(crate) fn admitted(target: stela_compiler::TargetCpu) -> bool {\\n    target.supported()\\n}"},{"path":"crates/stela-compiler/src/block.rs","old":"#[cfg(test)]\\nmod tests;","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests;"},{"path":"crates/stela-compiler/src/x86_64/ordered.rs","old":"#[cfg(test)]\\nmod tests {","new":"#[cfg(all(test, target_arch = \\"x86_64\\", any(target_os = \\"macos\\", target_os = \\"linux\\")))]\\nmod tests {"},{"path":"crates/stela-dev/src/input.rs","old":"    #[test]\\n    fn memory_inputs_are_bounded() -> Result<()> {","new":"    #[cfg(target_arch = \\"x86_64\\")]\\n    #[test]\\n    fn memory_inputs_are_bounded() -> Result<()> {"}]')


def replay(content, changes):
    """Return (new contents, outcomes); refuse any unrecognized source state."""
    outcomes = []
    for i, edit in enumerate(changes):
        old, new = edit['old'], edit['new']
        # Check new first: a final patch can contain its previous old text.
        if new in content:
            outcomes.append('already')
        elif old in content:
            n = content.count(old)
            if n != 1:
                raise ValueError(f'ambiguous source: {n} occurrences of expected snippet')
            content = content.replace(old, new, 1)
            outcomes.append('change')
        elif any(later['new'] in content for later in changes[i + 1:]):
            # e.g., a tiny edit to `0u64` superseded an earlier whole-function edit.
            outcomes.append('superseded')
        else:
            raise ValueError(f'expected original or edited snippet not found (change {i+1}/{len(changes)})')
    return content, outcomes


def execute(args, repo, log_dir):
    log_dir.mkdir(parents=True, exist_ok=True)
    env = os.environ.copy()
    env['CARGO_BUILD_JOBS'] = '1'
    steps = [('compile', ['cargo','test','--workspace','--no-run','--jobs','1'])]
    if args.run:
        steps.append(('run', ['cargo','test','--workspace','--jobs','1']))
    results = []
    for name, cmd in steps:
        print(f'Running: {" ".join(cmd)}',flush=True)
        with (log_dir/f'{name}.log').open('w') as log:
            try:
                result = subprocess.run(cmd,cwd=repo,stdout=log,stderr=subprocess.STDOUT,env=env)
                status=result.returncode
            except FileNotFoundError:
                status=127
                log.write('Cargo not found; activate Rustup with: source "$HOME/.cargo/env"\n')
        results.append({'step':name,'command':cmd,'exit_code':status,'log':str(log_dir/f'{name}.log')})
        print(f'  {name}: {"PASS" if status == 0 else "FAIL"} ({status})')
        if status != 0:
            break
    (log_dir/'result.json').write_text(json.dumps(results,indent=2)+'\n')
    return results[-1]['exit_code'] if results else 0


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo',type=Path,default=Path('~/DragonHub/DragonSilicon').expanduser())
    parser.add_argument('--apply',action='store_true',help='Apply verified text replacements, with backups; default is dry run')
    parser.add_argument('--compile',action='store_true',help='Run cargo test --workspace --no-run (only with --apply or an already patched tree)')
    parser.add_argument('--run',action='store_true',help='After successful compilation, run the full workspace tests')
    args=parser.parse_args()
    repo=args.repo.expanduser().resolve()
    if not (repo/'Cargo.toml').is_file():
        parser.error(f'Not a Rust workspace: {repo}')
    by_path=collections.OrderedDict()
    for p in PATCHES:
        by_path.setdefault(p['path'],[]).append(p)
    pending={}; reports=[]; errors=[]
    for rel, group in by_path.items():
        target=(repo/rel).resolve()
        if not target.is_relative_to(repo) or not target.is_file():
            errors.append(f'{rel}: file missing or outside repository')
            continue
        old=target.read_text()
        try:
            new, outcomes=replay(old,group)
        except ValueError as exc:
            errors.append(f'{rel}: {exc}')
            continue
        pending[rel]=(old,new)
        reports.append({'file':rel,'changed_edits':outcomes.count('change'), 'already':outcomes.count('already'), 'superseded':outcomes.count('superseded')})
    print(f'DragonSilicon Apple M2 repair replay; repository: {repo}')
    print(f'Patches: {len(PATCHES)} recorded edits across {len(by_path)} files')
    for r in reports:
        print(f"  {r['file']}: {r['changed_edits']} changes needed, {r['already']} present, {r['superseded']} superseded")
    if errors:
        print('ABORT: conflicts detected; no files changed.',file=sys.stderr)
        for x in errors:
            print('  '+x,file=sys.stderr)
        return 2
    changed=[(rel,old,new) for rel,(old,new) in pending.items() if new!=old]
    if changed and not args.apply:
        print(f'DRY RUN: {len(changed)} files would change. Add --apply to write them.')
        if args.compile or args.run:
            print('Cannot run checks against un-applied repairs; apply or use your already edited Mac tree.')
            return 2
        return 0
    now=datetime.datetime.now().strftime('%Y%m%d-%H%M%S')
    output=repo/'.dragonhub-repair-reports'/now
    if args.apply and changed:
        backup=output/'backups'
        for rel,old,new in changed:
            back=backup/rel
            back.parent.mkdir(parents=True,exist_ok=True)
            shutil.copy2(repo/rel,back)
        for rel,old,new in changed:
            target=repo/rel
            tmp=target.with_name(target.name+'.dragonhub-temp')
            tmp.write_text(new)
            tmp.chmod(target.stat().st_mode & 0o777)
            os.replace(tmp,target)
        print(f'Applied changes to {len(changed)} files. Original copies: {backup}')
    elif not changed:
        print('All recorded edits are already present or superseded by later edits.')
    if args.compile or args.run:
        return execute(args,repo,output)
    return 0

if __name__=='__main__':
    raise SystemExit(main())
