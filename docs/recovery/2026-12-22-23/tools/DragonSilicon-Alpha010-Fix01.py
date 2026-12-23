#!/usr/bin/env python3
"""Restore the pinned sparse Linux dependency for DragonSilicon's UEFI build."""
import hashlib, os, pathlib, re, subprocess, sys, tempfile
P=pathlib.Path
H=P.home()/'DragonHub'
SRC=H/'DragonSilicon/Alpha010/source'
OLD=H/'DragonSilicon-Reports/Alpha009-2gpxyqg2/source'
REF='b448a61f66a98cd6287e4712d4d6a2bab16a5ba2'
REPO='https://github.com/HenricHuntsman/DragonSilicon.git'
LINUX='https://github.com/gregkh/linux.git'
def check(ok,msg):
    if not ok:raise RuntimeError(msg)
def git(d,*args,data=None):
    return subprocess.run(['git','-c','core.hooksPath=/dev/null','-c','commit.gpgSign=false',*args],cwd=d,input=data,stdout=subprocess.PIPE,check=True).stdout.decode().strip()
def pin_for(scratch,src):
    for d in [OLD,src,P('/tmp/kilo/dragonsilicon/DragonSilicon')]:
        if not (d/'.git').is_dir():continue
        try:
            if (d/'third_party/linux.sparse').read_bytes()!=(src/'third_party/linux.sparse').read_bytes():continue
            entry=git(d,'ls-files','--stage','--','third_party/linux')
            match=re.fullmatch(r'160000 ([0-9a-f]{40}) 0\s+third_party/linux',entry)
            if match:return match[1]
        except (OSError,subprocess.CalledProcessError):pass
    print('Reading pinned DragonSilicon Git tree because the source copy lacks submodule metadata.',flush=True)
    git(scratch,'init','-q')
    git(scratch,'remote','add','origin',REPO)
    git(scratch,'fetch','--depth=1','--filter=blob:none','--no-tags','origin',REF)
    entry=git(scratch,'ls-tree',REF,'--','third_party/linux')
    check(entry.startswith('160000 commit '),'No Linux gitlink at the reference revision')
    def matches(path):
        p=src/path
        if p.is_file():return git(scratch,'rev-parse',REF+':'+path)==git(src,'hash-object',str(p))
        return False
    check(matches('third_party/linux.sparse'),'Sparse file differs from reference, stopping.')
    path='third_party/patches/linux'
    listed=git(scratch,'ls-tree','-r','--name-only',REF,'--',path).splitlines()
    check(sorted(x for x in listed if x.endswith('.patch'))==sorted(x.relative_to(src).as_posix() for x in (src/path).glob('*.patch')) and all(matches(x) for x in listed if x.endswith('.patch')),'Patch series differs from reference')
    return entry.split()[2]
def install(src):
    parent=src/'third_party'
    dst=parent/'linux'
    sparse=(parent/'linux.sparse').read_bytes()
    series=sorted((parent/'patches/linux').glob('*.patch'))
    def valid(d):
        return (d/'.git').is_dir() and (d/'drivers/acpi/acpica').is_dir() and (d/'include/acpi/acpi.h').is_file()
    check(not dst.is_symlink(),'Preserving linked Linux directory')
    if valid(dst):
        print('Keeping existing ACPICA checkout',flush=True)
        return
    check(not dst.exists() or (dst.is_dir() and not any(dst.iterdir())),'Preserving nonempty incomplete folder '+str(dst))
    with tempfile.TemporaryDirectory(prefix='.ds-fetch-',dir=parent) as tmp:
        t=P(tmp)
        pin=pin_for(t,src)
        check(re.fullmatch('[a-f0-9]{40}',pin),'Invalid pin')
        print('Linux commit',pin,'| patches',len(series),flush=True)
        d=t/'linux'
        d.mkdir()
        git(d,'init','-q')
        git(d,'config','core.autocrlf','false')
        git(d,'remote','add','origin',LINUX)
        git(d,'sparse-checkout','set','--no-cone','--stdin',data=sparse)
        git(d,'fetch','--depth=1','--filter=blob:none','--no-tags','origin',pin)
        git(d,'checkout','-b','stela',pin)
        check(git(d,'rev-parse','HEAD')==pin,'Wrong Linux revision')
        h=hashlib.sha256(pin.encode()+sparse)
        for patch in series:
            h.update(patch.name.encode())
            h.update(hashlib.sha256(patch.read_bytes()).digest())
        if series:git(d,'-c','user.name=Stela','-c','user.email=stela@localhost','am','--3way','--committer-date-is-author-date',*map(str,series))
        check(valid(d),'Missing ACPICA sources after sparse checkout')
        (d/'.git/stela-series').write_text(h.hexdigest()+' '+git(d,'rev-parse','HEAD')+'\n')
        d.rename(dst)
        print('Linux dependency ready',dst,flush=True)
def main():
    check(os.geteuid()!=0,'Run as a normal user.')
    script=P(__file__).resolve().with_name('DragonSilicon-Alpha010.py')
    check(script.is_file(),'Keep the original Alpha010 script beside Fix01.')
    check((SRC/'xtask/src/boot/dragon010.inc').is_file(),'Missing Alpha010 project')
    install(SRC)
    os.execv(sys.executable,[sys.executable,str(script),'--allow-fetch',*sys.argv[1:]])
if __name__=='__main__':
    try:main()
    except Exception as e:sys.exit('INCOMPLETE '+str(e))
