#!/usr/bin/env python3
"""Alpha007 for Fedora. Generates fixed AArch64 programs locally, no downloads or rebuilds.
Run: python3 DragonSilicon-Alpha007.py
The input binary is pinned to Henric's Alpha006 debug build. Only use your own report.
"""
import argparse, csv, hashlib, json, os, platform, shutil, statistics, struct, subprocess, tempfile, time
from pathlib import Path as P
from datetime import datetime
ROOT=P.home()/'DragonHub/DragonSilicon-Reports'
PIN='a4ef23bed08c23ad6437b6058df363e7e3bd2ae04aa4d78588c58db463663bb6'
BASE,DATA,MASK=0x100000,0x200000,2**64-1
def sha(b): return hashlib.sha256(b).hexdigest()
def filehash(path):
    with path.open('rb') as f: return hashlib.file_digest(f,'sha256').hexdigest()
def word(*w):return struct.pack('<'+'I'*len(w),*w)
def mov(r,v):
    v &= MASK
    return [((0xf2800000 if i else 0xd2800000)|(i<<21)|(((v>>(16*i))&65535)<<5)|r)
            for i in range(4) if not i or (v>>(16*i))&65535]
def rr(op,d,n,m):return op|(m<<16)|(n<<5)|d
def mul(d,n,m):return rr(0x9b007c00,d,n,m)
def add(d,n,m):return rr(0x8b000000,d,n,m)
def sub(d,n,m):return rr(0xcb000000,d,n,m)
def store(r,b,idx):return 0xf9000000|(idx<<10)|(b<<5)|r
def load(r,b,idx):return 0xf9400000|(idx<<10)|(b<<5)|r
def loop(body):
    # SUBS X2,X2,#1 ; B.NE to first body instruction
    return body+[0xf1000442,0x54000001|(((-len(body)-1)&0x7ffff)<<5)]
def elf(code,data):
    # Code RX, independent 64-KiB data segment RW. No interpreter, no relocations.
    off=65536
    hdr=struct.pack('<16sHHIQQQIHHHHHH',b'\x7fELF\x02\x01\x01',2,183,1,BASE,64,0,0,64,56,2,0,0,0)
    def seg(flags,pos,va,size,mem):
        return struct.pack('<IIQQQQQQ',1,flags,pos,va,va,size,mem,off)
    hdr+=seg(5,0,BASE-off,off+len(code),off+len(code))+seg(6,off*2,DATA,len(data),off)
    return (hdr.ljust(off,b'\0')+code).ljust(2*off,b'\0')+data
