#!/usr/bin/env python3
"""DragonSilicon Alpha012. Persistent ARM64 UART file monitor for the Alpha010 test kernel.
No OS image, physical drive, root, package downloads or firmware changes.
First launch creates editable kernel.S and monitor.inc. Later runs preserve edits.
"""
import argparse,fcntl,hashlib,json,os,re,select,shutil,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path as P
H=P.home()/'DragonHub'
REPORTS=H/'DragonSilicon-Reports'
OLD=REPORTS/'Alpha010-5l6khirx'
BASE=H/'DragonSilicon/Alpha010/source'
WORK=H/'DragonSilicon/Alpha012'
IMAGE='68180a64f751ec7ca8bb92125b13e75400aac19c511cc76d8f2cc1669833539d'
CODE='3bde4b79dc90a97f4632faee4ab830cfd2d81ddc3da544baadb9e8ce6924cbdf'
VARS='5d2ac383371b408398accee7ec27c8c09ea5b74a0de0ceea6513388b15be5d1e'
MONITOR=r'''// Alpha012. 32 fixed 128-byte records on the guest stack, loaded from
// a disk snapshot at boot. UART sends write-through records to Fedora.
    sub sp, sp, #1, lsl #12
    sub sp, sp, #144
    stp x29, x30, [sp, #128]
    add x12, sp, #144
    adr x8, ds_volume
    mov x9, x12
    mov x10, #256
ds_mount:
    ldp x6, x7, [x8], #16
    stp x6, x7, [x9], #16
    subs x10, x10, #1
    b.ne ds_mount
    str xzr, [sp, #112]
    adr x1, ds_ready
    bl ds_puts
ds_new:
    mov x8, sp
    mov w9, #0
ds_rx:
    ldr w4, [x2, #16]
    tbz w4, #0, ds_rx
    ldr w3, [x2, #36]
    and w3, w3, #255
    cmp w3, #10
    b.eq ds_parse
    cmp w9, #110
    b.hs ds_bad
    strb w3, [x8], #1
    add w9, w9, #1
    tst w9, #7
    b.ne ds_rx
    adr x1, ds_more
    bl ds_puts
    b ds_rx
ds_parse:
    strb wzr, [x8]
    ldrb w10, [sp]
    cmp w10, #109
    b.eq d11_mmu
    cmp w10, #105
    b.eq d11_inc
    cmp w10, #112
    b.eq d11_peek
    sub w6, w10, #48
    cmp w6, #9
    b.ls d11_set
    cmp w10, #113
    b.eq ds_exit
    cmp w10, #108
    b.eq ds_list
    cmp w10, #119
    b.eq ds_find
    cmp w10, #114
    b.ne ds_bad
ds_find:
    mov x11, x12
    mov w13, #0
ds_search:
    ldrb w5, [x11]
    cbz w5, ds_empty
    mov x6, x11
    add x7, sp, #1
ds_match:
    ldrb w5, [x6], #1
    ldrb w14, [x7], #1
    cmp w5, w14
    b.ne ds_next
    cmp w5, #124
    b.eq ds_found
    cbnz w5, ds_match
ds_next:
    add x11, x11, #128
    add w13, w13, #1
    cmp w13, #32
    b.lo ds_search
    adr x1, ds_full
    b ds_message
ds_empty:
    cmp w10, #119
    b.eq ds_store
    adr x1, ds_missing
    b ds_message
ds_found:
    cmp w10, #119
    b.ne ds_return
ds_store:
    mov x6, x11
    add x7, sp, #1
ds_copy:
    ldrb w5, [x7], #1
    strb w5, [x6], #1
    cbnz w5, ds_copy
    adr x1, ds_save
    b ds_send
ds_return:
    adr x1, ds_data
ds_send:
    bl ds_puts
    add w3, w13, #65
    bl ds_put
    mov x1, x11
    bl ds_puts
    mov w3, #10
    bl ds_put
    b ds_new
ds_list:
    mov x11, x12
    mov w13, #32
ds_loop:
    ldrb w5, [x11]
    cbz w5, ds_done
    adr x1, ds_file
    bl ds_puts
    mov x6, x11
ds_name:
    ldrb w3, [x6], #1
    cmp w3, #124
    b.eq ds_eol
    bl ds_put
    b ds_name
ds_eol:
    mov w3, #10
    bl ds_put
    add x11, x11, #128
    subs w13, w13, #1
    b.ne ds_loop
ds_done:
    adr x1, ds_end
    b ds_message
ds_bad:
    adr x1, ds_error
ds_message:
    bl ds_puts
    b ds_new
d11_inc:
    ldr x6, [sp, #112]
    add x6, x6, #1
d11_set:
    str x6, [sp, #112]
d11_peek:
    ldr x6, [sp, #112]
    adr x1, d11_value
    b d11_hex
d11_mmu:
    mrs x6, sctlr_el1
    adr x1, d11_control
d11_hex:
    bl ds_puts
    mov w7, #16
d11_digit:
    lsr x3, x6, #60
    lsl x6, x6, #4
    cmp w3, #10
    b.lo d11_number
    add w3, w3, #7
d11_number:
    add w3, w3, #48
    bl ds_put
    subs w7, w7, #1
    b.ne d11_digit
    mov w3, #10
    bl ds_put
    b ds_new
ds_puts:
    ldrb w3, [x1], #1
    cbz w3, ds_ret
ds_wait:
    ldr w4, [x2, #16]
    tbz w4, #1, ds_wait
    str w3, [x2, #32]
    b ds_puts
ds_put:
    ldr w4, [x2, #16]
    tbz w4, #1, ds_put
    str w3, [x2, #32]
ds_ret:
    ret
d11_value: .asciz "DS12 CELL 0x"
d11_control: .asciz "DS12 SCTLR 0x"
ds_ready: .asciz "DS12 READY\n"
ds_more: .asciz "DS12 MORE\n"
ds_save: .asciz "DS12 SAVE "
ds_data: .asciz "DS12 DATA "
ds_file: .asciz "DS12 FILE "
ds_end: .asciz "DS12 END\n"
ds_error: .asciz "DS12 ERROR\n"
ds_missing: .asciz "DS12 MISSING\n"
ds_full: .asciz "DS12 FULL\n"
ds_bye: .asciz "DS12 RESUME\n"
.balign 16
ds_volume:
    .incbin "mounted.bin"
.balign 4
ds_exit:
    adr x1, ds_bye
    bl ds_puts
    ldp x29, x30, [sp, #128]
    add sp, sp, #144
    add sp, sp, #1, lsl #12
'''
def require(ok,msg):
    if not ok:raise RuntimeError(msg)
