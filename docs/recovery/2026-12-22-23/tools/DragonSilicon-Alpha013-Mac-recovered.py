#!/usr/bin/env python3
"""Alpha013 Mac-only staged reconciliation. No Git writes or original-tree edits."""
import argparse, hashlib, json, os, platform, re, shutil, subprocess, sys, tempfile, time, zipfile
from pathlib import Path

PIN = {
 'crates/stela-engine/src/floating/tests/fused_native.rs': 'f98ea879f57dcb6a9b5e2a8c0915a6c8d210e32c9663565501ce302c9e25b6cf',
 'crates/stela-engine/src/floating/minmax/tests/native.rs': '5c111b02a0a7d0350c0e559367ac21d072c0dac0c2e29577c532d9dd66b15e2a',
 'crates/stela-engine/src/floating/arithmetic/tests/native.rs': 'f66c018fdfb687840d4ef85864a55021899708dc79ffb282f957f16b0bc74558',
}
REVIEW = list(PIN) + [
 'crates/stela-engine/src/system/process_memory/scalable/tests.rs',
 'crates/stela-engine/src/machine/engine/scalable/tests.rs',
 'crates/stela-engine/src/execution/checked_memory/tests.rs',
 'crates/stela-engine/src/execution/checked_memory.rs',
 'crates/stela-engine/src/memory/domain/profile.rs',
 'crates/stela-compiler/src/target.rs',
 'crates/stela-compiler/src/target/mod.rs',
 'crates/stela-compiler/src/target/tests.rs',
]
HELPER = '''// Test the effective host environment, not a control word the translation
// layer never admitted. Native hosts must still accept the exact test input.
fn translated_mxcsr_host() -> bool {
    #[cfg(target_os = "macos")]
    {
        use core::ffi::{c_char, c_int, c_void};
        static TRANSLATED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
        *TRANSLATED.get_or_init(|| {
            unsafe extern "C" {
                fn sysctlbyname(name: *const c_char, old: *mut c_void,
                    old_length: *mut usize, new: *mut c_void, new_length: usize) -> c_int;
            }
            let mut value: c_int = 0;
            let mut len = core::mem::size_of::<c_int>();
            // SAFETY: sysctl receives a terminated name and live sized output.
            let rc = unsafe { sysctlbyname(c"sysctl.proc_translated".as_ptr(),
                (&mut value as *mut c_int).cast(), &mut len,
                core::ptr::null_mut(), 0) };
            rc == 0 && len == core::mem::size_of::<c_int>() && value == 1
        })
    }
    #[cfg(not(target_os = "macos"))]
    { false }
}

fn check_requested_mxcsr(requested: u32, effective: u32) {
    if requested != effective {
        assert!(translated_mxcsr_host(),
            "native host did not accept MXCSR {requested:#06x}: {effective:#06x}");
        // Retain explicit evidence of the translated host's input coverage.
        static SEEN: std::sync::OnceLock<std::sync::Mutex<std::collections::BTreeSet<(u32, u32)>>> = std::sync::OnceLock::new();
        if SEEN.get_or_init(Default::default).lock().unwrap().insert((requested, effective)) {
            eprintln!("ALPHA013 translated MXCSR requested={requested:#06x} effective={effective:#06x}");
        }
    }
}

'''

def sha(data): return hashlib.sha256(data).hexdigest()
def once(text, old, new):
    if text.count(old) != 1: raise ValueError('unexpected source layout: ' + repr(old))
    return text.replace(old,new,1)

def candidate(path, blob):
    if sha(blob) != PIN[path]: raise ValueError(f'changed from pinned reference: {path}: {sha(blob)}')
    text = blob.decode('utf-8')
    text = once(text, '\nfn check(', '\n'+HELPER+'fn check(')
    text = once(text, '\n    set_mxcsr(caller);\n', '\n    set_mxcsr(caller);\n    let effective_csr = mxcsr();\n')
    old = '    assert_eq!(actual_csr & !status, caller, "MXCSR {operand:?}");' if 'arithmetic/' in path else '    assert_eq!(actual_csr, caller, "MXCSR {operand:?}");'
    new = ('    check_requested_mxcsr(caller, effective_csr);\n'
           + ('    assert_eq!(actual_csr & !status, effective_csr & !status, "MXCSR {operand:?}");' if 'arithmetic/' in path else '    assert_eq!(actual_csr, effective_csr, "MXCSR {operand:?}");'))
    # Also verify that restoring the original host environment worked before assertions run.
    text = once(text, '    let actual_csr = mxcsr();\n    set_mxcsr(saved);', '    let actual_csr = mxcsr();\n    set_mxcsr(saved);\n    let restored_csr = mxcsr();\n    assert_eq!(restored_csr, saved, "MXCSR test restore");')
    return once(text, old, new).encode('utf-8')

