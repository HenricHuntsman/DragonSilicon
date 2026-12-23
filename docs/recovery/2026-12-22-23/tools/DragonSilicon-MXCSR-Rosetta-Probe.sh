#!/bin/bash
# DragonSilicon Alpha004 / Rosetta MXCSR diagnostic
# Does not change DragonSilicon files; executes only in a temporary directory.
set -euo pipefail
TMPDIR_PROBE=$(mktemp -d "${TMPDIR:-/tmp/}dragonsilicon-mxcsr.XXXXXX")
trap 'rm -rf "$TMPDIR_PROBE"' EXIT

cat > "$TMPDIR_PROBE/mxcsr_probe.c" <<'C'
#include <stdint.h>
#include <stdio.h>

static uint32_t read_csr(void) {
    uint32_t v = 0;
    __asm__ volatile("stmxcsr %0" : "=m"(v) :: "memory");
    return v;
}
static void write_csr(uint32_t v) {
    __asm__ volatile("ldmxcsr %0" :: "m"(v) : "memory");
}

int main(void) {
    const uint32_t original = read_csr();
    const uint32_t samples[] = {0x1f80, 0x0000, 0x9f80};
    printf("Initial MXCSR: 0x%04x\n", original);
    for (unsigned i = 0; i < sizeof(samples)/sizeof(samples[0]); ++i) {
        write_csr(samples[i]);
        uint32_t observed = read_csr();
        write_csr(original);
        printf("Requested 0x%04x -> Read 0x%04x : %s\n",
               samples[i], observed,
               samples[i] == observed ? "MATCH" : "DIFFERENT");
    }
    return 0;
}
C

echo "=== DragonSilicon Alpha004: standalone MXCSR probe ==="
echo "Mac native architecture: $(uname -m)"
echo "macOS: $(sw_vers -productVersion)"
if ! command -v clang >/dev/null 2>&1; then
    echo "clang is unavailable; install Apple Command Line Tools before retrying." >&2
    exit 2
fi
clang -arch x86_64 -O0 -Wall -Wextra "$TMPDIR_PROBE/mxcsr_probe.c" -o "$TMPDIR_PROBE/mxcsr_probe"
file "$TMPDIR_PROBE/mxcsr_probe"
mkdir -p "$HOME/DragonHub/TestReports"
OUTPUT="$HOME/DragonHub/TestReports/DragonSilicon-Alpha004-Rosetta-MXCSR-Probe.log"
arch -x86_64 "$TMPDIR_PROBE/mxcsr_probe" | tee "$OUTPUT"
echo "Log saved to $OUTPUT"
