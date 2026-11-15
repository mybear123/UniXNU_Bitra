# Session handoff

Read this first after a context compaction. Everything here is measured, not assumed.

## Goal

Boot iOS 16.5 on realme GT Neo2 (bitra, SM8250-AC / Snapdragon 870) with UniXNU, then reach
userland. UniXNU-only; do not copy HakiOS results.

## Paths

| What | Where |
| --- | --- |
| UniXNU checkout | `~/unixnu-work/source/UniXNU` |
| Device repo | `~/unixnu-work/device/UniXNU-bitra` (same as `source/UniXNU-bitra`, a symlink) |
| Firmware checkout | `~/unixnu-work/source/uefi-bitra-latest` |
| Build output | `~/unixnu-work/source/UniXNU/out/bitra/ios-16.5-20F66/bitra` |
| Stock Android backup | `~/unixnu-work/backup/boot.img` (96 MiB, sha256 2ea16b22…) |
| iPhone IPSW | `~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw` |
| fastboot | `/mnt/c/AdbExecutable/fastboot.exe`, images staged in `/mnt/c/bitra-flash` |

Device serial `53184de4`. Phone boots to fastboot with the UniXNU image flashed.

## Build rules (learned the hard way)

| Rule | Reason |
| --- | --- |
| `JOBS=4` | `-j16` and `-j8` both froze the machine |
| **Never run git while building** | three crashes corrupted git objects and 100+ build recipes |
| `git add -A` before building | shortens the uncommitted window |
| push after every commit | local objects are recoverable from the remote |

### Fast rebuild loop

Editing `.cache/xnu-work` directly and building with `scripts/dev-fast-kernel.sh` takes
**50 s**. Editing a patch file makes `patches.py` see a new sha256 and it deletes
`.cache/xnu-work`, re-clones and re-applies the series: **260 s for zero recompiled objects**.

`scripts/dev-export-patch.sh` is **broken for multi-file patches** — it appends instead of
replacing, producing duplicate `--- a/` sections and a corrupt patch. Generate patches with
`diff -u` from `git show HEAD:<path>` instead.

### Recovering a crashed build

Symptom: `json.decoder.JSONDecodeError` in `archive-NN-*.log`, or
`patch does not apply` on a patch that was fine.

1. `find out/bitra/…/tree/build/xnu/ios-obj -name '*.json' -size 0 -delete`
2. `find … -name '*.tmp' -delete`
3. Delete `…/ios-obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/startup.o.json` to force the
   bootstrap pass (it regenerates the compile records the archive builders read), **or**
   delete `out/bitra/ios-16.5-20F66/bitra/xnu-inputs.json` for a clean re-prepare.

Deleting the recipes alone is worse: the archive stage runs *before* the XNU build and fails.

## What works

| Layer | Status | Evidence |
| --- | --- | --- |
| UEFI (Mu-Silicium v4.1-30), menu, payload volume | OK | menu lists `iOS 16.5` |
| DarwinBoot handoff | OK | `DARWINBOOT: ARM64 va=… pa=… args=… entry=… owned=…`, green bar |
| **Framebuffer console** | OK | `kprintf initialized`, paced and readable |
| prelink | OK | 55,603,200-byte kernel.macho, 30 components, 65319 bindings |
| Kernel runs deep | OK | pmap, zones, OSLog, Scheduler, BANK, FIPS POST all pass |

## Boot arguments

```
-v serial=3 debug=0x14e -enable_kprintf_spam amfi_get_out_of_my_way=1
```

`-enable_kprintf_spam` is **required** on a DEVELOPMENT build: `disable_kprintf_output` stays
true otherwise and `kprintf()` returns immediately. Measured as `D0K1` with everything else
correct — the backend, the routing and the transmit gate were all fine and no character was
ever produced.

## Console implementation

Patch `patches/xnu/console-framebuffer.patch` touches three files:

| File | Change |
| --- | --- |
| `pexpert/pexpert/arm/protos.h` | add `SERIAL_FBCON=0x20` |
| `pexpert/arm/pe_serial.c` | framebuffer backend, forced routing, pacing, panic freeze |
| `osfmk/kdp/kdp_udp.c` | skip serial KDP when no real UART is registered |