def capture(root, evidence, name):
    dst=evidence/name; dst.mkdir()
    manifest={}
    for rel in REVIEW:
        p=root/rel
        if p.is_file() and not p.is_symlink():
            out=dst/rel; out.parent.mkdir(parents=True,exist_ok=True)
            data=p.read_bytes(); out.write_bytes(data); manifest[rel]=sha(data)
        else: manifest[rel]=None
    (dst/'sha256.json').write_text(json.dumps(manifest,indent=2)+'\n')
    return manifest

def prepare(src):
    src=src.expanduser().resolve()
    if not (src/'crates/stela-engine/Cargo.toml').is_file(): raise ValueError('Missing DragonSilicon source')
    stage=Path(tempfile.mkdtemp(prefix='DragonSilicon-Alpha013-Mac-',dir=src.parent))
    print('Staging:',stage,flush=True)
    root=stage/'source'; root.mkdir(); evidence=stage/'evidence'; evidence.mkdir()
    subprocess.run(['rsync','-a','--exclude=/.git','--exclude=.git','--exclude=/target','--exclude=/.tools','--exclude=/Alpha[0-9][0-9][0-9]','--',str(src)+'/',str(root)+'/'],check=True)
    # Do not build through an external symlink that might touch the original tree.
    links=[]
    for p in root.rglob('*'):
        if p.is_symlink():
            try: p.resolve().relative_to(root)
            except (ValueError,RuntimeError): links.append(str(p.relative_to(root)))
    (evidence/'external-links.json').write_text(json.dumps(links,indent=2))
    before=capture(root,evidence,'before')
    (stage/'alpha013.json').write_text(json.dumps({'original':str(src),'stage':str(stage),'external_links':links,'before':before},indent=2))
    return stage

def open_stage(stage):
    stage=stage.expanduser().resolve(); root=stage/'source'; evidence=stage/'evidence'
    meta=json.loads((stage/'alpha013.json').read_text())
    if str(stage)!=meta['stage'] or root.resolve()!=root or evidence.resolve()!=evidence or root==Path(meta['original']): raise ValueError('unsafe stage')
    return stage,root,evidence,meta

def patch(stage):
    stage,root,evidence,meta=open_stage(stage)
    if not (evidence/'baseline.json').exists(): raise ValueError('Run baseline first')
    baseline=json.loads((evidence/'baseline.json').read_text())
    if not baseline.get('completed_inventory'): raise ValueError('Baseline did not complete 1944 tests; inspect logs')
    edits={}
    for rel in PIN:
        p=root/rel
        if p.resolve()!=p: raise ValueError('symlink in patch path')
        edits[p]=candidate(rel,p.read_bytes())
    # All files are preflighted before the first write.
    import difflib
    diff=''.join(''.join(difflib.unified_diff(p.read_text().splitlines(True), data.decode().splitlines(True),fromfile='a/'+str(p.relative_to(root)),tofile='b/'+str(p.relative_to(root)))) for p,data in edits.items())
    with (evidence/'mxcsr-candidate.diff').open('x') as f: f.write(diff)
    for p,data in edits.items(): p.write_bytes(data)
    capture(root,evidence,'candidate')
    print('Candidate applied ONLY in:',root)