def generate(out):
    cases={}
    # QEMU-only epilogue: store X0..X5 after the 64-byte test region, write
    # 112 bytes to stdout, exit 0. DragonSilicon stops before this epilogue.
    tail=mov(9,DATA)+[store(r,9,8+r) for r in range(6)]+mov(0,1)+mov(1,DATA)+mov(2,112)+mov(8,64)+[0xd4000001]+mov(0,0)+mov(8,93)+[0xd4000001]
    def case(name,body,expected,initial=(),changed=None):
        data=struct.pack('<8Q',*(list(initial)+[0]*(8-len(initial))))
        mem=bytearray(data)
        for i,v in (changed or {}).items():struct.pack_into('<Q',mem,i*8,v&MASK)
        # Initialize every observed register. A direct branch marks the stop PC.
        prefix=sum([mov(i,0) for i in range(6)],[])+body+[0x14000001]
        code=word(*(prefix+tail))
        folder=out/name;folder.mkdir()
        raw=folder/'guest.bin';raw.write_bytes(code)
        image=folder/'guest.elf';image.write_bytes(elf(code,data));image.chmod(0o700)
        if initial:
            (folder/'memory.json').write_text(json.dumps({'regions':[dict(guest_address=DATA,virtual_bytes=65536,initial_bytes=list(data),readable=True,writable=True)]}))
        cases[name]=dict(regs=[x&MASK for x in expected],pc=BASE+4*len(prefix),memory=mem.hex() if initial else None,
                         code_sha256=sha(code),elf_sha256=filehash(image))
    a,b=0x123456789abcdef0,0x100000007
    case('multiply',mov(1,a)+mov(2,b)+[mul(0,1,2)],[a*b,a,b,0,0,0])
    case('subtract',mov(1,7)+mov(2,19)+[sub(0,1,2)],[7-19,7,19,0,0,0])
    case('registers',mov(1,MASK)+mov(2,2)+mov(3,1<<63)+mov(4,a)+[add(0,1,2),sub(5,3,2)],[1,MASK,2,1<<63,a,(1<<63)-2])
    case('loop-sum',mov(2,100)+loop([add(0,0,2)]),[5050,0,0,0,0,0])
    case('memory',mov(1,DATA)+[load(2,1,0),load(3,1,1),sub(4,2,3),store(4,1,2),load(0,1,2)],
         [a-b,DATA,a,b,a-b,0],(a,b,0xdeadbeef,0xcafebabe),{2:a-b})
    case('memory-loop',mov(1,DATA)+mov(2,32)+loop([load(3,1,0),add(3,3,2),store(3,1,0)])+[load(0,1,0)],
         [a+528,DATA,0,a+528,0,0],(a,b),{0:a+528})
    for n in (64,8192):
        x=a
        for _ in range(n*16):x=(x*17+23)&MASK
        case('mix-'+str(n),mov(0,a)+mov(2,n)+mov(3,17)+mov(4,23)+loop([mul(0,0,3),add(0,0,4)]*16),[x,0,0,17,23,0])
    (out/'expected.json').write_text(json.dumps(cases,indent=2))
    return cases
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--prepare-only',action='store_true')
    ap.add_argument('--rounds',type=int,choices=(4,6,8,10,12),default=8)
    args=ap.parse_args()
    ROOT.mkdir(parents=True,exist_ok=True)
    out=P(tempfile.mkdtemp(prefix='Alpha007-',dir=ROOT))
    def note(s):
        print(s,flush=True)
        with (out/'summary.txt').open('a') as f:print(s,file=f)
    note('Report '+str(out))
    note('DragonSilicon Alpha007 '+datetime.now().astimezone().isoformat())
    cases=generate(out)
    if args.prepare_only:note('Prepared eight cases only. No execution.');return 0
    exe=None
    for f in ROOT.glob('Alpha006-Fix01-*/build/debug/stela-dev'):
        if f.is_file() and os.access(f,os.X_OK) and filehash(f)==PIN:
            exe=f;break
    if not exe:note('STOP Verified Alpha006 debug executable missing. Keep the Alpha006 report and build.');return 2
    q=shutil.which('qemu-aarch64-static') or shutil.which('qemu-aarch64')
    if not q:note('STOP Missing ARM64 user-mode QEMU.');return 2
    os.nice(10)
    cpu=next((l.split(':',1)[1].strip() for l in P('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),'unknown')
    note(cpu+' / '+platform.release())
    note(str(exe)+' sha256 '+PIN)
    note(q+' '+subprocess.check_output([q,'--version'],text=True).splitlines()[0]+' sha256 '+filehash(P(q)))
    note('Single process at a time. Wall time includes startup, translation, execution and output. DragonSilicon debug uses a per-case persistent cache directory. QEMU starts fresh each time.')
    note('No disk image, firmware, OS boot or GPU benchmark.')
    log=(out/'runs.csv').open('w',newline='',buffering=1)
    writer=csv.writer(log);writer.writerow(['case','phase','round','runner','exit','ms','valid','detail'])
    def run(name,engine,phase,i):
        folder=out/name;exp=cases[name]
        tag=f'{phase}-{i}-{engine}'
        cmd=[q,'./guest.elf'] if engine=='QEMU' else [str(exe),'run-blocks','guest.bin','--guest-base',hex(BASE),'--stop-pc',hex(exp['pc']),'--block-budget','50000','--cache-dir','cache']
        if engine!='QEMU' and exp['memory']:cmd+=['--memory','memory.json','--read-memory','0x200000:64']
        if phase=='check':(folder/(engine+'.command.json')).write_text(json.dumps(cmd))
        rc='';detail='';ms=None
        try:
            t=time.perf_counter_ns()
            r=subprocess.run(cmd,cwd=folder,capture_output=True,timeout=45)
            ms=(time.perf_counter_ns()-t)/1e6
            rc=r.returncode
            (folder/(tag+'.out')).write_bytes(r.stdout)
            if r.stderr:(folder/(tag+'.err')).write_bytes(r.stderr)
            if rc:raise ValueError('exit '+str(rc)+' '+r.stderr.decode(errors='replace')[:300])
            if engine=='QEMU':
                if len(r.stdout)!=112:raise ValueError('expected 112 output bytes, got '+str(len(r.stdout)))
                regs=list(struct.unpack_from('<6Q',r.stdout,64));mem=r.stdout[:64].hex()
            else:
                obj=json.loads(r.stdout)
                if obj['pc']!=exp['pc']:raise ValueError('unexpected PC '+str(obj['pc'])+' outcome '+str(obj.get('outcome')))
                regs=obj['state']['x'][:6]
                mem=obj['memory']['memory_reads'][0]['hex'].lower() if exp['memory'] else None
            if regs!=exp['regs']:raise ValueError('X0-X5 mismatch '+str(regs))
            if exp['memory'] and mem!=exp['memory']:raise ValueError('memory mismatch '+str(mem))
        except Exception as e:detail=type(e).__name__+' '+str(e)
        writer.writerow([name,phase,i,engine,rc,ms,not detail,detail])
        if detail:note('FAIL '+name+' '+engine+' '+detail);return None
        return ms
    engines=['QEMU','DragonSilicon']
    passed=set()
    for name,exp in cases.items():
        results=[run(name,e,'check',0) for e in engines]
        if None not in results:
            passed.add(name);note(f"PASS {name} X0=0x{exp['regs'][0]:016x}"+(' memory=64 bytes matched' if exp['memory'] else ''))
    note(f'Correctness {len(passed)}/{len(cases)} cases matched both runners and Python.')
    complete=0
    for name in ('mix-64','mix-8192','memory-loop'):
        if name not in passed:note('Skipping unverified benchmark '+name);continue
        times={e:[] for e in engines}
        for i in range(args.rounds):
            for e in (engines if i%2==0 else engines[::-1]):
                ms=run(name,e,'timed',i+1)
                if ms is None:break
                times[e].append(ms)
            else:continue
            break
        if min(map(len,times.values()))!=args.rounds:
            note('No timing conclusion for '+name);continue
        complete+=1
        note(name+f' median of {args.rounds} runs per runner, alternating order, initial check excluded')
        for e,x in times.items():
            note(f'  {e}: {statistics.median(x):.3f} ms (range {min(x):.3f}–{max(x):.3f})')
        ratio=statistics.median(times['DragonSilicon'])/statistics.median(times['QEMU'])
        note(f'  DragonSilicon/QEMU elapsed time = {ratio:.3f}x (below 1 favours DragonSilicon)')
    log.close()
    ok=len(passed)==len(cases) and complete==3
    note(('PASS' if ok else 'INCOMPLETE')+f' | {complete}/3 benchmark sets | '+str(out/'summary.txt'))
    return 0 if ok else 1
if __name__=='__main__':raise SystemExit(main())
