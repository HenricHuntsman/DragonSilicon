#!/usr/bin/env python3
"""DragonSilicon Alpha009. Run on the target Fedora Ryzen as the regular user.
Default: one-job offline native release build and paired user-mode comparisons.
No installs, device access, git operations or changes to the source archive.
"""
import difflib,itertools
import argparse,csv,hashlib,json,os,platform,shutil,statistics,struct,subprocess,tempfile,time,tarfile,io,resource,sys
from pathlib import Path as P
from datetime import datetime
ROOT=P.home()/'DragonHub/DragonSilicon-Reports'
ARCHIVE=P.home()/'DragonHub/Backups/DragonSilicon-Alpha005-20261222-185827.tar.gz'
PIN='3e93d31c725b6d58379ad1c3b6d56c7b80de5126d664de4caf6200b453c67134'
N=10_000_000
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
    def case(name,body,expected,initial=(),changed=None,*,fallthrough=False):
        data=struct.pack('<8Q',*(list(initial)+[0]*(8-len(initial))))
        mem=bytearray(data)
        for i,v in (changed or {}).items():struct.pack_into('<Q',mem,i*8,v&MASK)
        # Initialize every observed register. A direct branch marks the stop PC.
        prefix=sum([mov(i,0) for i in range(6)],[])+body+([] if fallthrough else [0x14000001])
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
    # Two optional exact-value correctness probes, separate from the integer race.
    # FMOV D0,X1; FMOV D1,X2; FADD D0,D0,D1; FMOV X0,D0
    f,g,h=0x3ff8000000000000,0x4002000000000000,0x400e000000000000
    case('float-add',mov(1,f)+mov(2,g)+[0x9e670020,0x9e670041,0x1e612800,0x9e660000],[h,f,g,0,0,0])
    # DUP V0.2D,X1; DUP V1.2D,X2; ADD V0.2D,V0.2D,V1.2D; UMOV X0,V0.D[1]
    case('simd-add',mov(1,a)+mov(2,b)+[0x4e080c20,0x4e080c41,0x4ee18400,0x4e183c00],[a+b,a,b,0,0,0])
    case('rhs',mov(0,3)+mov(1,5)+mov(2,7)+loop([mul(0,1,0)]),[3*5**7,5,0,0,0,0],fallthrough=True)
    case('square',mov(0,3)+mov(2,6)+loop([mul(0,0,0)]),[3**64,0,0,0,0,0],fallthrough=True)
    case('mul-w',mov(0,MASK)+mov(1,3)+mov(2,4)+loop([rr(0x1b007c00,0,0,1)]),[(-81)&0xffffffff,3,0,0,0,0],fallthrough=True)
    case('madd-alias',mov(0,2)+mov(1,3)+mov(2,9)+loop([rr(0x9b000000,0,0,1)]),[2*4**9,3,0,0,0,0],fallthrough=True)
    case('zero-source',mov(0,a)+mov(2,4)+loop([mul(0,0,31)]),[0]*6,fallthrough=True)
    for n in (2,1_000_000,N):
        # Fixed-width MOVZ/MOVK so instruction counts differ only in loop trips.
        counter=[0xd2800002|((n&65535)<<5),0xf2a00002|((n>>16)<<5)]
        # Affine recurrence power modulo 2**64 via repeated composition.
        x=a;u,v=17,23;k=n*16
        while k:
            if k&1:x=(u*x+v)&MASK
            u,v=(u*u)&MASK,(u*v+v)&MASK
            k>>=1
        case('race-'+str(n),mov(0,a)+counter+mov(3,17)+mov(4,23)+loop([mul(0,0,3),add(0,0,4)]*16),[x,0,0,17,23,0],fallthrough=True)
    (out/'expected.json').write_text(json.dumps(cases,indent=2))
    return cases

