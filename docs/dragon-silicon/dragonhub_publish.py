#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0-or-later
"""Local-only inventory, explicit review, and non-forced Git publishing."""
import argparse, hashlib, json, os, re, subprocess, sys
from pathlib import Path
from datetime import datetime, timezone

HOME = Path.home()
ROOT = HOME / 'DragonHub' / 'Recovered-Artifacts'
STAGE = ROOT / 'staged'
LEDGER = ROOT / 'upload-ledger.jsonl'
MAX = 1024 * 1024
EXT = {'.md', '.txt', '.log', '.py', '.rs', '.c', '.h', '.cpp', '.hpp', '.sh', '.toml', '.yaml', '.yml', '.json', '.csv', '.patch', '.diff', '.s', '.asm'}
DENY = re.compile(r'(^|[._-])(auth|credential[s]?|secret[s]?|token[s]?|password[s]?|session[s]?|history|cookie[s]?|keychain)([._-]|$)|^\.env', re.I)
SENSITIVE = re.compile(r'(?im)\b(password|passwd|api[_ -]?key|access[_ -]?token|refresh[_ -]?token|client[_ -]?secret|authorization|serial number|hardware uuid|provisioning udid)\b["\']?\s*[=:]|-----BEGIN [A-Z ]*PRIVATE KEY-----|\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,}|sk-[A-Za-z0-9_-]{20,}|AKIA[A-Z0-9]{16})\b|\bsudo\s+-S\b|/Users/[^/\s]+|/home/[^/\s]+|[A-Z]:\\Users\\[^\\\s]+|\b[A-F0-9]{8}(?:-[A-F0-9]{4}){3}-[A-F0-9]{12}\b')

def read_candidate(p):
    if p.is_symlink() or not p.is_file() or p.suffix.lower() not in EXT or DENY.search(p.name):
        raise ValueError('not an allowed text artifact')
    with p.open('rb') as f:
        data = f.read(MAX + 1)
    if len(data) > MAX or b'\0' in data:
        raise ValueError('binary or oversized artifact')
    decoded = data.decode('utf-8')
    if SENSITIVE.search(decoded):
        raise ValueError('possible sensitive content; make a separate redacted copy')
    return data

def digest(data):
    return hashlib.sha256(data).hexdigest()

def inventory():
    roots = [HOME/'DragonHub', HOME/'.local/share', HOME/'.local/state', HOME/'.config', HOME/'.cache', HOME/'Library/Application Support', HOME/'Library/Caches', HOME/'.kilo', HOME/'.kilocode', HOME/'.opencode', Path('/private/tmp')]
    if os.environ.get('TMPDIR'):
        roots.append(Path(os.environ['TMPDIR']))
    seen = set()
    projects = {}
    with (ROOT/'inventory.jsonl').open('w') as out:
        for root in roots:
            if not root.is_dir(): continue
            for base, dirs, files in os.walk(root, followlinks=False):
                if '.git' in dirs or '.git' in files:
                    try:
                        url = git(Path(base),'remote','get-url','origin')
                        match = re.fullmatch(r'(?:https://github.com/|git@github.com:|ssh://git@github.com/)HenricHuntsman/([A-Za-z0-9_.-]+?)(?:\.git)?',url)
                        if match: projects[base] = match.group(1)
                    except (OSError, subprocess.CalledProcessError): pass
                dirs[:] = [d for d in dirs if d not in {'.git','node_modules','target','Recovered-Artifacts'} and not (Path(base)/d).is_symlink()]
                for name in files:
                    p = Path(base)/name
                    try:
                        if p.is_symlink() or not p.is_file(): continue
                        real = p.resolve()
                        if real in seen: continue
                        seen.add(real)
                        st = p.stat()
                        kind = 'reviewable-text' if p.suffix.lower() in EXT and not DENY.search(name) and st.st_size <= MAX else 'inventory-only'
                        out.write(json.dumps({'path':str(p),'bytes':st.st_size,'modified':st.st_mtime,'kind':kind})+'\n')
                    except OSError: continue
    with (ROOT/'projects.json').open('w') as out: json.dump(projects,out,indent=2)
    print('Local inventory:', ROOT/'inventory.jsonl', 'entries:', len(seen))
    print('Candidate project mapping:', ROOT/'projects.json', 'entries:',len(projects))

