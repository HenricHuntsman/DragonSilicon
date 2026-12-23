#!/usr/bin/env python3
"""DragonSilicon Alpha005: conservative, non-mutating source/test audit.

Uses the current local sources; no Git requirement, no package installation,
no source edits, no disabling tests, no CPU capability spoofing, and no pushes.
Requires Python 3.9+, Cargo/Rustup and the pinned Rust 1.99.1 toolchain.
"""
import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tarfile

TEST_PREFIX = 'execution::checked_memory::tests::'
CONTROLS = [
    'checked_low128_literal_entry_requires_context_and_preserves_full_fault_state',
    'native_shared_scalar_lse_matrix_preserves_complete_state_and_neighbors',
]
REMAINING = [
    'native_checked_literals_preserve_all_state_memory_and_precise_fault_prefix',
    'competing_native_llsc_workers_commit_every_increment_without_a_process_lock',
    'native_ordinary_alias_writes_invalidate_reservations_even_after_aba',
    'native_fault_keeps_prior_effects_and_exact_source_without_later_effects',
    'native_shared_atomic_fault_direction_prefix_and_failed_cas_invalidation_are_precise',
    'native_ordered_source_features_sign_extension_and_raw_control_refusals_are_exact',
    'concurrent_native_lse_and_llsc_share_alias_reservations_without_a_process_lock',
    'same_value_writers_invalidate_alias_exclusives',
    'native_ordered_release_acquire_publishes_ordinary_data_across_host_workers',
]
SKIP_DIRS = {'target', '.cache', '__pycache__', '.venv', '.tox', 'node_modules'}
SIGNATURES = [
    'Memory(Unsupported)', 'memory service refused: unsupported',
    'Memory(Domain)', 'memory service refused: domain',
    'atomic-load16', 'host lacks required', 'MXCSR', 'panicked at',
    'error: could not compile', 'error: test failed', 'test result:',
]


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for block in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(block)
    return digest.hexdigest()


def snapshot(project, destination):
    name = 'DragonSilicon-Alpha005-PRETEST-SOURCE.tar.gz'
    target = destination / name
    # Preserve the whole working tree, including an existing .git (if present).
    # Exclude only build outputs/caches and transient downloads.
    with tarfile.open(target, 'w:gz', dereference=False) as archive:
        def filt(info):
            parts = Path(info.name).parts
            if any(part in SKIP_DIRS for part in parts):
                return None
            if info.name.endswith(('.ipsw', '.dmg', '.part')):
                return None
            return info
        archive.add(str(project), arcname='DragonSilicon', recursive=True, filter=filt)
    with tarfile.open(target, 'r:gz') as archive:
        names = archive.getnames()
        if 'DragonSilicon/Cargo.toml' not in names:
            raise RuntimeError('Source snapshot verification failed: Cargo.toml missing')
    return {'filename': name, 'bytes': target.stat().st_size,
            'sha256': sha256_file(target)}


