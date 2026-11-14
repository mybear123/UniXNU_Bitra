#!/usr/bin/env bash
# Fold edits made in .cache/xnu-work back into a patch file listed in patches/xnu/series.
#
# usage: scripts/dev-export-patch.sh <patch-name> <path-relative-to-xnu-work> [more paths...]
#   scripts/dev-export-patch.sh console-framebuffer.patch pexpert/arm/pe_serial.c \
#                                                    pexpert/pexpert/arm/protos.h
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
WORK="$UNIXNU/out/bitra/ios-16.5-20F66/bitra/tree/.cache/xnu-work"

patch_name=${1:?patch file name}
shift
[ $# -gt 0 ] || { echo 'give at least one path relative to xnu-work' >&2; exit 1; }

out=$(mktemp)
trap 'rm -f "$out"' EXIT
for rel in "$@"; do
	diff -u <(git -C "$WORK" show "HEAD:$rel") "$WORK/$rel" \
		| sed "1s|.*|--- a/$rel|; 2s|.*|+++ b/$rel|" >> "$out" || true
done

[ -s "$out" ] || { echo 'no differences; nothing to export' >&2; exit 1; }

target="$DEVICE/patches/xnu/$patch_name"
{ sed -n '1,/^diff --git/p' "$target" | sed '$d'; cat "$out"; } > "$target.new"
mv "$target.new" "$target"
echo "wrote $target"
# The tree still holds the edit, so --check failing is the expected result here; it applying
# cleanly would mean the patch does not describe the current tree.
if git -C "$WORK" apply --check "$target" >/dev/null 2>&1; then
	echo 'warning: the patch applies to the current tree, which already holds the edit'
else
	echo 'patch updated; the tree already contains this edit'
fi
