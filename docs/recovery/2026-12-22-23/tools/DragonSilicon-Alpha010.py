#!/usr/bin/env python3
"""DragonSilicon Alpha010 | Build a persistent UEFI project and run its ARM64 guest.
Default offline. Run as a regular Fedora user. No physical disk or USB attachments.
Edit source/xtask/src/boot/dragon010.inc to develop the guest. The input file
dragon_input.inc is generated on every launch. The original Alpha009 is untouched.
"""
import argparse, hashlib, json, os, re, shutil, subprocess, tempfile, time, sys
from pathlib import Path as P
HOME=P.home()/'DragonHub'
REPORTS=HOME/'DragonSilicon-Reports'
WORK=HOME/'DragonSilicon/Alpha010'
OLD=REPORTS/'Alpha009-2gpxyqg2'
GUEST=r'''// DragonSilicon Alpha010. Called after MMU activation with interrupts masked.
// x2 holds the UART base. Use the kernel stack for a real bounded copy.
// Input is ASCII, at most 80 characters plus prefix, newline and terminator.
    sub sp, sp, #128
    adr x1, dragon_input
    mov x5, sp
dragon_copy:
    ldrb w3, [x1], #1
    cmp w3, #97
    b.lo dragon_save
    cmp w3, #122
    b.hi dragon_save
    sub w3, w3, #32
dragon_save:
    strb w3, [x5], #1
    cbnz w3, dragon_copy
    mov x5, sp
dragon_send:
    ldrb w3, [x5], #1
    cbz w3, dragon_done
dragon_wait:
    ldr w4, [x2, #0x10]
    tbz w4, #1, dragon_wait
    str w3, [x2, #0x20]
    b dragon_send
dragon_done:
    add sp, sp, #128
'''
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def edit(p,a,b):
    s=p.read_text()
    require(s.count(a)==1,'Unexpected source layout in '+str(p))
    p.write_text(s.replace(a,b))
def setup(old,work):
    if work.exists():
        require((work/'alpha010.json').is_file(),'Unrecognised project folder, preserving '+str(work))
        return work/'source'
    require((old/'source/xtask/src/boot/kernel.S').is_file(),'Need the extracted Alpha009 source in '+str(old))
    log=(old/'summary.txt').read_text()
    require('Correctness 18/18' in log and 'COMPLETE |' in log and 'PASS budget side exit' in log,'Need a completed Alpha009 report')
    for line in (old/'sources.sha256').read_text().splitlines():
        h,n=line.split(maxsplit=1)
        require(digest(old/'source'/n)==h,'Modified Alpha009 file '+n)
    work.parent.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
        stage=P(tmp)/'project'
        src=stage/'source'
        def ignore(d,n):
            return ['target','.git','.tools'] if P(d)==old/'source' else ['.git']
        shutil.copytree(old/'source',src,ignore=ignore,symlinks=True)
        for p in src.rglob('*'):
            if p.is_symlink():require(p.resolve().is_relative_to(src.resolve()),'External symlink '+str(p))
        require('A9_MUL' in (src/'crates/stela-compiler/src/x86_64/region.rs').read_text(),'Missing Alpha009 optimisation')
        xt=src/'xtask'
        k=xt/'src/boot/kernel.S'
        marker='5:\n    // EL2 data aborts at an address'
        edit(k,marker,'5:\n    .include "src/boot/dragon010.inc"\n    // EL2 data aborts at an address')
        edit(k,'\nbanner:\n','\ndragon_input:\n    .include "src/boot/dragon_input.inc"\nbanner:\n')
        (k.parent/'dragon010.inc').write_text(GUEST)
        edit(xt/'build.rs','fn main() {','''fn main() {
    println!("cargo:rerun-if-changed=src/boot/dragon010.inc");
    println!("cargo:rerun-if-changed=src/boot/dragon_input.inc");''')
        anchor='fn firmware(qemu: &Path) -> Result<Firmware> {'
        edit(xt/'src/boot.rs',anchor,anchor+'''
    if let (Some(code), Some(variables)) = (std::env::var_os("DS_CODE"), std::env::var_os("DS_VARS")) {
        return Ok(Firmware { code: code.into(), variables: variables.into() });
    }''')
        (stage/'alpha010.json').write_text(json.dumps(dict(parent=str(old),original_report=digest(old/'summary.txt')),indent=2))
        stage.rename(work)
    return work/'source'