def stage(paths):
    for raw in paths:
        p = Path(raw).expanduser()
        data = read_candidate(p)
        dest = STAGE / (digest(data)+p.suffix.lower())
        if dest.exists():
            if dest.is_symlink() or dest.read_bytes() != data: raise ValueError('staging collision')
        else:
            with dest.open('xb') as f: f.write(data)
        print('Review:', dest, '\nSHA256:', digest(data))

def git(repo,*args):
    return subprocess.check_output(['git','-C',str(repo),*args],text=True).strip()

def publish(args):
    repo = Path(args.repo).expanduser().resolve()
    if not re.fullmatch(r'[A-Za-z0-9_.-]+',args.project) or args.project in {'.','..'}: raise ValueError('invalid project')
    if not args.branch.startswith('research/'): raise ValueError('research branch required')
    expected = 'https://github.com/HenricHuntsman/'+args.project+'.git'
    urls = {expected,expected[:-4],'git@github.com:HenricHuntsman/'+args.project+'.git','ssh://git@github.com/HenricHuntsman/'+args.project+'.git'}
    if git(repo,'remote','get-url','origin') not in urls or git(repo,'remote','get-url','--push','--all','origin') not in urls: raise ValueError('origin does not match approved project')
    if git(repo,'branch','--show-current') != args.branch or git(repo,'status','--porcelain'): raise ValueError('checkout must be clean and on selected research branch')
    ref = 'refs/heads/'+args.branch
    head = git(repo,'rev-parse','HEAD')
    remote = git(repo,'ls-remote','--heads','origin',ref).split()
    if not remote or remote[0] != head: raise ValueError('local and remote heads differ; synchronize manually')
    p = Path(args.file).expanduser()
    if p.is_symlink() or p.resolve().parent != STAGE.resolve(): raise ValueError('select a staged file')
    data = read_candidate(p)
    sha = digest(data)
    if sha != args.approved_sha256: raise ValueError('approval hash mismatch')
    if LEDGER.exists():
        for line in LEDGER.read_text().splitlines():
            entry = json.loads(line)
            if (entry['sha256'], entry['project'], entry['branch']) == (sha, args.project, args.branch):
                raise ValueError('already recorded in upload ledger')
    relative = Path('docs/recovered-artifacts') / (sha+p.suffix.lower())
    dest = repo / relative
    if dest.parent.resolve() != dest.parent or dest.is_symlink(): raise ValueError('unsafe destination')
    if dest.exists() or any(dest.parent.glob(sha+'.*')): raise ValueError('already present; no overwrite')
    dest.parent.mkdir(parents=True,exist_ok=True)
    with dest.open('xb') as f: f.write(data)
    git(repo,'add','--',str(relative))
    git(repo,'commit','-m','research: add reviewed artifact '+sha[:12],'--',str(relative))
    commit = git(repo,'rev-parse','HEAD')
    git(repo,'push','origin','HEAD:'+ref)
    verified = git(repo,'ls-remote','--heads','origin',ref).split()
    if not verified or verified[0] != commit: raise ValueError('push verification failed; inspect remote before retry')
    url = 'https://github.com/HenricHuntsman/'+args.project+'/commit/'+commit
    with LEDGER.open('a') as f: f.write(json.dumps({'sha256':sha,'project':args.project,'branch':args.branch,'commit':commit,'url':url,'time':datetime.now(timezone.utc).isoformat()})+'\n')
    print('Verified:',url)

def main():
    os.umask(0o077)
    ROOT.mkdir(parents=True,exist_ok=True)
    STAGE.mkdir(exist_ok=True)
    if ROOT.is_symlink() or STAGE.is_symlink() or LEDGER.is_symlink() or any((ROOT/n).is_symlink() for n in ('inventory.jsonl','projects.json')):
        raise ValueError('unsafe staging or ledger path')
    parser=argparse.ArgumentParser(description=__doc__)
    sub=parser.add_subparsers(dest='action',required=True)
    sub.add_parser('inventory')
    st=sub.add_parser('stage'); st.add_argument('paths',nargs='+')
    pub=sub.add_parser('publish'); pub.add_argument('--repo',required=True); pub.add_argument('--project',required=True); pub.add_argument('--branch',required=True); pub.add_argument('--approved-sha256',required=True); pub.add_argument('file')
    args=parser.parse_args()
    if args.action=='inventory': inventory()
    elif args.action=='stage': stage(args.paths)
    else: publish(args)

if __name__=='__main__':
    try: main()
    except (ValueError,OSError,UnicodeError,subprocess.CalledProcessError) as exc:
        print('Stopped:',exc,file=sys.stderr); sys.exit(1)
