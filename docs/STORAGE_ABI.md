# Storage ABI: what is measured, what is missing

State as of 2026-11-15. The boot stops at `Failed to mount root device`
(`IOKitBSDInit.cpp`), which is the expected end for a payload with no root volume. This file
records what was measured toward fixing that, and precisely which official inputs are absent,
so the next session does not repeat the investigation.

## The blocker, measured

```
Failed to mount root device  @ IOKitBSDInit.cpp
```

UniXNU records the same stop on several boards as the expected no-root end
(`docs/devices/marble-milacy.md:115`, `fuxi-chipppppppps.md:567`). It is not a defect in the
kernel we built.

## What a storage component needs

`porting/ufs` in the UniXNU docs requires: the `ShengUfs` component, `CONFIG_XNU_NATIVE_UFS=y`,
`native-ufs-root=1`, the `[userdata]` geometry (already present in `board.toml`) and
**storage ABI bindings**.

`NativeUfs.cpp:1551` is `class NativeUfsBlock : public IOBlockStorageDevice`. That parent class
is not part of XNU: it ships inside the prelinked `com.apple.iokit.IOStorageFamily` kext, so
the subclass needs the parent's vtable, metaclass, constructors and destructors as absolute
symbols. Linking Apple's published sources instead registers a second class with the same name,
and the machine panics at kext start:

```
OSMetaClass: Kext com.apple.iokit.IOStorageFamily class IOBlockStorageDevice
is a duplicate; kext __kernel__ already has a class by that name.
```

## Measured, and verified twice

`com.apple.iokit.IOStorageFamily` in the 20F66 cache
(`sha256 e6fa7559…`, the `kernelcache_sha256` this profile pins):

| Item | Value |
| --- | --- |
| `__TEXT_EXEC` | va `0xfffffff0055df000`, 83976 bytes, sha256 `d3c81655…` |
| `__DATA_CONST` | va `0xfffffff006c72c80`, 23584 bytes, sha256 `25ef9bfa…` |
| class size (`DW_AT_byte_size`) | **0x90** |
| vtable slots | **190**, of which **14** are `___cxa_pure_virtual` |
| vtable (unslid) | `0xfffffff006c73f50`, address point `0xfffffff006c73f60` |
| metaclass / pointer | `0xfffffff007a051d0` / `0xfffffff006c73f40` |
| protected constructor | `0xfffffff0055e1d98` |
| base destructor | `0xfffffff0055e1db8` |
| collection slide | `-0x1000000` (the profile's `[kernel.prelink] slide`) |

Both segment hashes were re-read from our own cache and matched the pin, and the measurement
was reproduced here with `scripts/scan-prelink-storage.py`; the two runs agree field for field
apart from the `measured_from` label. `scripts/prelink-storage-bindings.json` holds the result.

`scripts/build-storage-bindings.py` turns that pin into 18 absolute bindings, and it rejects a
mismatch (it re-checks the slot count, the pure-virtual count, the destructor ordering and that
each emitted alias is `A` in the archive). Verified run:

```
PASS: libStorageBindings.a -> 18 absolute bindings over 14 kext-owned slots
```

**Ordering trap:** `xcrun` must resolve to the UniXNU Linux shim and the Mach-O `ar`/`nm` from
`/opt/unixnu-linux/CommandLineTools/usr/bin`. With GNU `ar`/`nm` on `PATH` the assembly still
builds but `nm` cannot read the object, every alias looks missing, and the builder fails with
`these aliases are not absolute in the archive`.

## Why it is not wired in yet

`components.toml` declares:

```toml
id = "ShengUfs"
dependencies = ["VirtioMmioBlock", "VerifiedRoot"]
```

`build-arm-driver.py:98` compiles `NativeUfs` with `-DNATIVE_VERIFIED_BLOCK=1`
unconditionally, so the driver references the verified-root bundle:
`_vr_open`, `_vr_verify_block`, `_vr_xnu_crypto`, `_verified_root_key`,
`_verified_root_policies`, `_verified_root_policy_count`. Those come from
`kits/VerifiedRoot` through `scripts/build-verified-root-probe.py`, which requires inputs we do
not have:

- `build/verified-root-os/verification.json` — a policy record for a **signed** volume
- `.cache/firmware/target-volumes/044-76034-038.dmg` — the target volume from the IPSW

`build-xnu-4k-baseline.sh:772` fails exactly there (`test -f "$VERIFIED_ROOT_ARCHIVE" failed`).
It also wants `_boot_progress_poll`, which UniXNU's `build-boot-progress.py` and
`package/BootProgress.c` provide and this repository does not carry.

The community port that solved this (`UniXNU-NX769J`) did so by measuring the same bindings —
its pin names the same kernelcache sha256 `e6fa7559…` — and by keeping the verified-root and
Data chains **off** (`docs/devices/marble-milacy.md:209`: "The verified-root and Data chains
stay off.").

## The official alternative, and where it stops

UniXNU's official storage tooling is a three-step chain, and it does not cover `ShengUfs`:

1. `scripts/prepare-storage-headers.py` — **works here**, runs automatically on every kernel
   build (`logs/storage-headers.log`: 19 headers at `e45fbe30…`). It states plainly that it
   "does not qualify a binary family ABI".
2. `scripts/audit-storage-interface.py` — the qualification step. Hard-coded to the iPadOS
   candidate `build/xnu-prelink/native-apfs-load-positive.macho` with
   `original_sha256 f18b4df8…`, and needs `build/image4-ignition/aes-interface-audit.json`.
   Neither exists here.
3. `scripts/build-virtio-mmio-bindings.py --component {VirtioMmioBlock|RamBlock}` — the
   official binding generator. It covers only the two components XNU ships; `NativeUfs` is not
   in its `choices`, which is why a board-side binding script is required for UFS.

A `dwarfdump` shim for step 2 was written and works
(`scripts/linux/dwarfdump` -> `llvm-dwarfdump`, yielding `DW_AT_byte_size (0x90)`), but steps
2 and 3 remain blocked on the missing candidate and AES audit, so the chain cannot run
end-to-end yet.

## Next step, in order

1. Produce `build/verified-root-os/verification.json` and the target-volume DMG
   (`scripts/extract-target-volume.py`), then `scripts/build-verified-root-probe.py`.
2. Re-select `component:ShengUfs` and `CONFIG_XNU_NATIVE_UFS=y`, add `native-ufs-root=1`,
   and put `build-storage-bindings.py` before it in `[kernel] archives`.
3. `scripts/build-storage-stubs.py` supplies the weak `_boot_progress_poll` reference; drop it
   if a real `build-boot-progress.py` is added.
4. Only then does `IOKitBSDInit` get an `IOMedia` to mount.

Everything in steps 1-3 is already in this repository; only the signed-volume inputs are
external.
