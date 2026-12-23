#!/usr/bin/env python3
"""Read-only DragonSilicon Alpha003 Apple M2 test diagnostics.

Runs a small set of individual tests and captures full error messages without
hanging indefinitely. Does not edit project sources or skip tests.
"""
import argparse
import datetime as dt
import json
import os
from pathlib import Path
import platform
import signal
import subprocess
import sys

TESTS = [
    ("engine-memory-permission", "stela-engine", "system::process_memory::tests::unused_and_forgotten_tokens_never_install_authorization"),
    ("engine-source-renewal", "stela-engine", "system::process_memory::tests::source_generation_capture_and_same_domain_renewal_are_explicit"),
    ("driver-block", "stela-driver-base", "block::tests::a_failed_piece_ends_its_request_and_the_queue_goes_on"),
]


def capture(command, cwd, timeout, env):
    proc = subprocess.Popen(command, cwd=cwd, env=env,
        stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        start_new_session=True, errors="replace")
    try:
        out, _ = proc.communicate(timeout=timeout)
        return ("PASS" if proc.returncode == 0 else "FAIL", proc.returncode, out)
    except subprocess.TimeoutExpired:
        try:
            os.killpg(proc.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass
        out, _ = proc.communicate()
        return ("TIMEOUT", None, out)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=Path.home() / 'DragonHub/DragonSilicon')
    parser.add_argument('--out', type=Path, default=Path.home() / 'DragonHub/DragonSilicon-M2-diagnostics')
    parser.add_argument('--timeout', type=int, default=90, help='Per-test time limit in seconds')
    args = parser.parse_args()
    repo = args.repo.expanduser().resolve()
    if not (repo / 'Cargo.toml').is_file():
        parser.error(f'Not a Rust workspace: {repo}')
    if args.timeout < 10:
        parser.error('--timeout must be >= 10 seconds')
    outdir = args.out.expanduser().resolve() / dt.datetime.now().strftime('%Y%m%d-%H%M%S')
    outdir.mkdir(parents=True, exist_ok=False)
    env = os.environ.copy()
    env['CARGO_BUILD_JOBS'] = '1'
    env['RUST_BACKTRACE'] = '1'
    report = {'repository': str(repo), 'platform': platform.platform(), 'architecture': platform.machine(),
              'date_utc': dt.datetime.now(dt.timezone.utc).isoformat(), 'tests': []}
    clock = repo / 'crates/stela-driver-base/src/lib.rs'
    if clock.is_file():
        source = clock.read_text(errors='replace')
        report['clock_zero_fallback_detected'] = ('#[cfg(not(target_arch = "x86_64"))]\n        return 0;' in source)
        report['clock_unreachable_fallback_detected'] = ('unreachable!("the time-stamp counter read outside x86-64")' in source)
    for label, package, test_name in TESTS:
        command = ['cargo', 'test', '-p', package, '--lib', test_name, '--', '--exact', '--nocapture', '--test-threads=1']
        print(f'Running {label} (max {args.timeout}s)', flush=True)
        try:
            status, rc, log = capture(command, repo, args.timeout, env)
        except FileNotFoundError as exc:
            status, rc, log = 'ERROR', None, str(exc)
        filename = f'{label}.log'
        (outdir / filename).write_text('$ ' + ' '.join(command) + '\n' + log)
        matches = [line.strip() for line in log.splitlines()
                   if 'panicked at' in line or line.strip().startswith('error:') or 'test result:' in line]
        report['tests'].append({'label':label, 'test_name':test_name, 'status':status,
                                'exit_code':rc, 'log':filename, 'key_lines':matches[-12:]})
        print(f'  {status}: {outdir / filename}', flush=True)
    (outdir / 'summary.json').write_text(json.dumps(report, indent=2) + '\n')
    print('\nFinished. Share these files for analysis:')
    print(outdir / 'summary.json')
    print('and the .log files in the same directory.')
    return 0 if all(t['status'] == 'PASS' for t in report['tests']) else 1

if __name__ == '__main__':
    sys.exit(main())
