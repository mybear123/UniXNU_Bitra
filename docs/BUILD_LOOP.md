# Fast rebuild loop

## Why a patch edit costs four minutes

`scripts/unixnu/patches.py` keys its prepared tree on a signature that includes the XNU
revision and **every patch file's SHA-256**:

```python
signature = {'source': ..., 'commit': revision,
             'patches': [{'path': ..., 'sha256': ...} for path in selected]}
if previous != signature or not (work / '.git').is_dir():
    shutil.rmtree(work)
    run(['git', 'clone', '--quiet', '--shared', '--no-checkout', module.path, work])
    for path in selected:
        git(work, 'apply', str(path))
```

Editing a patch changes that signature, so the next build deletes `.cache/xnu-work`, clones it
again, re-applies the whole series and regenerates the public headers.

Measured 2026-11-15: a patch edit cost ~260 s while **0 of 871 object files were recompiled**.
The compiler was never the bottleneck; the re-prepare was.

## The loop

```sh
# 1. edit the source tree directly, do NOT touch patches/xnu/*.patch
$EDITOR out/bitra/ios-16.5-20F66/bitra/tree/.cache/xnu-work/pexpert/arm/pe_serial.c

# 2. build: the signature still matches, so nothing is re-cloned
scripts/dev-fast-kernel.sh          # JOBS=6

# 3. once the change works, fold it back into the patch
scripts/dev-export-patch.sh console-framebuffer.patch \
    pexpert/arm/pe_serial.c pexpert/pexpert/arm/protos.h
```

`dev-fast-kernel.sh` refuses to build when a patch file changed, because that build *will*
re-clone and the direct edits would be discarded. That check is the point of the script: it
turns a silent four-minute surprise into an immediate message.

`dev-export-patch.sh` diffs the working tree against the clone's HEAD and rewrites the patch,
keeping the commit message header that precedes the first `diff --git` line.

## Concurrency

`JOBS=6` on this 16-core / 15 GiB machine. `-j16` and `-j8` have both ended in a machine
stall; `-j4` is stable but the archive stage is noticeably slower.