def sha(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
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
def prepare(old,work,out):
    if not work.exists():
        work.parent.mkdir(parents=True,exist_ok=True)
        with tempfile.TemporaryDirectory(dir=work.parent) as tmp:
            d=P(tmp)/'project'
            d.mkdir()
            k=(old/'kernel.S').read_text()
            marker='.include "src/boot/dragon010.inc"'
            inp='.include "src/boot/dragon_input.inc"'
            require(k.count(marker)==k.count(inp)==1,'Unexpected Alpha010 kernel layout')
            k=k.replace(marker,'.include "monitor.inc"').replace(inp,'.byte 0')
            (d/'kernel.S').write_text(k)
            (d/'monitor.inc').write_text(MONITOR)
            d.rename(work)
    for n in ['kernel.S','monitor.inc']:shutil.copy2(work/n,out/n)
def verify(rc,r,s):
    require(rc==33 and r.get('returncode')==33 and r.get('qemu_returncode')==33,'Unexpected xtask or QEMU exit '+str(rc))
    require(r.get('timed_out') is False and str(r.get('qemu_accelerator','')).startswith('tcg'),'Timeout or missing TCG')
    require(not r.get('first_guest_panic') and not r.get('first_unsupported'),'Guest panic or unsupported operation')
    for token in ('GUEST| STELA TEST KERNEL: MMU ON, UART MMIO','GUEST| DS12 READY','GUEST| DS12 RESUME','STOP idle'):
        require(token in s,'Missing '+token)
    # --module bypasses xtask's built-in scenario check. Recheck X0-X11 here.
    regs={}
    for line in s.splitlines():
        m=re.match(r'^X(\d+):\s*(.*)',line)
        if m:
            for i,v in enumerate(m[2].split()):regs[int(m[1])+i]=int(v,16)
    expected=[0x5354454c41204f4b,None,None,6,0x96000006,0xffffff8004000000,0x56000010,0x56000001,0x96000004,0x96000044,0x0040000000000000,0x1212321]
    for i,v in enumerate(expected):
        require(i in regs and (regs[i]!=0 if v is None else regs[i]==v),'Unexpected or missing X'+str(i))
import threading
def nameok(n):
    return re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_.-]{0,22}',n) is not None