def firmware(out):
    # Prefer a matching, non-Secure-Boot x64 firmware pair supplied by Fedora.
    pairs=[]
    for d in map(P,['/usr/share/edk2/ovmf','/usr/share/OVMF','/usr/share/edk2/x64','/usr/share/qemu']):
        for tag in ['_4M','']:
            for ext in ['.fd','.qcow2','.fd.qcow2']:
                pairs.append([d/('OVMF_'+x+tag+ext) for x in ('CODE','VARS')])
        pairs.append([d/'edk2-x86_64-code.fd',d/'edk2-i386-vars.fd'])
    for f in sorted(P('/usr/share/qemu/firmware').glob('*.json')):
        try:
            j=json.loads(f.read_text())
            if 'secure-boot' in j.get('features',[]) or 'requires-smm' in j.get('features',[]):continue
            if 'uefi' not in j['interface-types'] or not any(t['architecture']=='x86_64' and any('q35' in m for m in t['machines']) for t in j['targets']):continue
            pair=[P(j['mapping'][x]['filename']) for x in ('executable','nvram-template')]
            if all(p.resolve().is_relative_to('/usr/share') for p in pair):pairs.append(pair)
        except (ValueError,KeyError,TypeError):continue
    for pair in pairs:
        if not all(p.is_file() for p in pair):continue
        staged=[]
        for f,name in zip(pair,['code.fd','vars.fd']):
            dest=out/name
            with f.open('rb') as h:magic=h.read(4)
            if magic==b'QFI\xfb':subprocess.run(['qemu-img','convert','-f','qcow2','-O','raw',str(f),str(dest)],check=True)
            else:shutil.copyfile(f,dest)
            staged.append(str(dest))
        return staged
    return None
def verdict(rc,r,serial,expected):
    checks={'xtask_idle_exit':rc==33,'qemu_idle_exit':r.get('qemu_returncode')==33 and r.get('returncode')==33,
            'tcg':str(r.get('qemu_accelerator','')).startswith('tcg'),
            'no_timeout':r.get('timed_out') is False,
            'kernel_registers':(r.get('scenario') or {}).get('passed') is True,
            'uart_banner':'GUEST| STELA TEST KERNEL: MMU ON, UART MMIO' in serial,
            'guest_response':any(line.rstrip('\r')=='GUEST| '+expected for line in serial.splitlines()),
            'idle':'STOP idle' in serial,'no_fault_report':not r.get('first_guest_panic') and not r.get('first_unsupported')}
    return checks
def text_section(obj):
    import struct
    data=obj.read_bytes()
    require(data[:6]==b'\x7fELF\x02\x01' and struct.unpack_from('<H',data,18)[0]==183,'Expected ARM64 ELF64')
    off=struct.unpack_from('<Q',data,40)[0]
    size,count,idx=struct.unpack_from('<HHH',data,58)
    parts=[struct.unpack_from('<IIQQQQIIQQ',data,off+i*size) for i in range(count)]
    def body(part):return data[part[4]:part[4]+part[5]]
    labels=body(parts[idx])
    i=next(i for i,p in enumerate(parts) if labels[p[0]:].split(b'\0',1)[0]==b'.text')
    require(not any(p[1] in (4,9) and p[7]==i and p[5] for p in parts),'Unexpected relocation')
    return body(parts[i])
