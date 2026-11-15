#!/usr/bin/env python3
"""Provide the weak hook ShengUfs references when it is built without NATIVE_UFS_SOURCE_API.

`NativeUfs.cpp` declares `boot_progress_poll` as a weak function and calls it through
`if (boot_progress_poll) boot_progress_poll ();`. Its own comment says the source runtime
archive carries a weak no-op definition, because a weak *reference* in this link becomes an
unresolved symbol instead (`"_boot_progress_poll", referenced from: ... ufsReadWindow ...`).

UniXNU's own boot-progress archive (`build/boot-progress/libBootProgress.a`, built by a
device-side `scripts/build-boot-progress.py` plus `package/BootProgress.c`) is not part of
this repository, and `XNU_BOOT_PROGRESS` stays 0 here, so nothing draws a progress page.
This archive supplies exactly the missing symbol and nothing else: the kernel never calls it
unless that switch is on, and the definition returns immediately.

Wire it with `CONFIG_XNU_EXTRA_LD_ARCHIVES` (build-xnu-4k-baseline.sh appends that to
KERNEL_EXTRA_ARCHIVES) and build it from `[kernel] archives`.
"""
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / 'build/storage-stubs'

SOURCE = """\
    .text
    .p2align 2
    .globl _boot_progress_poll
    .weak_definition _boot_progress_poll
_boot_progress_poll:
    ret
"""


def run(command):
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    if result.returncode:
        raise SystemExit('build-storage-stubs: %s failed:\n%s'
                         % (' '.join(command), (result.stdout or '')[-2000:]))
    return result.stdout


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    source = OUT / 'boot-progress-stub.S'
    source.write_text(SOURCE)
    obj = OUT / 'boot-progress-stub.o'
    # Same toolchain the kernel link uses: the Linux shims resolve xcrun, and the Mach-O
    # assembler/archiver come from the UniXNU command line tools.
    run(['xcrun', 'clang', '-target', 'arm64-apple-ios17.0', '-Werror',
         '-Wno-incompatible-sysroot', '-c', str(source), '-o', str(obj)])
    archive = OUT / 'libStorageStubs.a'
    archive.unlink(missing_ok=True)
    run(['xcrun', 'ar', 'rcs', str(archive), str(obj)])
    listing = run(['xcrun', 'nm', '-g', str(archive)])
    if '_boot_progress_poll' not in listing:
        raise SystemExit('build-storage-stubs: the archive does not define _boot_progress_poll')
    print('PASS: %s supplies _boot_progress_poll' % archive)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