def valid(n,t):
    return nameok(n) and len(t)<=80 and t==t.strip() and all(32<=ord(c)<127 for c in t)
def encode(files):
    require(len(files)<=32,'Disk full')
    data=b''
    for n,t in files.items():
        require(valid(n,t),'Invalid record')
        data+=(n+'|'+t).encode('ascii').ljust(128,b'\0')
    return data.ljust(4096,b'\0')
def read_disk(path):
    buf=path.read_bytes()
    data=buf[40:]
    require(len(data)==4096 and buf[:8]==b'DS12FS01' and hashlib.sha256(data).digest()==buf[8:40],'Invalid volume. Original preserved. Inspect volume.bak before recovery.')
    files={}
    for i in range(0,4096,128):
        raw=data[i:i+128].rstrip(b'\0')
        if raw:
            n,t=raw.decode('ascii').split('|',1)
            files[n]=t
    require(data==encode(files),'Noncanonical or duplicate disk entry')
    return files
def atomic(p,buf):
    with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as f:
        f.write(buf);f.flush();os.fsync(f.fileno())
    os.replace(f.name,p)
    fd=os.open(p.parent,os.O_DIRECTORY)
    try:os.fsync(fd)
    finally:os.close(fd)
def save(path,files):
    data=encode(files)
    if path.exists():
        read_disk(path)
        atomic(path.with_suffix('.bak'),path.read_bytes())
    atomic(path,b'DS12FS01'+hashlib.sha256(data).digest()+data)
    require(read_disk(path)==files,'Read-after-write mismatch')
def launcher(minutes,out,note):
    regular=BASE/'target/debug/xtask'
    require(regular.is_file(),'Missing Alpha010 xtask')
    if minutes<=2:return regular,BASE,120
    # Only the launcher needs a larger timeout. Leave Alpha010 binaries alone.
    work=WORK/'launcher'
    try:
        if not work.exists():
            with tempfile.TemporaryDirectory(dir=WORK) as temp:
                d=P(temp)/'src';d.mkdir()
                for f in BASE.iterdir():
                    if f.name in ('target','.git','.tools'):continue
                    if f.name=='xtask':shutil.copytree(f,d/f.name)
                    elif f.is_file():shutil.copy2(f,d/f.name)
                    else:(d/f.name).symlink_to(f,target_is_directory=True)
                p=d/'xtask/src/boot.rs'
                code=p.read_text()
                anchor='const MAX_TIMEOUT_SECONDS: f64 = 120.0;'
                require(code.count(anchor)==1,'Unexpected xtask timeout layout')
                p.write_text(code.replace(anchor,'const MAX_TIMEOUT_SECONDS: f64 = 3600.0;'))
                d.rename(work)
        require((work/'xtask/src/boot.rs').is_file(),'Missing launcher sources')
        exe=work/'target/debug/xtask'
        if not exe.is_file():
            note('Building private long-session xtask offline, one job. This first build may take several minutes.')
            env=dict(os.environ,CARGO_TARGET_DIR=str(work/'target'),CARGO_BUILD_JOBS='1')
            with (out/'launcher.log').open('wb') as f:
                with subprocess.Popen(['cargo','+1.99.1','build','--offline','--locked','-j','1','-p','xtask'],cwd=work,env=env,stdout=f,stderr=subprocess.STDOUT) as proc:
                    while True:
                        try:rc=proc.wait(25);break
                        except subprocess.TimeoutExpired:
                            lines=(out/'launcher.log').read_text(errors='replace').splitlines()
                            if lines:print(lines[-1][:160],flush=True)
            require(rc==0 and exe.is_file(),'See launcher.log')
        return exe,work,minutes*60
    except Exception as e:
        note('Private launcher unavailable ('+str(e)+'). Using Alpha010 with a 120-second limit and automatic remounts.')
        return regular,BASE,120