def standalone(b,out,exe,text,note):
    # Same copy/uppercase routine, separate RAM input and an explicit stop branch.
    # This route exercises guest code and stack memory without the virtual UART.
    body=(b/'dragon010.inc').read_text()
    require(body.count('dragon_send:')==1 and body.count('adr x1, dragon_input')==1,'Standalone adapter needs the input and UART labels')
    body=body.split('dragon_send:')[0].replace('adr x1, dragon_input','mov x1, #0x200000')
    asm='.text\n    mov x6, #0x200000\n    add x6, x6, #1, lsl #12\n    mov sp, x6\n'+body+'    b 1f\n1:  nop\n'
    (out/'program.S').write_text(asm)
    subprocess.run(['clang','--target=aarch64-none-elf','-c','program.S','-o','program.o'],cwd=out,check=True)
    code=text_section(out/'program.o')
    (out/'program.bin').write_bytes(code)
    stop=0x100000+len(code)-4
    inp=(text+'\n\0').encode('ascii')
    data=bytearray([0xa5])*4096
    data[:len(inp)]=inp
    region=dict(guest_address=0x200000,virtual_bytes=65536,initial_bytes=list(data),readable=True,writable=True)
    (out/'memory.json').write_text(json.dumps(dict(regions=[region])))
    cmd=[str(exe),'run-blocks','program.bin','--guest-base','0x100000','--stop-pc',hex(stop),'--block-budget','4096','--cache-dir','cache','--memory','memory.json','--read-memory','0x200f80:128']
    p=subprocess.run(cmd,cwd=out,capture_output=True,timeout=30)
    (out/'program.json').write_bytes(p.stdout)
    (out/'program.err').write_bytes(p.stderr)
    require(p.returncode==0,'Guest execution failed '+p.stderr.decode(errors='replace')[-400:])
    r=json.loads(p.stdout)
    answer=bytes.fromhex(r['memory']['memory_reads'][0]['hex'])
    require(r['pc']==stop and answer==inp.upper().ljust(128,b'\xa5'),'Guest returned unexpected PC or stack data')
    note('PASS standalone ARM64 program | '+answer.split(b'\0')[0].decode('ascii').strip())

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--message',default='hello Lisa and Henric from DragonSilicon')
    ap.add_argument('--from-report',type=P,default=OLD)
    ap.add_argument('--allow-fetch',action='store_true',help='Allow Cargo to fetch missing locked dependencies')
    ap.add_argument('--program-only',action='store_true',help='Run the guest copy routine via the original Alpha009 binary and skip UEFI')
    ap.add_argument('--prepare-only',action='store_true')
    a=ap.parse_args()
    require(os.geteuid()!=0,'Run as a normal user')
    require(re.fullmatch('[ -~]{1,80}',a.message) and a.message.strip(),'Use 1–80 printable ASCII characters')
    os.umask(0o077)
    REPORTS.mkdir(parents=True,exist_ok=True)
    out=P(tempfile.mkdtemp(dir=REPORTS,prefix='Alpha010-'))
    def note(s):
        print(s,flush=True)
        with (out/'summary.txt').open('a') as f:print(s,file=f)
    note('Report '+str(out))
    try:
        import fcntl
        lock=(REPORTS/'.alpha010.lock').open('a')
        fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        src=setup(a.from_report.resolve(),WORK)
        note('Persistent project '+str(src))
        b=src/'xtask/src/boot'
        text='dragon010> '+a.message.strip()
        expected=text.upper()
        (b/'dragon_input.inc').write_text('    .byte '+','.join(map(str,(text+'\n\0').encode('ascii')))+'\n')
        for name in ('dragon010.inc','dragon_input.inc','kernel.S'):shutil.copy2(b/name,out/name)
        note('Expected UART response '+expected)
        if a.prepare_only:
            note('Prepared source only. No boot attempted.')
            return 0
        exe=a.from_report.resolve()/'Alpha009'
        try:
            require(exe.is_file() and digest(exe)=='f1e68147ba915715a63f81f5b14b820d3fdbf371e1d0a2de9cbd44d95b2eb6f7','Original Alpha009 executable absent or checksum differs')
            standalone(b,out,exe,text,note)
        except Exception as err:
            if a.program_only:raise
            note('Standalone check incomplete at '+str(err)+'. Proceeding independently to UEFI.')
        if a.program_only:
            note('Program only. No firmware boot attempted.')
            return 0
        for tool in ['qemu-system-x86_64','cargo','clang']:
            require(shutil.which(tool),'Missing '+tool)
            note(subprocess.check_output([tool,'--version'],text=True).splitlines()[0])
        env={k:v for k,v in os.environ.items() if not k.startswith(('STELA_','CARGO_TARGET_','DS_')) and k not in ('RUSTFLAGS','CARGO_ENCODED_RUSTFLAGS','CARGO_BUILD_TARGET','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','CARGO_TARGET_DIR')}
        env.update(CARGO_BUILD_JOBS='1',CARGO_TERM_COLOR='never',CARGO_NET_OFFLINE='false' if a.allow_fetch else 'true',RUSTUP_TOOLCHAIN='1.99.1')
        pair=firmware(out)
        if pair:
            env.update(DS_CODE=pair[0],DS_VARS=pair[1])
            note('Local OVMF copies '+str([digest(P(x)) for x in pair]))
        else:note('Using xtask firmware discovery')
        os.nice(10)
        boot=out/'boot'
        cmd=['cargo','+1.99.1','run','--locked','-j','1','-p','xtask','--','boot','run','--scenario','system-kernel','--timeout','120','--output',str(boot)]
        note(' '.join(cmd))
        log=out/'build-boot.log'
        with log.open('wb') as stream:
            with subprocess.Popen(cmd,cwd=src,env=env,stdout=stream,stderr=subprocess.STDOUT) as p:
                while True:
                    try:rc=p.wait(15);break
                    except subprocess.TimeoutExpired:
                        trace=boot/'serial.txt'
                        with (trace if trace.is_file() else log).open('rb') as f:
                            f.seek(max(0,os.fstat(f.fileno()).st_size-1024))
                            lines=f.read().decode(errors='replace').splitlines()
                            if lines:print(lines[-1][:240],flush=True)
        note('xtask exit '+str(rc)+' (33 expected on idle)')
        efi=src/'target/boot/x86_64-unknown-uefi/release/stela-deploy.efi'
        if efi.is_file():
            shutil.copy2(efi,out/efi.name)
            note('EFI on disk SHA256 '+digest(efi))
        serial=(boot/'serial.txt').read_text(errors='replace') if (boot/'serial.txt').exists() else ''
        for line in serial.splitlines():
            if 'GUEST|' in line or 'STOP ' in line:note(line[:240])
        if not (boot/'run.json').is_file():
            tail=log.read_text(errors='replace')[-2000:]
            note(tail)
            if 'offline' in tail.lower():note('For missing Cargo dependencies retry with --allow-fetch')
            raise RuntimeError('No complete xtask report. See '+str(log))
        r=json.loads((boot/'run.json').read_text())
        checks=verdict(rc,r,serial,expected)
        for k,v in checks.items():note(('PASS ' if v else 'FAIL ')+k)
        if not all(checks.values()):
            note(str({k:r.get(k) for k in ('scenario','first_guest_panic','first_unsupported','timed_out')}))
            raise RuntimeError('Inspect '+str(boot/'serial.txt'))
        note('PASS DragonSilicon Alpha010 ARM64 test kernel and guest message under x86 UEFI in QEMU TCG.')
        return 0
    except Exception as e:
        note('INCOMPLETE '+str(e))
        return 1
if __name__=='__main__':sys.exit(main())