def patch(src,out,tuned):
    # Only change the isolated build tree. Fail closed on a different source layout.
    edits={}
    def change(path,old,new):
        orig=(src/path).read_text()
        cur=edits.get(path,orig)
        if cur.count(old)!=1:raise ValueError('Unexpected patch context in '+path+' '+repr(old[:60]))
        edits[path]=cur.replace(old,new)
    dev='crates/stela-dev/src/execute.rs'
    comp='crates/stela-compiler/src/'
    reg=comp+'x86_64/region.rs'
    loopfile=comp+'x86_64/region/self_loop.rs'
    if not tuned:
        change(dev,'block_budget <= 1_000_000,','block_budget <= 10_000_000,')
        change(dev,'research block budget exceeds 1,000,000','research block budget exceeds 10,000,000')
        # Both runners print compile-time counters. No counters in generated native code.
        anchor='pub mod x86_64;'
        change(comp+'lib.rs',anchor,anchor+"""
#[doc(hidden)]
pub static A9_MUL: core::sync::atomic::AtomicUsize = core::sync::atomic::AtomicUsize::new(0);
#[doc(hidden)]
pub static A9_LOOP: core::sync::atomic::AtomicUsize = core::sync::atomic::AtomicUsize::new(0);
""")
        anchor='"complete_binary_verified":false'
        change(dev,anchor,""" "a9_mul":stela_compiler::A9_MUL.load(core::sync::atomic::Ordering::Relaxed),
            "a9_loop":stela_compiler::A9_LOOP.load(core::sync::atomic::Ordering::Relaxed),
            """+anchor)
    else:
        anchor="""                IntegerMath::Low { width } => {
                    // Sources keep their values until commit, including Rd =="""
        change(reg,anchor,"""                IntegerMath::Low { width } => {
                    // Only the stable resident assignment can overwrite an input here.
                    if self.persistent && self.allocation.is_none()
                        && !operand.subtract && operand.accumulator == Register::Zero
                        && (operand.destination == operand.left || operand.destination == operand.right)
                    {
                        let rhs = if operand.destination == operand.left {
                            operand.right
                        } else {
                            operand.left
                        };
                        if let (Some(dst), Some(src)) =
                            (self.cached(operand.destination), self.cached(rhs))
                        {
                            crate::A9_MUL.fetch_add(1, core::sync::atomic::Ordering::Relaxed);
                            self.output.stats.cache_hits += 1;
                            self.emit(|code| encoding::multiply(code, dst, src, width));
                            self.committed_in_place(operand.destination);
                            return Ok(());
                        }
                    }
                    // Sources keep their values until commit, including Rd ==""")
        anchor='        if let Some(host) = emitter.in_place(destination, source) {'
        change(loopfile,anchor,"""        // RCX is reserved here. Schedule budget LEA before the final SUBS.
        crate::A9_LOOP.fetch_add(1, core::sync::atomic::Ordering::Relaxed);
        encoding::decrement_budget_preserving_flags(&mut emitter.output.code);
"""+anchor)
        change(loopfile,'        encoding::decrement_budget_preserving_flags(code);\n        // The loop edge takes priority','        // The loop edge takes priority')
    label='optimisation' if tuned else 'common'
    with (out/(label+'.patch')).open('w') as log:
        for path,updated in edits.items():
            f=src/path
            log.writelines(difflib.unified_diff(f.read_text().splitlines(True),updated.splitlines(True),'a/'+path,'b/'+path))
            f.write_text(updated)
            with (out/'sources.sha256').open('a') as h:print(filehash(f),path,file=h)

