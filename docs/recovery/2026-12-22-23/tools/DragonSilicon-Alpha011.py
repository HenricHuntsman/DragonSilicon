#!/usr/bin/env python3
"""DragonSilicon Alpha011. Local ARM64 serial monitor for the Alpha010 test kernel.
No OS image, physical drive, root, package downloads or firmware changes.
First launch creates editable kernel.S and monitor.inc. Later runs preserve edits.
"""
import argparse,fcntl,hashlib,json,os,re,select,shutil,signal,socket,subprocess,sys,tempfile,time
from pathlib import Path as P
H=P.home()/'DragonHub'
REPORTS=H/'DragonSilicon-Reports'
OLD=REPORTS/'Alpha010-5l6khirx'
BASE=H/'DragonSilicon/Alpha010/source'
WORK=H/'DragonSilicon/Alpha011'
IMAGE='68180a64f751ec7ca8bb92125b13e75400aac19c511cc76d8f2cc1669833539d'
CODE='3bde4b79dc90a97f4632faee4ab830cfd2d81ddc3da544baadb9e8ce6924cbdf'
VARS='5d2ac383371b408398accee7ec27c8c09ea5b74a0de0ceea6513388b15be5d1e'
MONITOR=r'''// Alpha011 ARM64 serial monitor. x2 is the mapped S5L UART.
// A 64-bit scratch cell lives on the guest stack. No arbitrary addresses.
    sub sp, sp, #64
    stp x29, x30, [sp, #48]
    str xzr, [sp]
    adr x1, d11_ready
    bl d11_print
d11_rx:
    ldr w4, [x2, #0x10]
    tbz w4, #0, d11_rx
    ldr w6, [x2, #0x24]
    and w6, w6, #255
    cmp w6, #113
    b.eq d11_quit
    cmp w6, #109
    b.eq d11_mmu
    cmp w6, #112
    b.eq d11_peek
    cmp w6, #105
    b.eq d11_inc
    sub w6, w6, #48
    cmp w6, #9
    b.ls d11_set
    adr x1, d11_help
    bl d11_print
    b d11_rx
d11_inc:
    ldr x6, [sp]
    add x6, x6, #1
d11_set:
    str x6, [sp]
d11_peek:
    ldr x6, [sp]
    adr x1, d11_value
    b d11_hex
d11_mmu:
    mrs x6, sctlr_el1
    adr x1, d11_control
d11_hex:
    bl d11_print
    mov w7, #16
d11_digit:
    lsr x3, x6, #60
    lsl x6, x6, #4
    cmp w3, #10
    b.lo d11_number
    add w3, w3, #7
d11_number:
    add w3, w3, #48
    bl d11_put
    subs w7, w7, #1
    b.ne d11_digit
    mov w3, #10
    bl d11_put
    b d11_rx
d11_print:
    ldrb w3, [x1], #1
    cbz w3, d11_ret
d11_wait:
    ldr w4, [x2, #0x10]
    tbz w4, #1, d11_wait
    str w3, [x2, #0x20]
    b d11_print
d11_put:
    ldr w4, [x2, #0x10]
    tbz w4, #1, d11_put
    str w3, [x2, #0x20]
d11_ret:
    ret
d11_ready: .asciz "DS11 READY\n"
d11_help: .asciz "DS11 HELP | set 0-9 | inc | peek | mmu | exit\n"
d11_value: .asciz "DS11 CELL 0x"
d11_control: .asciz "DS11 SCTLR 0x"
d11_bye: .asciz "DS11 RESUME\n"
    .balign 4
d11_quit:
    adr x1, d11_bye
    bl d11_print
    ldp x29, x30, [sp, #48]
    add sp, sp, #64
    // Continue the original exception, ASID and task checks.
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
    for token in ('GUEST| STELA TEST KERNEL: MMU ON, UART MMIO','GUEST| DS11 READY','GUEST| DS11 RESUME','STOP idle'):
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
def session(proc,port,serial,start,smoke,note):
    def elapsed():return time.monotonic()-start
    def read():
        return serial.read_text(errors='replace') if serial.exists() else ''
    def lines():
        return re.findall(r'GUEST\| (DS11 [^\r\n]*)[\r\n]',read())
    # Connect before firmware writes the first banner, even on backends
    # that discard UART output until the first listener attaches.
    while True:
        require(proc.poll() is None and elapsed()<90,'UART socket did not open')
        try:
            connection=socket.create_connection(('127.0.0.1',port),timeout=1)
            break
        except OSError:time.sleep(.05)
    with connection as sock:
        import threading
        def drain():
            try:
                while sock.recv(65536):pass
            except OSError:pass
        sock.settimeout(125)
        threading.Thread(target=drain,daemon=True).start()
        while 'DS11 READY' not in lines():
            require(proc.poll() is None and elapsed()<95,'Guest did not reach the console')
            time.sleep(.12)
        note('ARM64 guest ready')
        def exchange(key,pattern):
            n=len(lines())
            sock.sendall(key.encode('ascii'))
            deadline=time.monotonic()+8
            while True:
                replies=lines()[n:]
                if replies:
                    note(replies[0])
                    require(re.fullmatch(pattern,replies[0]),'Unexpected guest reply to '+key)
                    return replies[0]
                require(proc.poll() is None and time.monotonic()<deadline,'No UART reply to '+key)
                time.sleep(.045)
        def cell(key,value):
            exchange(key,f'DS11 CELL 0x{value:016X}')
        def mmu():
            reply=exchange('m',r'DS11 SCTLR 0x[0-9A-F]{16}')
            require(int(reply.split()[-1],16)&1,'Guest MMU disabled')
        note('Checking guest input, stack storage, arithmetic and MMU')
        cell('7',7);cell('i',8);cell('p',8);cell('0',0);mmu()
        exchange('h','DS11 HELP .*')
        note('PASS serial round trip. Guest scratch cell reset to 0.')
        value=0
        if not smoke:
            print('Use set 0-9, inc, peek, mmu, help or exit. Auto-resume before the 120 s boot limit.',flush=True)
        try:
            while not smoke and elapsed()<104:
                left=max(0,104-elapsed())
                print(f'dragon11 [{int(left)}s]> ',end='',flush=True)
                if not select.select([sys.stdin],[],[],left)[0]:
                    print();break
                line=sys.stdin.readline()
                if not line:break
                cmd=line.lower().strip()
                if cmd in ('exit','quit','q'):break
                if cmd in ('inc','i'):
                    value=(value+1)%(1<<64);cell('i',value)
                elif cmd in ('peek','p'):cell('p',value)
                elif cmd in ('mmu','m'):mmu()
                elif cmd in ('help','h','?'):exchange('h','DS11 HELP .*')
                elif re.fullmatch(r'(?:set +)?[0-9]',cmd):
                    value=int(cmd[-1]);cell(cmd[-1],value)
                elif cmd:print('Use help for commands.')
        except KeyboardInterrupt:print()
        exchange('q','DS11 RESUME')
        proc.wait(timeout=max(5,130-elapsed()))
def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--smoke',action='store_true',help='Check UART and resume without prompting')
    ap.add_argument('--report',type=P,default=OLD)
    a=ap.parse_args()
    require(os.geteuid()!=0,'Run as a regular user')
    os.umask(0o077)
    REPORTS.mkdir(exist_ok=True,parents=True)
    lock=(REPORTS/'.alpha011.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    old=a.report.resolve()
    out=P(tempfile.mkdtemp(prefix='Alpha011-',dir=REPORTS))
    def note(s):
        print(s,flush=True)
        with (out/'summary.txt').open('a') as f:print(s,file=f)
    note('Report '+str(out))
    proc=None
    try:
        exe=BASE/'target/debug/xtask'
        require(exe.is_file(),'Missing Alpha010 xtask '+str(exe))
        for name,h in [('stela-deploy.efi',IMAGE),('code.fd',CODE),('vars.fd',VARS)]:
            shutil.copyfile(old/name,out/name)
            require(sha(out/name)==h,'Alpha010 hash mismatch for '+name)
        prepare(old,WORK,out)
        note('Editable guest source '+str(WORK))
        subprocess.run(['clang','--target=aarch64-none-elf','-march=armv8.6-a','-c','kernel.S','-o','guest.o'],cwd=out,check=True)
        guest=out/'guest.bin'
        guest.write_bytes(text_section(out/'guest.o'))
        note('ARM64 module SHA256 '+sha(guest))
        boot=out/'boot'
        serial=boot/'serial.txt'
        with socket.socket() as probe:
            probe.bind(('127.0.0.1',0));port=probe.getsockname()[1]
        env=dict(os.environ,DS_CODE=str(out/'code.fd'),DS_VARS=str(out/'vars.fd'))
        cmd=[str(exe),'boot','run','--scenario','system-kernel','--image',str(out/'stela-deploy.efi'),'--module',str(guest),'--console',str(port),'--timeout','120','--output',str(boot)]
        (out/'command.json').write_text(json.dumps(cmd))
        note('Booting a private x86 QEMU instance. Waiting for the ARM64 console.')
        with (out/'xtask.log').open('wb') as log:
            start=time.monotonic()
            proc=subprocess.Popen(cmd,env=env,cwd=BASE,stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
            session(proc,port,serial,start,a.smoke,note)
            rc=proc.wait(timeout=max(5,130-(time.monotonic()-start)))
        verify(rc,json.loads((boot/'run.json').read_text()),serial.read_text(errors='replace'))
        note('PASS Alpha011 interactive UART, kernel registers and idle exit')
        return 0
    except (Exception,KeyboardInterrupt) as e:
        note('INCOMPLETE '+str(e))
        for f in [out/'xtask.log',out/'boot/stderr.txt',out/'boot/serial.txt']:
            if f.exists():print(f.name,f.read_text(errors='replace')[-650:])
        return 1
    finally:
        if proc and proc.poll() is None:
            try:
                os.killpg(proc.pid,signal.SIGTERM)
                try:proc.wait(timeout=4)
                except subprocess.TimeoutExpired:
                    os.killpg(proc.pid,signal.SIGKILL);proc.wait()
            except ProcessLookupError:pass
if __name__=='__main__':sys.exit(main())