Reached through `PE_kputc -> serial_putc_crlf -> uart_putc` and through
`console_write -> cons_ops[SERIAL_CONS_OPS]`, so one mapping serves both paths. The console is
routed directly (`serial_console_enabled = TRUE; cons_ops_index = SERIAL_CONS_OPS;`) because a
board with no UART has no other console and `switch_to_serial_console()` only acts when that
flag is already set.

Pacing: one spin site, `fbcon_line_spin = 4000` nops per character, `fbcon-spin=<n>` and
`fbcon-slow=0` to tune. Panic clears the screen, draws from the top and freezes when full, so
the reason stays readable.

## Fixes already applied

| Problem | Fix |
| --- | --- |
| 25 MiB hole at `0x80B00000..0x82400000` handed a kernel buffer at `0x81350000`, unmapped write stopped the board | `QTEE` reserved region in `MemoryMapLib.c` |
| `xbl_aop_region@80700000` undeclared | `XBL AOP` reserved region |
| `PE_create_console` wrote Raspberry Pi address `0x3c0fc000` | `CONFIG_XNU_DT_PANIC_REGION=y` |
| boot stalled at `Initializing serial KDP` | `serial_console_enabled_device()` gate |
| prelink refused on inline Libm constants | `scripts/prelink-libm-pools.py`, 1228-byte pool at `+0x1054..+0x1520` |

## Current blocker

Panic `failed to get mix-n-match policy`. It comes from the prelinked AppleImage4, which reads
`/chosen/manifest-properties`. `amfi_get_out_of_my_way=1` does not help: the failure is in the
image validator, before AMFI.

Same gap, same fix as `docs/devices/nx769j-xwsjjctz.md` in the UniXNU checkout:

> /chosen/mix-n-match-prevention-status and its related u32 properties,
> /chosen/boot-manifest-hash and /chosen/manifest-properties/BNCH.

`board.toml` now supplies all three under `[adt.chosen]` and
`[adt.chosen.manifest-properties]`. `scripts/unixnu/devicetree.py` was changed so
`manifest-properties` is configurable instead of always empty.

**`unixnu local changes` — the devicetree.py edit lives in the UniXNU checkout, not in the
device repo, and is lost on a fresh clone.** Re-apply if missing: `chosen_children` built from
`chosen_child_names`, and `manifest-properties` inserted only when absent.

## Next steps

1. Flash the current build and confirm whether the panic is gone or changed.
2. If gone: continue to bring-up stage 6 (storage). Storage needs `ShengUfs` with the
   SM8250 fork `FFT-infra/NativeUfs-alioth`, plus `native-ufs-stream=0xe0` and
   `native-ufs-stream2=0x4e0`. See `docs/UFS_VS_UEFI.md`.
3. `CONFIG_XNU_NATIVE_RAM_BLOCK=y` is currently **off**: enabling it alone fails to link
   (`IOBlockStorageDevice`, `_native_ufs_store_*`, `_ml_static_mfree_prepare`). It needs the
   storage ABI bindings and ShengUfs, exactly as alioth does it.
4. `early_security_init` is still skipped by the OS profile ("not measured for this
   kernelcache"). That is the real fix for AMFI/Image4, not the bypass.
5. AMFI's `No PMGR?` panic is worked around with `[adt.defaults.u32] vmm-present = 1`, not by
   removing prelink roots (the dependency closure pulls AMFI back in). Read
   `docs/AMFI_PMGR.md` before touching either: it has the mechanism, the evidence trail, the
   full list of what `vmm-present` costs, and the deferred `ShengPlatformPower` route.

## Component reality

`components.toml` has 28 components and **none lists `ios-16.5-20F66`**; all target iPadOS 17.7
or 27.0. `ArmCpu` and `ArmDTPlatform` compile and run anyway. `GopFramebuffer` does not
(`OSValueObject` `unused1` field), so the framebuffer console here is our own patch.

`GIC` mapping failure (`pe_arm_map_interrupt_controller: failed to find the
interrupt-controller`) is expected: the prexpert lookup wants a `"master"` property that a
standard `arm,gic-v3` node does not carry, and SM8550's own DTSI is written the same way.
`ArmCpu` maps the distributor and redistributors itself.
