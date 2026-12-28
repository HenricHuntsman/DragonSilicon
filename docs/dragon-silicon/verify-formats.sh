#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-or-later
# Native, non-destructive format-library validation for DragonSilicon.
set -euo pipefail
case "${1:-}" in
  "") run_tests=0 ;;
  --run) run_tests=1 ;;
  *) echo "Usage: bash $0 [--run]" >&2; exit 2 ;;
esac
if [ "$#" -gt 1 ]; then exit 2; fi
cd "$(dirname "$0")/../.."
toolchain=1.99.1
printf 'Baseline commit: '
git rev-parse HEAD
printf 'Working tree changes: '
git status --porcelain | wc -l
printf 'Available workspace storage:\n'
df -h .
printf 'Submodule state:\n'
git submodule status
if ! command -v rustup >/dev/null 2>&1; then
  echo "BLOCKED: rustup is missing." >&2
  exit 1
fi
if ! rustup toolchain list | grep -q "^$toolchain-"; then
  echo "BLOCKED: pinned Rust $toolchain is not installed." >&2
  exit 1
fi
version="$(rustup run "$toolchain" rustc -vV)"
printf '%s\n' "$version"
host="$(printf '%s\n' "$version" | awk '/^host: / {print $2}')"
case "$host" in
  aarch64-apple-darwin|x86_64-apple-darwin|x86_64-unknown-linux-gnu|x86_64-unknown-linux-musl|aarch64-unknown-linux-gnu) ;;
  *) echo "BLOCKED: unrecognized native test host: $host" >&2; exit 1 ;;
esac
printf 'Installed targets:\n'
rustup target list --installed --toolchain "$toolchain"
if command -v python3 >/dev/null 2>&1; then
  python3 --version
  if ! python3 -c 'import sys; sys.exit(0 if sys.version_info >= (3,10) else 1)'; then
    echo "NOTE: Python 3.10+ is required for the full distribution build."
  fi
fi
if [ -x "$HOME/.local/bin/ipsw" ]; then
  "$HOME/.local/bin/ipsw" version
elif command -v ipsw >/dev/null 2>&1; then
  ipsw version
else
  echo "NOTE: Blacktop IPSW is optional for these format tests."
fi
if [ "$run_tests" -eq 0 ]; then
  echo "Preflight complete; no tests run. Use --run to compile and test."
  exit 0
fi
# Conservative floor, not an estimate of total build requirements.
free_kib="$(df -Pk . | awk 'NR==2 {print $4}')"
case "$free_kib" in
  ''|*[!0-9]*) echo "BLOCKED: could not determine free space." >&2; exit 1 ;;
esac
if [ "$free_kib" -lt 5242880 ]; then
  echo "BLOCKED: less than 5 GiB free in workspace." >&2
  exit 1
fi
echo "Running native format-library tests on $host"
set +e
rustup run "$toolchain" cargo test --locked -p stela-formats --lib --target "$host"
status=$?
set -e
printf 'Format-test exit status: %s\n' "$status"
exit "$status"