def terminate_group(proc):
    try:
        os.killpg(proc.pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    try:
        proc.wait(timeout=5)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        proc.wait()


def run_test(command, cwd, log_path, timeout):
    env = os.environ.copy()
    env['CARGO_BUILD_JOBS'] = '1'
    env['RUST_BACKTRACE'] = '1'
    env['RUST_TEST_THREADS'] = '1'
    with log_path.open('wb') as log:
        log.write(('Command: ' + ' '.join(command) + '\n').encode())
        log.flush()
        p = subprocess.Popen(command, cwd=str(cwd), env=env, stdout=log,
                             stderr=subprocess.STDOUT, start_new_session=True)
        timed_out = False
        try:
            code = p.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            timed_out = True
            terminate_group(p)
            code = 124
            log.write(b'\nAUDIT TIMEOUT: only this test process group was terminated.\n')
    text = log_path.read_text(errors='replace')
    found = []
    for line in text.splitlines():
        if any(signature.lower() in line.lower() for signature in SIGNATURES):
            found.append(line.strip()[:400])
    # Keep only representative lines, not private full transcripts in the JSON.
    return {'exit_code': code, 'timed_out': timed_out,
            'log': str(log_path), 'signals': found[:12],
            'log_sha256': sha256_file(log_path)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--mode', choices=['mac', 'fedora'], required=True,
                        help='mac: x86_64-apple-darwin under Rosetta; fedora: native AMD x86-64')
    parser.add_argument('--project', type=Path, default=None,
                        help='Local source directory (defaults to ~/DragonHub/DragonSilicon on Mac)')
    parser.add_argument('--quick', action='store_true',
                        help='Only run the two passing control tests and one failing test')
    parser.add_argument('--dry-run', action='store_true',
                        help='Show commands and paths without writing or running anything')
    parser.add_argument('--timeout', type=int, default=240,
                        help='Per-test timeout seconds (default 240)')
    args = parser.parse_args()
    home = Path.home()
    default_project = home / 'DragonHub' / ('DragonSilicon' if args.mode == 'mac'
                                             else 'DragonSilicon-Alpha004-Test')
    project = (args.project or default_project).expanduser().resolve()
    stamp = dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    destination = home / 'DragonHub' / 'TestReports' / 'Alpha005' / ('Audit-' + stamp)
    backup = home / 'DragonHub' / 'Backups' / 'DragonSilicon' / ('Alpha005-PRETEST-' + stamp)
    tests = CONTROLS + (REMAINING[:1] if args.quick else REMAINING)
    base = ['cargo', '+1.99.1', 'test', '--locked', '-p', 'stela-engine', '--lib']
    if args.mode == 'mac':
        base += ['--target', 'x86_64-apple-darwin']
    commands = [(name, base + [TEST_PREFIX + name, '--', '--exact', '--nocapture', '--test-threads=1'])
                for name in tests]
    print('DragonSilicon Alpha005 checked-memory audit')
    print('Mode:', args.mode, '| Host:', platform.system(), platform.machine())
    print('Project:', project)
    print('Logs:', destination)
    print('Source snapshot:', backup)
    print('Tests:', len(tests), '| Cargo build jobs: 1')
    if args.dry_run:
        for name, command in commands:
            print(name + ':', ' '.join(command))
        return 0
    if not (project / 'Cargo.toml').is_file() or not (project / 'crates' / 'stela-engine').is_dir():
        print('ERROR: invalid project directory; refusing to run.', file=sys.stderr)
        return 2
    if not shutil.which('cargo'):
        print('ERROR: cargo not on PATH; source ~/.cargo/env first.', file=sys.stderr)
        return 2
    if args.mode == 'fedora' and platform.machine() != 'x86_64':
        print('ERROR: native Fedora mode requires an actual x86_64 machine.', file=sys.stderr)
        return 2
    if args.mode == 'mac' and platform.system() != 'Darwin':
        print('ERROR: Mac mode only runs on macOS.', file=sys.stderr)
        return 2
    if shutil.disk_usage(str(project)).free < 2 * 1024 ** 3:
        print('ERROR: less than 2 GiB available. Check free storage first.', file=sys.stderr)
        return 2
    destination.mkdir(parents=True, exist_ok=False)
    backup.mkdir(parents=True, exist_ok=False)
    print('Creating source snapshot before testing (no project files changed)...', flush=True)
    try:
        source_archive = snapshot(project, backup)
    except Exception as exc:
        print('ERROR: source snapshot failed; no tests run:', exc, file=sys.stderr)
        return 3
    print('Snapshot PASS:', source_archive['filename'], source_archive['bytes'], 'bytes', flush=True)
    files = {}
    for rel in ['Cargo.toml', 'Cargo.lock', 'rust-toolchain.toml',
                'crates/stela-engine/src/execution/checked_memory/tests.rs',
                'crates/stela-engine/src/system/process_memory.rs',
                'crates/stela-engine/src/system/process_memory/low128.rs']:
        p = project / rel
        if p.is_file():
            files[rel] = sha256_file(p)
    for rel in ['crates/stela-engine/src/system/process_memory.rs',
                'crates/stela-engine/src/system/process_memory/low128.rs']:
        p = project / rel
        if p.is_file() and 'ALPHA005 ' in p.read_text(errors='replace'):
            print('WARNING: temporary ALPHA005 diagnostic instrumentation remains in', rel)
    result = {'mode': args.mode, 'host': platform.platform(),
              'project': str(project), 'timestamp': stamp,
              'source_snapshot': {'folder': str(backup), **source_archive},
              'source_hashes': files, 'results': {}}
    for index, (name, command) in enumerate(commands, 1):
        print('[%d/%d] %s' % (index, len(commands), name), flush=True)
        one = run_test(command, project, destination / (name + '.log'), args.timeout)
        result['results'][name] = one
        print('  exit:', one['exit_code'], 'timeout:', one['timed_out'], flush=True)
        (destination / 'AUDIT-RESULTS.json').write_text(json.dumps(result, indent=2) + '\n')
    lines = ['# DragonSilicon Alpha005 checked-memory audit', '',
             'Mode: **%s**; host: `%s`' % (args.mode, result['host']),
             'Snapshot: `%s`; SHA-256 `%s`' % (source_archive['filename'], source_archive['sha256']),
             '', '| Test | Exit | Notable evidence |', '|---|---:|---|']
    for name, item in result['results'].items():
        evidence = next((s for s in item['signals'] if 'unsupported' in s.lower() or 'domain' in s.lower()),
                        item['signals'][-1] if item['signals'] else 'See full log')
        evidence = evidence.replace('|', '/')[:110]
        lines.append('| `%s` | %s | %s |' % (name, item['exit_code'], evidence))
    lines += ['', 'Exit 0 means this exact test passed on this host. A capability-related refusal is **not**',
              'proof that the same native instruction behavior passed on x86-64 hardware.',
              'Keep full test files and source snapshots private until scrubbed.', '']
    (destination / 'AUDIT-SUMMARY.md').write_text('\n'.join(lines))
    failures = sum(v['exit_code'] != 0 for v in result['results'].values())
    print('COMPLETE:', len(tests)-failures, 'passing;', failures, 'nonpassing.')
    print('Full logs and JSON:', destination)
    print('Source snapshot (SHA-256 verified):', backup / source_archive['filename'])
    return 0 if failures == 0 else 1


if __name__ == '__main__':
    sys.exit(main())
