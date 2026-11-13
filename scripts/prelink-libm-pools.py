#!/usr/bin/env python3
"""bitra's prelink entry point.

The iOS 16.5 kernelcache (20F66, sha256 e6fa7559...) carries one inline double
constant block in com.apple.kec.Libm __TEXT_EXEC that the catalogue in
kits/XnuPrelink/emit_prelink.py does not describe. Without an entry the inventory
decodes that block as instructions and stops on the first PC-relative word:

  ValueError: External PC-relative encoding at 0xfffffff005b8e1cc; ...

The block is bounded exactly the way the shared entries are: preceded by the RET
at +0x1050 and followed by the function prologue at +0x1520:

  +0x1050  c0035fd6  ret
  +0x1054  ...       pool, 0x4cc bytes
  +0x1520  fd7bbfa9  stp x29, x30, [sp, #-0x10]!

Twelve words inside it decode as PC-relative instructions without the entry:
+0x11cc +0x11dc +0x11ec +0x11fc +0x129c +0x12ac +0x12bc
+0x1490 +0x14a0 +0x14d4 +0x14dc +0x14ec

Only the catalogue is extended; the emitter's behaviour is unchanged. Invoked as
`python3 <tree>/profiles/os/ios-16.5-20F66/emit_prelink.py`, where that profile
path is a symlink to this repository, so the shared emitter lives in the tree
that encloses the link rather than the directory that resolves it.
"""
import hashlib
import importlib.util
import os
from pathlib import Path
import sys

POOLS = (
    # prefix, size, sha256 -- measured on the kernelcache pinned by
    # [kernel.prelink] kernelcache_sha256 in this profile.
    ('0000807f0000004100008040db0f493f', 1228,
     '73df5b757c53532583e3686b7d93df11ec1f5dd8c201d05502654a7812cc385f'),
)


def load_emitter():
    """Import the shared emitter that sits beside this kit in the build tree."""
    # This file is placed at <tree>/kits/bitra/emit_prelink.py, so XnuPrelink is a sibling
    # two directories up. sys.path[0] is not used: the caller runs it by path from cwd=<tree>.
    invoked = Path(os.path.abspath(__file__))
    for base in invoked.parents:
        candidate = base / 'kits/XnuPrelink/emit_prelink.py'
        if candidate.is_file():
            # The shared emitter imports its siblings by bare name.
            if str(candidate.parent) not in sys.path:
                sys.path.insert(0, str(candidate.parent))
            spec = importlib.util.spec_from_file_location('emit_prelink_shared', candidate)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module
    raise SystemExit(f'kits/XnuPrelink/emit_prelink.py not found above {invoked}')


def main():
    shared = load_emitter()
    shared.MATH_LITERAL_POOLS = tuple(shared.MATH_LITERAL_POOLS) + POOLS
    sys.modules['emit_prelink'] = shared
    shared.main()


if __name__ == '__main__':
    main()