def run(stage, phase):
    stage,root,evidence,meta=open_stage(stage)
    if meta['external_links']: raise ValueError('External symlinks detected; review external-links.json before building')
    if phase=='candidate' and not (evidence/'candidate').is_dir(): raise ValueError('Apply candidate first')
    if phase=='baseline' and (evidence/'candidate').exists(): raise ValueError('Baseline must precede patch')
    out=evidence/phase; out.mkdir(exist_ok=True)
    env=dict(os.environ,CARGO_BUILD_JOBS='1',CARGO_TARGET_DIR=str(stage/'cargo-target'),CARGO_NET_OFFLINE='true',RUST_BACKTRACE='1')
    env['PATH']=str(Path.home()/'.cargo/bin')+os.pathsep+env.get('PATH','')
    cmd=['cargo','+1.99.1','test','--locked','--offline','--target','x86_64-apple-darwin','-p','stela-engine','--lib']
    results=[]
    def invoke(name,args):
        print('Running',name,flush=True)
        with (out/(name+'.log')).open('x') as f:
            proc=subprocess.run(args,cwd=root,env=env,stdout=f,stderr=subprocess.STDOUT)
        log=(out/(name+'.log')).read_text(errors='replace')
        matches=re.findall(r'^test result: .*? (\d+) passed; (\d+) failed; (\d+) ignored;.*$',log,re.M)
        summary={'name':name,'command':args,'exit':proc.returncode,'counts':list(map(int,matches[-1])) if matches else None,'failed_tests':re.findall(r'^test (.*?) \.\.\. FAILED$',log,re.M)}
        results.append(summary);print(summary,flush=True)
        return summary
    invoke('toolchain',['rustc','+1.99.1','-vV'])
    invoke('rosetta',['arch','-x86_64','/usr/bin/uname','-m'])
    if phase=='candidate':
        for name,filter_ in [('floating','floating::'),('checked-memory','execution::checked_memory'),('scalable-memory','system::process_memory::scalable::tests'),('sme-forms','every_sve_and_sme_form_of_the_sme_chips_runs_or_is_undefined')]:
            result=invoke(name,cmd+[filter_,'--','--test-threads=1','--nocapture'])
            if result['counts'] is None: break
    full=invoke('full-engine',cmd+['--','--test-threads=1','--show-output'])
    complete=full['counts'] is not None and sum(full['counts'])==1944
    report={'phase':phase,'source':str(root),'full':full,'completed_inventory':complete,'results':results}
    if phase=='candidate':
        prior=json.loads((evidence/'baseline.json').read_text())['full']
        old_fail=set(prior['failed_tests']); new_fail=set(full['failed_tests'])
        report['comparison']={'previous_failures': sorted(old_fail), 'new_failures': sorted(new_fail-old_fail), 'no_longer_failing': sorted(old_fail-new_fail), 'same_inventory_total': bool(complete and prior['counts'] and sum(prior['counts'])==sum(full['counts']))}
        print('Comparison:',report['comparison'],flush=True)
    (evidence/(phase+'.json')).write_text(json.dumps(report,indent=2)+'\n')
    print('Report:',evidence/(phase+'.json'))
    if not complete: print('INCOMPLETE: test inventory changed or build failed; no pass claim')
    return full['exit'] if complete else 1

def bundle(stage):
    stage,root,evidence,_=open_stage(stage)
    dest=stage.parent/(stage.name+'-Evidence.zip')
    with zipfile.ZipFile(dest,'x',zipfile.ZIP_DEFLATED) as z:
        for p in evidence.rglob('*'):
            if p.is_file() and not p.is_symlink(): z.write(p,p.relative_to(stage))
    with zipfile.ZipFile(dest) as z:
        if z.testzip() is not None: raise ValueError('ZIP CRC failure')
    print('Evidence ZIP:',dest)
    print('SHA256:',sha(dest.read_bytes()))

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('action',choices=['prepare','baseline','patch-mxcsr','validate','bundle'])
    ap.add_argument('--source',type=Path,default=Path.home()/'DragonHub/DragonSilicon')
    ap.add_argument('--stage',type=Path)
    a=ap.parse_args()
    if platform.system()!='Darwin' or platform.machine()!='arm64': raise ValueError('Run from native ARM64 Mac Terminal, not Fedora or Rosetta shell')
    if a.action=='prepare': prepare(a.source);return 0
    if a.stage is None: ap.error('--stage is required')
    if a.action=='baseline': return run(a.stage,'baseline')
    if a.action=='patch-mxcsr': patch(a.stage)
    if a.action=='validate': return run(a.stage,'candidate')
    if a.action=='bundle': bundle(a.stage)
    return 0
if __name__=='__main__':
    try: sys.exit(main())
    except (OSError,ValueError,RuntimeError,subprocess.CalledProcessError) as e: sys.exit('STOP: '+str(e))
