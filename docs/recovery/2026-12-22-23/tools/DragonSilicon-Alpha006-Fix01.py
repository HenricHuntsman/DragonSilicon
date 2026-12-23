#!/usr/bin/env python3
"""Fedora x86-64 DragonSilicon Alpha006. Local trusted arithmetic only. No VM or firmware."""
import argparse, hashlib, json, os, pathlib, shutil, struct, subprocess, sys, tarfile, tempfile
P=pathlib.Path
home=P.home()
base=home/'DragonHub'
ap=argparse.ArgumentParser(description=__doc__)
ap.add_argument('--source',type=P,help='Trusted DragonSilicon workspace (default: checked Alpha005 backup)')
ap.add_argument('--prepare-only',action='store_true')
args=ap.parse_args()
reports=base/'DragonSilicon-Reports'
reports.mkdir(parents=True,exist_ok=True)
out=P(tempfile.mkdtemp(prefix='Alpha006-Fix01-',dir=reports))
print('Report folder',out,flush=True)
def sha(b):return hashlib.sha256(b).hexdigest()
def note(line):
    print(line,flush=True)
    with (out/'summary.txt').open('a') as f:print(line,file=f)
def stop(reason):
    note('INCOMPLETE '+reason)
    sys.exit(1)
def run(name,cmd,cwd,seconds):
    note('Running '+' '.join(map(str,cmd)))
    with (out/(name+'.out')).open('wb') as stdout,(out/(name+'.err')).open('wb') as stderr:
        try:r=subprocess.run(cmd,cwd=cwd,stdout=stdout,stderr=stderr,timeout=seconds)
        except (OSError,subprocess.TimeoutExpired) as e:stop(str(e))
    note(name+' exit='+str(r.returncode))
    return r.returncode
# Both runners execute MOVZ X0,#n; ADD X0,X0,#m; B .+4.
# QEMU continues into a Linux exit syscall. DragonSilicon stops before that syscall stub.
pc=0x100000
cases=[(40,2),(5,12),(100,23)]
for n,m in cases:
    val=n+m
    code=struct.pack('<5I',0xd2800000|(n<<5),0x91000000|(m<<10),0x14000001,0xd2800ba8,0xd4000001)
    offset=65536
    hdr=struct.pack('<16sHHIQQQIHHHHHH',b'\x7fELF\x02\x01\x01',2,183,1,pc,64,0,0,64,56,1,0,0,0)
    seg=struct.pack('<IIQQQQQQ',1,5,0,pc-offset,pc-offset,offset+len(code),offset+len(code),65536)
    (out/f'{val}.bin').write_bytes(code)
    (out/f'{val}.elf').write_bytes((hdr+seg).ljust(offset,b'\0')+code)
    (out/f'{val}.elf').chmod(0o700)
    note(f'{n}+{m} expected {val} payload SHA256 {sha(code)}')
if args.prepare_only:sys.exit(0)
os.nice(10)
qemu=shutil.which('qemu-aarch64-static') or shutil.which('qemu-aarch64')
if not qemu:
    for folder in ('/usr/libexec/qemu-binfmt','/usr/libexec','/usr/bin'):
        for name in ('qemu-aarch64-static','qemu-aarch64'):
            path=P(folder)/name
            if path.is_file() and os.access(path,os.X_OK):qemu=str(path);break
        if qemu:break
if not qemu:stop('Locate runner with rpm -ql qemu-user-static-aarch64')
for n,m in cases:
    v=n+m
    rc=run(f'qemu-{v}',[qemu,f'./{v}.elf'],out,15)
    if rc!=v:
        for ext in ('err','out'):
            msg=(out/f'qemu-{v}.{ext}').read_text(errors='replace').strip()
            if msg:note(msg[:1800])
        stop(f'QEMU returned {rc}, expected {v}. See {out}/qemu-{v}.err')
note('QEMU arithmetic PASS')
src=args.source
if src is None:
    backup=base/'Backups/DragonSilicon-Alpha005-20261222-185827.tar.gz'
    if not backup.is_file():stop('Backup missing. Use --source with a trusted project path.')
    blob=backup.read_bytes()
    digest=sha(blob)
    if digest!='3e93d31c725b6d58379ad1c3b6d56c7b80de5126d664de4caf6200b453c67134':stop('Backup checksum mismatch')
    note('Alpha005 archive SHA256 '+digest)
    src=out/'source'
    src.mkdir()
    import io
    with tarfile.open(fileobj=io.BytesIO(blob),mode='r:gz') as t:t.extractall(src,filter='data')
src=src.resolve()
if not (src/'crates/stela-dev/Cargo.toml').is_file():stop('stela-dev missing in '+str(src))
os.environ.update(CARGO_TARGET_DIR=str(out/'build'),CARGO_BUILD_JOBS='1',CARGO_TERM_COLOR='never')
for k in ['RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_BUILD_TARGET']:os.environ.pop(k,None)
note('Building locally with one job. See build.err for progress.')
if run('build',['cargo','+1.99.1','build','--offline','--locked','-j','1','-p','stela-dev','--bin','stela-dev'],src,None):stop('Build failed. Inspect build.err')
exe=out/'build/debug/stela-dev'
if not exe.is_file():stop('Expected executable missing')
note('Executable SHA256 '+sha(exe.read_bytes()))
for n,m in cases:
    v=n+m
    name=f'dragon-{v}'
    cmd=[exe,'run-blocks',f'{v}.bin','--guest-base',hex(pc),'--stop-pc',hex(pc+12),'--block-budget','8','--cache-dir',str(out/f'cache-{v}')]
    if run(name,cmd,out,60):stop('Inspect '+name+'.err')
    try:
        obj=json.loads((out/(name+'.out')).read_text())
        x=obj['state']['x'][0]
        end=obj['pc']
    except (ValueError,KeyError,TypeError,IndexError):stop('Inspect '+name+'.out')
    (out/f'{val}.elf').chmod(0o700)
    note(f'{n}+{m} QEMU={v} DragonSilicon X0={x} PC={end}')
    if x!=v or end!=pc+12:stop('Register or stopping address mismatch')
note('PASS 3/3 ARM64 arithmetic cases. OS boot and GPU were not tested.')