class UART:
    def __init__(self,proc,serial,port):
        self.proc,self.serial=proc,serial
        self.pos=0
        until=time.monotonic()+70
        while True:
            require(proc.poll() is None and time.monotonic()<until,'No local serial socket')
            try:
                self.sock=socket.create_connection(('127.0.0.1',port),timeout=1);break
            except OSError:time.sleep(.05)
        self.sock.settimeout(3700)
        def drain():
            try:
                while self.sock.recv(65536):pass
            except OSError:pass
        threading.Thread(target=drain,daemon=True).start()
        require(self.next(80)=='READY','Guest did not mount')
    def next(self,timeout=8):
        until=time.monotonic()+timeout
        while True:
            if self.serial.exists():
                with self.serial.open('rb') as f:
                    f.seek(self.pos)
                    while True:
                        line=f.readline()
                        if not line.endswith(b'\n'):break
                        self.pos=f.tell()
                        if b'GUEST| DS12 ' in line:
                            return line.split(b'GUEST| DS12 ',1)[1].rstrip(b'\r\n').decode('ascii')
            require(self.proc.poll() is None and time.monotonic()<until,'Guest UART stopped responding')
            time.sleep(.01)
    def ask(self,msg):
        data=msg.encode('ascii')
        require(0<len(data)<=110 and b'\n' not in data,'Invalid command length')
        # Wait for an ARM64 acknowledgement every eight bytes.
        while len(data)>=8:
            self.sock.sendall(data[:8]);data=data[8:]
            require(self.next()=='MORE','Packet acknowledgement missing')
        self.sock.sendall(data+b'\n')
        return self.next()
class Shell:
    def __init__(self,uart,disk,note):
        self.u,self.disk,self.note=uart,disk,note
        self.files=read_disk(disk)
        self.value=0
    def listing(self):
        items=[]
        s=self.u.ask('l')
        while s.startswith('FILE ') and len(items)<32:
            items.append(s[5:]);s=self.u.next()
        require(s=='END' and items==list(self.files),'Guest directory mismatch')
        return items
    def cat(self,n):
        reply=self.u.ask('r'+n+'|')
        if n not in self.files:
            require(reply in ('MISSING','FULL'),'Unexpected lookup result')
            return None
        i=list(self.files).index(n)
        prefix='DATA '+chr(65+i)+n+'|'
        require(reply.startswith(prefix) and reply[len(prefix):]==self.files[n],'Wrong guest data for '+n)
        return reply[len(prefix):]
    def write(self,n,t):
        require(valid(n,t),'Invalid file')
        require(n in self.files or len(self.files)<32,'Disk full')
        reply=self.u.ask('w'+n+'|'+t)
        i=list(self.files).index(n) if n in self.files else len(self.files)
        require(reply=='SAVE '+chr(65+i)+n+'|'+t,'Unconfirmed write. Disk unchanged.')
        key,data=reply[6:].split('|',1)
        require(read_disk(self.disk)==self.files,'Volume changed externally')
        self.files[key]=data
        require(self.cat(n)==t,'Guest readback mismatch')
        save(self.disk,self.files)
        self.note('Saved '+n+' ('+str(len(t))+' bytes)')
    def cell(self,key):
        if key=='i':self.value+=1
        elif key.isdigit():self.value=int(key)
        answer=self.u.ask(key)
        require(answer==f'CELL 0x{self.value:016X}','Scratch cell mismatch')
        print(answer)
    def mmu(self):
        reply=self.u.ask('m')
        require(re.fullmatch('SCTLR 0x[0-9A-F]{16}',reply) and int(reply.split()[1],16)&1,'MMU check failed')
        self.note(reply)
    def check(self):
        names=self.listing()
        for n in names:self.cat(n)
        self.mmu()
        self.note('Guest directory and '+str(len(names))+' file contents verified')
