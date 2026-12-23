#!/usr/bin/env python3
"""Alpha013 scalable host-admission candidate, applied ONLY to an isolated Mac stage.
Not a software-atomicity implementation; logs distinguish execution from compile-only coverage.
"""
import argparse, difflib, hashlib, json, os, platform, re, subprocess, sys, zipfile
from pathlib import Path

MEM='crates/stela-engine/src/system/process_memory/scalable/tests.rs'
SME='crates/stela-engine/src/machine/engine/scalable/tests.rs'
PINS={MEM:'ab7c246a0b9988855983c32fad4506e6e969bfe24c5490647ca9e07ae650cb48',SME:'2f373dab100711e0876ec4098286520343f3634082b094f6bc451d5b0646c622'}
NAMES=['checked_entry_owns_source_and_executes_same_snapshot_domain','source_sca_and_lse2_requirements_decline_before_prefix','helper_za_sp_and_feature_failures_precede_prefix','q16_native_aligned_residue8_and_other_residues','checked_q16_translation_permission_order_and_prefix','every_sve_and_sme_form_of_the_sme_chips_runs_or_is_undefined']

def sha(b): return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1: raise ValueError('Unexpected reference context: '+repr(a[:150]))
    return s.replace(a,b,1)

def edit_test(s,name,fn):
    marker='fn '+name+'() {'; start=s.index(marker); end=s.find('\n#[test]',start+len(marker))
    if end<0: end=len(s)
    return s[:start]+fn(s[start:end])+s[end:]

# Compile with the real detected target first. A modeled wide target is only
# ever passed to the pure compiler, never to PreparedScalableLeaf or a native call.
MEM_HELPER='''
    // Native coverage remains identical on capable hosts. On narrower hosts,
    // try their actual target first (e.g. a CX16 store need not require a load
    // capability). If the compiler cannot emit this case, verify the *typed*
    // missing-host-feature refusal and compile the same source for the modeled
    // wide target, without mapping or running it. This is not native coverage.
    pub(super) fn alpha013_case_target(
        words: &[u32], sme_version: u64, requested: TargetCpu,
    ) -> Option<TargetCpu> {
        use stela_compiler::{CompileErrorKind, Options, UnsupportedReason,
            block::{BlockProfile, Features}};
        if requested.supported() {
            return Some(requested);
        }
        let actual = TargetCpu::detect();
        let source: Vec<u8> = words.iter().flat_map(|word| word.to_le_bytes()).collect();
        let compile = |target| {
            let options = Options::new(BlockProfile::new(Features::LEAF | Features::CONTEXT), target)
                .with_scalable(profile(VL, sme_version, ScalableMode::new(true, true)));
            stela_compiler::compile(&source, GuestAddress(PC), &options)
        };
        match compile(actual) {
            Ok(_) => {
                assert!(actual.supported());
                eprintln!("ALPHA013 NATIVE_RECIPE words={words:08x?} target={}", actual.id());
                Some(actual)
            }
            Err(error) => {
                let required = match &error.kind {
                    CompileErrorKind::SmeMemory(reason) if reason.available == actual => reason.required,
                    CompileErrorKind::Unsupported(UnsupportedReason::HostCapabilityRequired { required, .. }) => *required,
                    _ => panic!("unexpected scalable compile error for {words:08x?}: {error}"),
                };
                assert!(!actual.supports(required), "refusal must name a genuinely absent capability");
                assert!(requested.supports(required), "original modeled recipe must satisfy the refusal");
                let model = compile(requested).expect("wide compile-only reference must succeed");
                assert!(!model.native.x86_64_code.is_empty());
                eprintln!("ALPHA013 NATIVE_NOT_EXECUTED words={words:08x?} required={} actual={} reason=typed-host-refusal; modeled_compile=pass", required.id(), actual.id());
                None
            }
        }
    }
'''

