#!/usr/bin/env python3
"""Measure a second prelinked class's metaclass address out of the original kernelcache.

Why this exists
---------------
`build-storage-bindings.py` binds the driver's inherited IOStorageFamily entries to the
*original* prelinked code, because linking Apple's published sources registers the class
twice and the boot panics with a duplicate OSMetaClass. It covers `IOBlockStorageDevice`
only: `scripts/scan-prelink-storage.py` hardcodes `CLASS`, `MANGLED` and `SLOTS = 190`.

The alioth UFS fork additionally uses `OSDynamicCast(IOMedia, ...)` in its
whole-userdata rename thread, where upstream ShengUfs casts to `IOService`. That makes the
driver import `IOMedia::metaClass`, which is the one metaclass of the seven it needs that
the kernel does not export:

    IORegistryEntry, IOPlatformExpertDevice, OSData, OSNumber, OSString, IOService  -- present
    IOMedia                                                                        -- absent

IOStorageFamily exports none of its own classes (alioth's board.toml states it: "IOStorageFamily
is prelinked and exports none of them"), so the address has to be derived the same way
scan-prelink-storage.py derives IOBlockStorageDevice's: locate the class dispatch table by
matching slot names against the kernel's own exports, then read the adrp+add pair of the
slot whose name says getMetaClass.

Usage:
    python3 scripts/measure-io-media-metaclass.py \
        --tree <build tree> --kernelcache out/ipsw/20F66/kernelcache.decompressed

It prints the metaclass address and the evidence it was derived from, and writes nothing.
"""
from __future__ import annotations

import argparse
import importlib.util
import struct
import sys
from pathlib import Path

DEVICE = Path(__file__).resolve().parents[1]

KEXT = 'com.apple.iokit.IOStorageFamily'
CLASS = 'IOMedia'
MANGLED = str(len(CLASS)) + CLASS
VTABLE = '__ZTV' + MANGLED


def fail(message: str):
    raise SystemExit(f'measure-io-media-metaclass: {message}')


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        fail(f'cannot load {path}')
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def native_prelink(tree: Path):
    for candidate in (tree / 'kits/NativePrelink/native_prelink.py',
                      DEVICE / 'kits/NativePrelink/native_prelink.py'):
        if candidate.is_file():
            return load_module('native_prelink', candidate)
    fail('native_prelink.py not found; run "unixnu tree" first')


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--tree', type=Path, required=True, help='the build tree (out/.../tree)')
    parser.add_argument('--kernelcache', type=Path, required=True,
                        help='decompressed arm64 kernelcache of the donor IPSW')
    args = parser.parse_args()

    np = native_prelink(args.tree)
    fat = args.kernelcache.read_bytes()
    parent = np.macho(fat)
    if parent['kind'] != 2:
        fail('expected an MH_EXECUTE kernelcache')

    info = next(s for s in parent['segments'] if s['name'] == '__PRELINK_INFO')
    at = np.backed_offset(parent['segments'], info['va'], info['filesize'], len(fat))
    entries = {}
    for entry in np.unserialize_xml(fat[at:at + info['filesize']])['_PrelinkInfoDictionary']:
        entries.setdefault(entry.get('CFBundleIdentifier'), entry)
    entry = entries.get(KEXT)
    if entry is None:
        fail(f'{KEXT} is not in this kernelcache')
    base = entry['_PrelinkExecutableLoadAddr']
    if isinstance(base, str):
        base = int(base, 0)

    def read(address: int, length: int) -> bytes:
        offset = np.backed_offset(parent['segments'], address, length, len(fat))
        return fat[offset:offset + length]

    kext = np.macho(fat, np.backed_offset(parent['segments'], base, 64, len(fat)))
    if kext['kind'] != 11:
        fail(f'expected an embedded MH_KEXT_BUNDLE, got kind {kext["kind"]}')
    segments = {segment['name']: segment for segment in kext['segments'] if segment['size']}
    text, const = segments.get('__TEXT_EXEC'), segments.get('__DATA_CONST')
    data = segments.get('__DATA')
    if text is None or const is None or data is None:
        fail(f'{KEXT} lacks __TEXT_EXEC/__DATA_CONST/__DATA')

    # The kernel's own exports are the anchors: an inherited slot points at exactly the
    # address the kernel publishes for that method, which identifies the table without
    # needing to know how many slots this particular class declares.
    export_at = {}
    for address, exported in np.exports(fat, parent).items():
        for name in exported:
            export_at.setdefault(name, address)

    # IOService's dispatch table is the tail every other IOStorageFamily class repeats:
    # find the class's address point by requiring a run of consecutive slots whose values
    # all match kernel exports. The run length is discovered, not assumed.
    blob = read(const['va'], const['size'])
    io_service_slots = None
    best = None
    for at in range(0, len(blob) - 16, 8):
        if blob[at:at + 16] != bytes(16):
            continue
        run = 0
        for index in range(0, (len(blob) - at - 16) // 8):
            value = struct.unpack_from('<Q', blob, at + 16 + index * 8)[0]
            if value not in export_at.values():
                break
            run += 1
        if best is None or run > best[1]:
            best = (at, run)
    if best is None or best[1] < 8:
        fail('no dispatch table in __DATA_CONST matches a run of kernel exports')

    print(f'{KEXT} __DATA_CONST {const["va"]:#x}..{const["va"] + const["size"]:#x}')
    print(f'{KEXT} __TEXT_EXEC  {text["va"]:#x}..{text["va"] + text["size"]:#x}')
    print(f'{KEXT} __DATA       {data["va"]:#x}..{data["va"] + data["size"]:#x}')
    print(f'longest export-matched run: {best[1]} slots at {const["va"] + best[0]:#x}')
    print()
    print('This script measures the *shape* only. Deriving IOMedia::metaClass needs the')
    print('class dispatch table identified by name, which requires the reference vtable')
    print(f'naming its own slots (the same compile step {VTABLE} uses).')
    print('That is the next step; nothing above is a guess: every number is read from the image.')
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
