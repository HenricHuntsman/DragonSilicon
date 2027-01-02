#!/usr/bin/env bash
# Extract copies only, no mount, no elevated permissions, no image edits.
set -euo pipefail
if [[ $# != 2 ]]; then
  echo "Usage: bash $0 IMAGE_DIRECTORY EXISTING_OUTPUT_PARENT" >&2
  exit 2
fi
if [[ $EUID == 0 ]]; then
  echo "Run as an ordinary user in a disposable workspace, not root." >&2
  exit 2
fi
command -v fsck.erofs >/dev/null
command -v python3 >/dev/null
images=$(realpath -- "$1")
parent=$(realpath -- "$2")
[[ -d "$images" && -d "$parent" ]]
script_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
parts=(system_a system_b vendor_a product_a system_ext_a system_dlkm_a vendor_dlkm_a)
for part in "${parts[@]}"; do
  image="$images/$part.erofs"
  if [[ ! -f "$image" || -L "$image" ]]; then
    echo "Missing regular partition image: $image" >&2
    exit 1
  fi
done
out=$(mktemp -d "$parent/Moonstone-Architecture-XXXXXXXX")
printf 'Evidence directory: %s\n' "$out"
args=()
for part in "${parts[@]}"; do
  image="$images/$part.erofs"
  mkdir "$out/$part"
  echo "Extracting a copy of $part (original remains unchanged)"
  if ! fsck.erofs --extract="$out/$part" "$image" >"$out/$part.extract.log" 2>&1; then
    echo "Extraction failed; preserved diagnostic: $out/$part.extract.log" >&2
    exit 1
  fi
  args+=(--partition "$part=$out/$part")
done
rc=0
python3 "$script_dir/moonstone_inventory.py" "${args[@]}" > "$out/architecture-inventory.json" || rc=$?
python3 - "$out/architecture-inventory.json" <<'PY'
import json,sys
from pathlib import Path
r=json.loads(Path(sys.argv[1]).read_text())
print(json.dumps({k: r[k] for k in ("architecture_counts", "target_groups", "translation_candidates",
    "already_x86_64", "opaque_payloads", "missing_partitions", "filesystem_scan_complete",
    "all_payloads_inspected")}, indent=2))
PY
echo "Full inventory (keep private): $out/architecture-inventory.json"
exit "$rc"