def mem_candidate(s):
    s=once(s,'    pub(super) fn wide_target() -> TargetCpu {',MEM_HELPER+'\n    pub(super) fn wide_target() -> TargetCpu {')
    # For baseline-capable cases the actual original recipe and all assertions are used.
    def checked(t):
        return once(t,'        let mut f = Fixture::build(Program {\n            words: &[MOV_X3_SEVEN, word, RET_X30],','        let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, word, RET_X30], 1, target) else {\n            continue; // exact compile refusal already asserted and logged\n        };\n        let mut f = Fixture::build(Program {\n            words: &[MOV_X3_SEVEN, word, RET_X30],') if t.count('        let mut f = Fixture::build(Program {\n            words: &[MOV_X3_SEVEN, word, RET_X30],')==1 else once(t,'    ] {\n        let mut f = Fixture::build(Program {\n            words: &[MOV_X3_SEVEN, word, RET_X30],\n            guest_base: PC,\n            ram_base,','    ] {\n        let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, word, RET_X30], 1, target) else {\n            continue; // exact compile refusal already asserted and logged\n        };\n        let mut f = Fixture::build(Program {\n            words: &[MOV_X3_SEVEN, word, RET_X30],\n            guest_base: PC,\n            ram_base,')
    s=edit_test(s,NAMES[0],checked)
    s=edit_test(s,NAMES[1],lambda t:once(t,'        let mut f = Fixture::new(word, wide_target(), TargetCpu::Baseline, None);','        let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, word, RET_X30], 1, wide_target()) else {\n            continue; // exact compiler refusal; domain refusal remains unexecuted\n        };\n        let mut f = Fixture::new(word, target, TargetCpu::Baseline, None);'))
    def helper(t):
        a=t.index('    for cpacr in ['); b=t.index('    let mut f = Fixture::new(\n        LD1B_Z1_P0_SP,')
        block=t[a:b]
        assert block.count('wide_target(), wide_target()')==2
        block=block.replace('wide_target(), wide_target()','target, target')
        block='    if let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, LD1Q_ZA_P0_X5, RET_X30], 1, wide_target()) {\n'+''.join('    '+line if line.strip() else line for line in block.splitlines(True))+'    }\n'
        return t[:a]+block+t[b:]
    s=edit_test(s,NAMES[2],helper)
    s=edit_test(s,NAMES[3],lambda t:once(t,'        for residue in [0, 8, 1, 15] {\n            let mut f = Fixture::new(word, wide_target(), wide_target(), None);','        let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, word, RET_X30], 1, wide_target()) else {\n            continue;\n        };\n        for residue in [0, 8, 1, 15] {\n            let mut f = Fixture::new(word, target, target, None);'))
    def q16(t):
        t=once(t,'        for translation in [false, true] {\n            let mut f = if word == ST2Q_Z1_P0_X5 {','        let sme_version = if word == ST2Q_Z1_P0_X5 { 2 } else { 1 };\n        let Some(target) = alpha013_case_target(&[MOV_X3_SEVEN, word, RET_X30], sme_version, wide_target()) else {\n            continue;\n        };\n        for translation in [false, true] {\n            let mut f = if word == ST2Q_Z1_P0_X5 {')
        t=once(t,'                    wide_target(),\n                    wide_target(),','                    target,\n                    target,')
        return once(t,'Fixture::new(word, wide_target(), wide_target(), Some((11, translation)))','Fixture::new(word, target, target, Some((11, translation)))')
    return edit_test(s,NAMES[4],q16)