HELP="""ls                   list guest files
cat NAME             read from the ARM64 guest
write NAME TEXT      create or replace a file, saved immediately
df                   show free slots
set 0-9, inc, peek   volatile guest scratch cell
mmu                  read the guest memory-control register
reboot               cold boot and verify every saved file
exit                 close, verifying any new writes on a fresh boot"""
def shell(sh,deadline):
    print(HELP,flush=True)
    while True:
        remaining=deadline-time.monotonic()
        if remaining<=0:return 'rotate'
        print('dragon12> ',end='',flush=True)
        if not select.select([sys.stdin],[],[],remaining)[0]:return 'rotate'
        line=sys.stdin.readline()
        if not line:return 'exit'
        fields=line.strip().split(None,2)
        if not fields:continue
        cmd=fields[0].lower()
        if cmd in ('exit','reboot') and len(fields)==1:return cmd
        if cmd=='ls':print('  '.join(sh.listing()) or '(empty)')
        elif cmd=='df':print(32-len(sh.listing()),'free file slots of 32')
        elif cmd=='mmu':sh.mmu()
        elif cmd in ('peek','inc'):sh.cell(cmd[0])
        elif cmd=='set' and len(fields)==2 and re.fullmatch('[0-9]',fields[1]):sh.cell(fields[1])
        elif cmd=='cat' and len(fields)==2 and nameok(fields[1]):
            data=sh.cat(fields[1]);print('File missing' if data is None else data)
        elif cmd=='write' and len(fields)==3 and valid(fields[1],fields[2]):
            if len(sh.files)>=32 and fields[1] not in sh.files:print('Disk full')
            else:sh.write(fields[1],fields[2])
        elif cmd in ('help','?'):print(HELP)
        else:print('Use help. Names are 1-23 ASCII letters/digits with . _ - after the first character. Text is up to 80 printable ASCII characters.')