def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--archive',type=P,default=ARCHIVE)
    ap.add_argument('--rounds',type=int,choices=[6,12,18,24],default=12)
    ap.add_argument('--prepare-only',action='store_true')
    ap.add_argument('--warm-only',action='store_true',help='Skip fresh-directory comparison')
    args=ap.parse_args()
    os.umask(0o077)
    ROOT.mkdir(parents=True,exist_ok=True)
    out=P(tempfile.mkdtemp(prefix='Alpha009-',dir=ROOT))
    def note(s):
        print(s,flush=True)
        with (out/'summary.txt').open('a') as f:print(s,file=f)
    def stop(s):
        note('INCOMPLETE '+s)
        return 1
    note('Report '+str(out))
    note('DragonSilicon Alpha009 '+datetime.now().astimezone().isoformat())
    cases=generate(out)
    if args.prepare_only:
        note('Prepared inputs and Python references only. No build or benchmark.')
        return 0
    if platform.machine()!='x86_64' or sys.platform!='linux' or os.geteuid()==0:
        return stop('Run as your normal Fedora x86-64 user.')
    os.nice(10)
    q=shutil.which('qemu-aarch64-static') or shutil.which('qemu-aarch64')
    if not q or not shutil.which('cargo'):return stop('Need QEMU AArch64 user mode and Rustup Cargo.')
    if not args.archive.is_file():return stop('Missing '+str(args.archive))
    buf=args.archive.read_bytes()
    if sha(buf)!=PIN:return stop('Alpha005 archive checksum differs. No extraction performed.')
    src=out/'source';src.mkdir()
    with tarfile.open(fileobj=io.BytesIO(buf),mode='r:gz') as t:t.extractall(src,filter='data')
    del buf
    if not (src/'crates/stela-dev/Cargo.toml').is_file():return stop('Missing stela-dev')
    note('Verified archive '+PIN)
    cpu=next((l.split(':',1)[1].strip() for l in P('/proc/cpuinfo').read_text().splitlines() if l.startswith('model name')),'unknown')
    note(cpu+' / '+platform.release())
    note(q+' '+subprocess.check_output([q,'--version'],text=True).splitlines()[0]+' sha256 '+filehash(P(q)))
    env=dict(os.environ)
    for key in ('CARGO_ENCODED_RUSTFLAGS','CARGO_BUILD_TARGET','RUSTC_WRAPPER','RUSTC_WORKSPACE_WRAPPER','RUSTC','RUSTC_BOOTSTRAP'):
        env.pop(key,None)
    env.update(CARGO_BUILD_JOBS='1',CARGO_TARGET_DIR=str(out/'build'),CARGO_TERM_COLOR='never',
               CARGO_PROFILE_RELEASE_OPT_LEVEL='3',CARGO_PROFILE_RELEASE_CODEGEN_UNITS='1',
               CARGO_PROFILE_RELEASE_LTO='thin',RUSTFLAGS='-C target-cpu=native',CARGO_NET_OFFLINE='true')
    cmd=['cargo','+1.99.1','build','--release','--offline','--locked','-j','1','-p','stela-dev','--bin','stela-dev']
    note('Release: opt-level 3, native CPU, thin LTO, 1 codegen unit. Build excluded from timings.')
    note(' '.join(cmd))
    engines=['QEMU','Baseline','Alpha009']
    note('Common CLI budget raised to 10M. Baseline uses original compiler logic. Counters track translated sites only.')
    for label in engines[1:]:
        note('Building '+label)
        try:patch(src,out,label=='Alpha009')
        except Exception as err:return stop(str(err))
        start=time.monotonic()
        with (out/(label+'.log')).open('wb') as log:
            with subprocess.Popen(cmd,cwd=src,env=env,stdout=log,stderr=subprocess.STDOUT) as proc:
                while True:
                    try:rc=proc.wait(25);break
                    except subprocess.TimeoutExpired:
                        with (out/(label+'.log')).open('rb') as f:
                            f.seek(max(0,log.tell()-2048));lines=f.read().decode(errors='replace').splitlines()
                        print('Build %ds'%(time.monotonic()-start),lines[-1] if lines else '',flush=True)
        note('Build exit=%d elapsed=%.1fs'%(rc,time.monotonic()-start))
        exe=out/'build/release/stela-dev'
        if rc or not exe.is_file():
            print((out/(label+'.log')).read_text(errors='replace')[-1400:]);return stop('Check '+label+'.log')
        note('Release binary SHA256 '+filehash(exe))
        shutil.copy2(exe,out/label)
    if filehash(out/'Baseline')==filehash(out/'Alpha009'):return stop('Binaries identical. Check rebuild.')
    note('10,000,000 ARM64 loop trips. Each executes 16 MUL/ADD pairs, SUBS and B.NE.')
    note('Wall time includes process start, translation, execution and output. QEMU writes binary; DragonSilicon prints JSON. New processes for every run.')
    note('Fresh and reused refer only to DragonSilicon cache directories. QEMU always starts fresh. OS page cache is not flushed.')
    log=(out/'runs.csv').open('w',newline='',buffering=1)
    writer=csv.writer(log);writer.writerow(['case','phase','pair','runner','exit','wall_ms','child_cpu_ms','maxrss_kib','valid','detail'])
    states={}
    sites={}
    def run(name,engine,phase,i):
        folder=out/name;exp=cases[name]
        tag=f'{phase}-{i}-{engine}'
        cache=engine+('-fresh-'+str(i) if phase=='fresh' else '-cache')
        cmd=[q,'./guest.elf'] if engine=='QEMU' else [str(out/engine),'run-blocks','guest.bin','--guest-base',hex(BASE),'--stop-pc',hex(exp['pc']),'--block-budget',str(3 if phase=='limit' else N if name==f'race-{N}' else 1000000),'--cache-dir',cache]
        if engine!='QEMU' and exp['memory']:cmd+=['--memory','memory.json','--read-memory','0x200000:64']
        (folder/(tag+'.command.json')).write_text(json.dumps(cmd))
        rc='';detail='';ms=cpu_ms=rss=None
        try:
            # wait4 on this child for per-run CPU and peak resident memory.
            import selectors
            t=time.perf_counter_ns()
            proc=subprocess.Popen(cmd,cwd=folder,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
            stdout=bytearray();stderr=bytearray()
            try:
                with selectors.DefaultSelector() as sel:
                    sel.register(proc.stdout,selectors.EVENT_READ,stdout)
                    sel.register(proc.stderr,selectors.EVENT_READ,stderr)
                    while sel.get_map():
                        left=120-(time.perf_counter_ns()-t)/1e9
                        if left<=0:raise TimeoutError('120 second case limit')
                        for key,_ in sel.select(left):
                            chunk=os.read(key.fd,65536)
                            if chunk:key.data.extend(chunk)
                            else:sel.unregister(key.fileobj)
                _,status,usage=os.wait4(proc.pid,0)
                ms=(time.perf_counter_ns()-t)/1e6
                rc=proc.returncode=os.waitstatus_to_exitcode(status)
                cpu_ms=(usage.ru_utime+usage.ru_stime)*1000;rss=usage.ru_maxrss
            finally:
                if proc.returncode is None:proc.kill();proc.wait()
                proc.stdout.close();proc.stderr.close()
            (folder/(tag+'.out')).write_bytes(stdout)
            if stderr:(folder/(tag+'.err')).write_bytes(stderr)
            if rc:raise ValueError('exit '+str(rc)+' '+stderr.decode(errors='replace')[:300])
            if engine=='QEMU':
                if len(stdout)!=112:raise ValueError('expected 112 output bytes, got '+str(len(stdout)))
                regs=list(struct.unpack_from('<6Q',stdout,64));mem=stdout[:64].hex()
            else:
                obj=json.loads(stdout)
                if phase in ('check','limit'):
                    states[name,engine,phase]=(obj['pc'],obj['state'])
                    sites[name,engine]=(obj['a9_mul'],obj['a9_loop'])
                if phase=='limit':
                    if obj['pc']!=exp['pc']-34*4 or not 0<obj['state']['x'][2]<N:
                        raise ValueError('budget side exit did not reach loop header')
                    # Check the exact prefix computed before stopping.
                    trips=N-obj['state']['x'][2]
                    if trips!=3:raise ValueError('expected 3 trips, got '+str(trips))
                    x=0x123456789abcdef0
                    for _ in range(trips*16):x=(17*x+23)&MASK
                    exp=dict(exp,regs=[x,0,N-trips,17,23,0],pc=obj['pc'])
                if obj['pc']!=exp['pc']:raise ValueError('unexpected PC '+str(obj['pc'])+' outcome '+str(obj.get('outcome')))
                regs=obj['state']['x'][:6]
                mem=obj['memory']['memory_reads'][0]['hex'].lower() if exp['memory'] else None
            if regs!=exp['regs']:raise ValueError('X0-X5 mismatch '+str(regs))
            if exp['memory'] and mem!=exp['memory']:raise ValueError('memory mismatch '+str(mem))
        except Exception as e:detail=type(e).__name__+' '+str(e)
        writer.writerow([name,phase,i,engine,rc,ms,cpu_ms,rss,not detail,detail])
        if detail:note('FAIL '+name+' '+engine+' '+detail);return None
        return ms
    passed=set()
    for name,exp in cases.items():
        results=[run(name,e,'check',0) for e in engines]
        if None not in results and states[name,'Baseline','check']==states[name,'Alpha009','check']:
            passed.add(name);note(f"PASS {name} X0=0x{exp['regs'][0]:016x}"+(' memory=64 bytes matched' if exp['memory'] else ''))
        elif None not in results:note('FAIL full DragonSilicon states differ for '+name)
    note(f'Correctness {len(passed)}/{len(cases)} across three runners and Python.')
    if len(passed)!=len(cases):return stop('Validation failed. Skipping speed claims.')
    names=['race-2',f'race-{N}']
    long=names[1]
    m,l=sites[long,'Alpha009']
    note(f'10M input generated {m} in-place MUL sites and {l} rescheduled loop sites during initial translation.')
    if not m or not l:note('WARNING missing translation evidence. Treat results as diagnostic only.')
    for e in engines[1:]:
        if run(long,e,'limit',0) is None:return stop('Budget check failed.')
    if states[long,'Baseline','limit']!=states[long,'Alpha009','limit']:return stop('Side exit states differ.')
    note('PASS budget side exit, 3 trips and matching DragonSilicon states.')
    orders=list(itertools.permutations(engines))
    med=statistics.median
    for phase in (['reused'] if args.warm_only else ['fresh','reused']):
        times={n:{e:[] for e in engines} for n in names}
        for i in range(args.rounds):
            for n in (names if i%2==0 else names[::-1]):
                for e in orders[i%6]:
                    ms=run(n,e,phase,i+1)
                    if ms is None:return stop('Invalid timed run. No result for '+phase)
                    times[n][e].append(ms)
            print(phase,'round',i+1,'of',args.rounds,flush=True)
        note(phase.upper()+' directory | '+str(args.rounds)+' rounds | unmeasured checks excluded')
        for n in names:
            for e,values in times[n].items():
                note(f'{n} {e} wall median {med(values):.3f} ms (range {min(values):.3f}–{max(values):.3f})')
        dt=times[long]['Alpha009']
        for other in engines[:2]:
            ot=times[long][other]
            wins=sum(a<b for a,b in zip(dt,ot))
            losses=sum(a>b for a,b in zip(dt,ot))
            ratio=med(dt)/med(ot)
            result='mixed'
            if ratio<1 and wins>=args.rounds*.75:result='Alpha009 faster'
            if ratio>1 and losses>=args.rounds*.75:result=other+' faster'
            if not m or not l:result='missing optimisation evidence'
            note(f'Alpha009/{other} 10M wall ratio {ratio:.4f}x | Alpha009 won {wins}/{args.rounds} | {result}')
        note('Verdict uses median and 75% paired agreement on this sample only.')
        for e in engines:
            delta=[a-b for a,b in zip(times[long][e],times[names[0]][e])]
            if min(delta)>0:note(f'{e} estimated incremental ns/trip {med(delta)*1e6/(N-2):.3f}')
        note('Estimates subtract the 2-trip control and can include translation differences.')
    log.close()
    note('COMPLETE | '+str(out/'summary.txt'))
    return 0
if __name__=='__main__':raise SystemExit(main())
