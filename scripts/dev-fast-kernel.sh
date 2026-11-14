#!/usr/bin/env bash
# Rebuild the kernel without letting patches.py discard the source tree.
#
# scripts/unixnu/patches.py keys its work on a signature that includes every patch file's
# sha256. Editing a patch changes that signature, so the next build deletes .cache/xnu-work,
# clones it again, re-applies the whole series and regenerates the public headers -- even when
# no object file would change. Measured 2026-11-15: one patch edit cost ~260 s with 0 of 871
# objects recompiled.
#
# Fast loop: edit .cache/xnu-work directly, leave the patch file untouched, build here. The
# signature then still matches and nothing is re-cloned. Run scripts/dev-export-patch.sh
# afterwards to fold the edit back into the patch file.
#
# usage: scripts/dev-fast-kernel.sh [JOBS]
set -euo pipefail

DEVICE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
UNIXNU=$(python3 -c 'import sys,tomllib; print(tomllib.load(open(sys.argv[1],"rb"))["package"]["unixnu"])' "$DEVICE/board.toml")
case "$UNIXNU" in /*) ;; *) UNIXNU="$DEVICE/$UNIXNU" ;; esac
# board.toml names the checkout relative to the device repository; fall back to the
# workstation layout when that path is absent.
if [ ! -d "$UNIXNU" ]; then
	UNIXNU=$(cd "$DEVICE/../.." 2>/dev/null && pwd)/source/UniXNU
fi
[ -d "$UNIXNU" ] || { echo "cannot locate the UniXNU checkout; set package.unixnu in board.toml" >&2; exit 1; }
UNIXNU=$(cd "$UNIXNU" && pwd)
OUT="$UNIXNU/out/bitra/ios-16.5-20F66/bitra"
JOBS=${1:-6}

python3 - "$OUT" <<'PY'
import hashlib, json, sys
from pathlib import Path
stamp = Path(sys.argv[1]) / 'xnu-inputs.json'
if not stamp.is_file():
    sys.exit('no xnu-inputs.json; run the normal build once')
recorded = {p['path']: p['sha256'] for p in json.loads(stamp.read_text())['patches']}
changed = [p for p, digest in recorded.items()
           if not Path(p).is_file()
           or hashlib.sha256(Path(p).read_bytes()).hexdigest() != digest]
if changed:
    sys.exit('patch files changed since the last prepare:\n  '
             + '\n  '.join(changed)
             + '\nthe next build would re-clone; run the normal build once for that')
print('signature matches: no re-clone')
PY

start=$(date +%s)
( cd "$UNIXNU" && JOBS="$JOBS" ./unixnu kernel -D "$DEVICE" )
echo "elapsed: $(( $(date +%s) - start )) s"