def boot(exe,base,seconds,out,disk,note,action):
    proc=None;uart=None
    serial=out/'boot/serial.txt'
    try:
        for name in ('kernel.S','monitor.inc'):shutil.copyfile(out.parent/name,out/name)
        snapshot=encode(read_disk(disk))
        (out/'mounted.bin').write_bytes(snapshot)
        subprocess.run(['clang','--target=aarch64-none-elf','-march=armv8.6-a','-c','kernel.S','-o','guest.o'],cwd=out,check=True)
        guest=out/'guest.bin'
        raw=text_section(out/'guest.o')
        require(snapshot in raw,'Missing mounted disk snapshot')
        guest.write_bytes(raw)
        note('ARM64 module SHA256 '+sha(guest))
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        env=dict(os.environ,DS_CODE=str(out.parent/'code.fd'),DS_VARS=str(out.parent/'vars.fd'))
        cmd=[str(exe),'boot','run','--scenario','system-kernel','--image',str(out.parent/'stela-deploy.efi'),'--module',str(guest),'--console',str(port),'--timeout',str(seconds),'--output',str(out/'boot')]
        (out/'command.json').write_text(json.dumps(cmd))
        with (out/'xtask.log').open('wb') as log:
            start=time.monotonic()
            proc=subprocess.Popen(cmd,env=env,cwd=base,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            uart=UART(proc,serial,port)
            sh=Shell(uart,disk,note)
            sh.check()
            sh.cell('p')
            note('PASS fresh guest scratch cell is zero')
            result=action(sh,start+seconds-20)
            require(uart.ask('q')=='RESUME','Guest did not resume')
            rc=proc.wait(timeout=max(5,seconds+10-(time.monotonic()-start)))
        verify(rc,json.loads((out/'boot/run.json').read_text()),serial.read_text(errors='replace'))
        note('PASS kernel register checks and idle exit')
        return result
    except BaseException:
        for f in [out/'xtask.log',out/'boot/stderr.txt',serial]:
            if f.exists():print(f.name,f.read_text(errors='replace')[-600:])
        raise
    finally:
        if uart:uart.sock.close()
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait()
            except ProcessLookupError:pass
def cycle(out,disk,note,run,smoke,minutes):
    demo={'hello.txt':'Hello Lisa and Henric from DragonSilicon!','boot.txt':'Created on the ARM64 guest. Read me after reboot.'}
    def create(sh,deadline):
        for n,t in demo.items():
            if n not in sh.files and len(sh.files)<32:sh.write(n,t)
        require(sh.files,'No files available for reboot test')
        sh.cell('7')
        return dict(sh.files)
    note('Boot 1 | create missing samples without replacing existing files')
    expected=run(1,create)
    number=1
    end=None
    final=smoke
    while True:
        number+=1
        note('Boot '+str(number)+' | reopen disk and verify in a new QEMU process')
        def inspect(sh,deadline):
            nonlocal end
            require(sh.files==expected,'Saved directory changed between boots')
            for n in demo:
                if n in sh.files:note(n+' | '+sh.cat(n))
            note('PASS cold boot | '+str(len(expected))+' files matched the preceding boot')
            if end is None:end=time.monotonic()+minutes*60
            if final or time.monotonic()>=end:return 'exit',dict(sh.files)
            result=shell(sh,min(end,deadline))
            if result=='rotate' and time.monotonic()>=end:result='exit'
            return result,dict(sh.files)
        result,after=run(number,inspect)
        if result=='exit' and after==expected:break
        final=result=='exit'
        expected=after
        if final:note('Verifying your edits on one last cold boot.')
        elif result=='rotate':note('Refreshing the VM before its timeout. Files persist, scratch resets.')
    note('PASS Alpha012 | '+str(number)+' clean boots | volume SHA256 '+sha(disk))
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--minutes',type=int,default=15,choices=range(2,60),metavar='2..59')
    ap.add_argument('--smoke',action='store_true',help='Two automated boots, no prompt or launcher rebuild')
    ap.add_argument('--quick',action='store_true',help='Reuse original xtask throughout, reboot every ~100 s')
    ap.add_argument('--report',type=P,default=OLD)
    args=ap.parse_args()
    require(os.geteuid()!=0,'Run as a regular user.')
    os.umask(0o077)
    REPORTS.mkdir(exist_ok=True,parents=True)
    lock=(REPORTS/'.alpha012.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    old=args.report.resolve()
    out=P(tempfile.mkdtemp(prefix='Alpha012-',dir=REPORTS))
    def note(s):
        print(s,flush=True)
        with (out/'summary.txt').open('a') as f:print(s,file=f)
    note('Report '+str(out))
    try:
        for name,h in [('stela-deploy.efi',IMAGE),('code.fd',CODE),('vars.fd',VARS)]:
            shutil.copyfile(old/name,out/name)
            require(sha(out/name)==h,'Alpha010 hash mismatch for '+name)
        prepare(old,WORK,out)
        disk=WORK/'volume.img'
        require(not disk.is_symlink(),'Refusing symlinked volume')
        if not disk.exists():
            require(not disk.with_suffix('.bak').exists(),'Volume missing but backup exists. Preserve backup for recovery.')
            save(disk,{})
        read_disk(disk)
        note('Volume '+str(disk)+' | 32 text files, 80 printable ASCII characters each. Snapshots and logs retain text.')
        shutil.copyfile(disk,out/'before.img')
        mode=launcher(2 if args.quick or args.smoke else min(60,args.minutes+1),out,note)
        def run(idx,action):
            d=out/f'boot-{idx:02}';d.mkdir()
            return boot(*mode,d,disk,note,action)
        cycle(out,disk,note,run,args.smoke,args.minutes)
        shutil.copyfile(disk,out/'after.img')
        return 0
    except (Exception,KeyboardInterrupt) as e:
        note('INCOMPLETE '+str(e))
        return 1
if __name__=='__main__':sys.exit(main())