SME_BRANCH='''                            // This test prepares forms; the pure compiler can additionally
                            // check guest decoding when the detected host cannot install a leaf.
                            // Never change machine.target or install/run modeled-host bytes.
                            let missing = match &error {
                                PreparationError::Compile(stela_compiler::CompileError {
                                    kind: stela_compiler::CompileErrorKind::SmeMemory(reason), ..
                                }) if reason.available == machine.target => Some(reason.required),
                                PreparationError::Compile(stela_compiler::CompileError {
                                    kind: stela_compiler::CompileErrorKind::Unsupported(
                                        stela_compiler::UnsupportedReason::HostCapabilityRequired { required, .. }), ..
                                }) => Some(*required),
                                _ => None,
                            };
                            if let Some(required) = missing {
                                let model = machine.target.with_atomic_load16().with_cx16();
                                if !machine.target.supports(required) && model.supports(required) {
                                    let source: Vec<u8> = [word, RET_X30].iter().flat_map(|word| word.to_le_bytes()).collect();
                                    let options = leaf_options(profile, model);
                                    if let Ok(compiled) = stela_compiler::compile(&source, GuestAddress(BASE), &options) {
                                        assert!(!compiled.native.x86_64_code.is_empty());
                                        compiled_only += 1;
                                        handled = true;
                                        continue;
                                    }
                                }
                            }
'''

def sme_candidate(s):
    def f(t):
        t=once(t,'    let mut runs = 0;\n    let mut undefined = 0;','    let mut runs = 0;\n    let mut undefined = 0;\n    let mut compiled_only = 0;')
        t=once(t,'                        Err(error) => {\n                            assert!(', '                        Err(error) => {\n'+SME_BRANCH+'                            assert!(')
        return once(t,'    assert!(runs > 25_000 && undefined > 1_000, "{runs} {undefined}");','    eprintln!("ALPHA013 SME_PREPARATION native_prepared={runs} compile_only={compiled_only} guest_undefined={undefined}");\n    assert!(runs + compiled_only > 25_000 && undefined > 1_000, "{runs} {compiled_only} {undefined}");')
    return edit_test(s,NAMES[5],f)

def candidate(path, data):
    if sha(data)!=PINS[path]: raise ValueError('Pinned source mismatch '+path+' '+sha(data))
    return (mem_candidate if path==MEM else sme_candidate)(data.decode()).encode()

def stage_open(stage):
    stage=stage.expanduser().resolve(); root=stage/'source'; evidence=stage/'evidence'
    m=json.loads((stage/'alpha013.json').read_text())
    if str(stage)!=m['stage'] or root.resolve()!=root or evidence.resolve()!=evidence or root==Path(m['original']).resolve(): raise ValueError('Unsafe stage')
    if m['external_links']: raise ValueError('External links were recorded; do not build')
    return stage,root,evidence

def patch(stage, apply):
    stage,root,evidence=stage_open(stage)
    if not (evidence/'candidate').is_dir(): raise ValueError('First complete prior Alpha013 baseline and MXCSR candidate')
    changes=[]
    for rel in PINS:
        p=root/rel
        if p.resolve()!=p: raise ValueError('Symlink in patch path')
        original=p.read_bytes(); modified=candidate(rel,original); changes.append((rel,p,original,modified))
    diff=''.join(''.join(difflib.unified_diff(a.decode().splitlines(True),b.decode().splitlines(True),fromfile='a/'+rel,tofile='b/'+rel)) for rel,_,a,b in changes)
    if not apply:
        print(diff); return
    out=evidence/'fix01';out.mkdir()
    (out/'candidate.diff').write_text(diff)
    for rel,p,a,b in changes:
        backup=out/'before'/rel;backup.parent.mkdir(parents=True,exist_ok=True);backup.write_bytes(a)
        updated=out/'after'/rel;updated.parent.mkdir(parents=True,exist_ok=True);updated.write_bytes(b)
    for rel,p,a,b in changes:
        if p.read_bytes()!=a: raise ValueError('File changed during patch preparation: '+rel)
    for rel,p,a,b in changes: p.write_bytes(b)
    (out/'applied.json').write_text(json.dumps({rel:{'before':sha(a),'after':sha(b)} for rel,p,a,b in changes},indent=2))
    print('Applied candidate to isolated source only:',root)

def verify(stage):
    stage,root,evidence=stage_open(stage); fix=evidence/'fix01'
    changes=json.loads((fix/'applied.json').read_text())
    for rel,meta in changes.items():
        if sha((root/rel).read_bytes())!=meta['after']: raise ValueError('Candidate changed after application: '+rel)
    out=Path(__import__('tempfile').mkdtemp(prefix='verify-',dir=fix)); env=dict(os.environ,CARGO_BUILD_JOBS='1',CARGO_TARGET_DIR=str(stage/'cargo-target'),CARGO_NET_OFFLINE='true',RUST_BACKTRACE='1')
    env['PATH']=str(Path.home()/'.cargo/bin')+os.pathsep+env.get('PATH','')
    cmd=['cargo','+1.99.1','test','--locked','--offline','--target','x86_64-apple-darwin','-p','stela-engine','--lib']
    results=[]
    def run(label,args):
        print('Running',label,flush=True); log=out/(label+'.log')
        with log.open('x') as f: rc=subprocess.run(args,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT).returncode
        t=log.read_text(errors='replace'); m=re.findall(r'^test result: .*? (\d+) passed; (\d+) failed; (\d+) ignored;.*$',t,re.M)
        row={'label':label,'command':args,'exit':rc,'counts':list(map(int,m[-1])) if m else None,'failed':re.findall(r'^test (.*?) \.\.\. FAILED$',t,re.M),'coverage_markers':[x for x in t.splitlines() if 'ALPHA013 NATIVE_NOT_EXECUTED' in x or 'ALPHA013 SME_PREPARATION' in x or 'ALPHA013 translated MXCSR' in x]}
        results.append(row); print(label,rc,row['counts'],flush=True); return row
    run('rustc',['rustc','+1.99.1','-vV']);run('rosetta',['arch','-x86_64','/usr/bin/uname','-m'])
    for name in NAMES:
        r=run(name,cmd+[name,'--','--test-threads=1','--nocapture'])
        if r['counts'] is None or sum(r['counts'])!=1: break
    targeted_complete=all(any(r['label']==name and r['counts'] is not None and sum(r['counts'])==1 for r in results) for name in NAMES)
    full=run('full-engine',cmd+['--','--test-threads=1','--show-output'])
    complete=full['counts'] is not None and sum(full['counts'])==1944
    coverage=[x for r in results for x in r['coverage_markers']]
    report={'source':str(root),'results':results,'complete_original_inventory':complete,'six_targeted_tests_completed':targeted_complete,'runtime_coverage_limited':any('NATIVE_NOT_EXECUTED' in x or ('compile_only=' in x and not re.search(r'compile_only=0\b',x)) for x in coverage),'note':'Passing tests can include typed host refusals and compile-only cases; no unsupported-host native semantics are established.'}
    before=evidence/'baseline.json'
    if before.is_file():
        prior=json.loads(before.read_text())['full']; report['failure_delta']={'no_longer_failed':sorted(set(prior['failed_tests'])-set(full['failed'])),'new_failures':sorted(set(full['failed'])-set(prior['failed_tests']))}
    (out/'summary.json').write_text(json.dumps(report,indent=2));print('Report:',out/'summary.json')
    return full['exit'] if complete and targeted_complete else 1

def bundle(stage):
    stage,root,evidence=stage_open(stage)
    dest=stage.parent/(stage.name+'-Fix01-Evidence.zip')
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        for p in evidence.rglob('*'):
            if p.is_file() and not p.is_symlink(): z.write(p,p.relative_to(stage))
    with zipfile.ZipFile(dest) as z:
        if z.testzip() is not None: raise ValueError('ZIP CRC failure')
    print('Evidence:',dest,'SHA256:',sha(dest.read_bytes()))

def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument('action',choices=['preview','apply','verify','bundle']);p.add_argument('--stage',type=Path,required=True);a=p.parse_args()
    if platform.system()!='Darwin' or platform.machine()!='arm64': raise ValueError('Run on native Mac ARM64, not Fedora')
    if a.action in ('preview','apply'): patch(a.stage,a.action=='apply')
    elif a.action=='verify': return verify(a.stage)
    else: bundle(a.stage)
    return 0
if __name__=='__main__':
    try: sys.exit(main())
    except (ValueError,OSError,RuntimeError,subprocess.CalledProcessError) as e: sys.exit('STOP: '+str(e))
