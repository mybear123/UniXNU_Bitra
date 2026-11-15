# Session handoff

Read this first after a context compaction. Everything here is measured, not assumed.

## 压缩后必读顺序

1. **`docs/PRINCIPLES.md`** — 用户定的原则、方法论、流程。**这是最高优先级。**
2. **`docs/ALIOTH-PIVOT.md`** — 转向 alioth UFS 的完整记录、当前状态、已查清的事实。
3. 本文件 — 路径、构建规则、早期已验证的部分。

## 当前分支

实验在 `ufs-alioth` 分支上（`40cea7a`）。`main` 停在 `80c1fb9`（UFS 用上游 ShengUfs，
能启动到 launchd 后 exit）。本地另有 `clean-3ba0ccd`、`probe-work` 两个分支，都已是
`main` 的祖先，不是独立线。

**接手时工作树不干净**：`local-drivers/ShengUfs/SmmuTakeover.h` 与
`local-drivers/ShengUfs/LOCAL_CHANGES.md` 有未提交改动（refs 计数规则），未构建、未刷机。

## 两个分支之间什么能拿、什么不能拿

用户的要求：**公共模块可以从 `main` 基线拿，正在攻关的模块不可以。**

### 不可以从 `main` 拿（攻关中）

| 模块 | 为什么 |
| --- | --- |
| `local-drivers/ShengUfs/` 整个驱动 | `main` 里是 **SM8550 的 `UniXNU/ShengUfs@99d8bcd`**，只能加 `native-ufs-stream` 参数绕过硬编码的 `0x60`。底座错误，正是要换掉的东西。`ufs-alioth` 用 `FFT-infra/NativeUfs-alioth@355d174c`，两者 `NativeUfs.cpp` 差 1608 行，**不可合并** |
| `SmmuTakeover.h` | `main` 是 SM8550 的 stream 接管逻辑，`ufs-alioth` 是 fork 的 242 行改动。SMMU 是当前卡点，任何一方的版本都不能当基线 |
| `feeds.toml` 的 `ShengUfs` 段 | `main` 没有这一段（走 `components.toml` 的 pin）；`ufs-alioth` 指向 `NativeUfs-alioth@355d174c` |
| `board.toml` 的 `native-ufs-stream2=0x4e0` | 抄自 alioth 的 `board.toml:474-475`，**bitra 上零实测**。先跑 `native-ufs-probe=7`（`NativeUfs::inspectSmmu`，只读）取基线 |
| `scripts/prelink-storage-bindings.json` 的 `io_media_metaclass` | 为 fork 的 `IOMedia` cast 新测的地址，`main` 没有 |
| `WholeUserdataDisk.h` / `WholeUserdataRoot.h` / `DpuWindow.h` / `NativeUfsBsdRoot*` | fork 独有，`main` 没有对应实现 |

### 必须从 `main` 拿回来（不是攻关项）

`dc2cdbf` 在切 fork 时**误删**了 4 个配置项。`main` 有，alioth 的官方 defconfig
（`reference/UniXNU-alioth/configs/alioth_defconfig`）也有：

```
CONFIG_XNU_OWNER_BOOT_MANIFEST=y
CONFIG_XNU_OWNER_ROOT_VOLUME_UUID="97A3EB1A-5218-4936-BC85-9574EC2C8CC9"
CONFIG_XNU_OWNER_DATA_MOUNT=y
CONFIG_XNU_OWNER_DATA_VOLUME_UUID="6DCCF70A-6FD6-403E-ACED-95313CD7CBB8"
```

alioth 还有 `CONFIG_XNU_NATIVE_RAM_BLOCK=y` 和 `CONFIG_XNU_VERIFIED_ROOT_PROBE=y`，我们两个都关着
（前者要 storage ABI 绑定，后者见 `ALIOTH-PIVOT.md`）。**恢复这 4 项之前先确认它们与当前
`native-ufs-root=1` 的 SHNGROOT 路线不冲突。**

### 可以从 `main` 拿

- `patches/xnu/`：`console-framebuffer.patch`、`offline-owner-boot-manifest.patch` 等。
  例外：`owner-systemos-mount.patch` 在 `ufs-alioth` 里被改过（manifest UUID 从
  配置项硬编码成 `04769D26-...`，panic 信息简化），不要回退成 `main` 版
- ADT：`boot-manifest-hash`、`system-volume-auth-blob`、`mix-n-match-prevention-status`
- `dts/bitra.dts`、UEFI 固件（`uefi-bitra-latest`）
- `scripts/` 中与存储绑定无关的部分（`measure-io-media-metaclass.py` 除外，那是 `ufs-alioth` 新增）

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
| AMFI accepts launchd and dyld | OK | no `unsuitable CT policy`, exec proceeds to `check_np` |
| **UFS root mount** | OK | `NativeUfs: published OS`, `BSD root: disk3s1`, `apfs: mountroot called!` |
| launchd exec | OK | `load_init_program: attempting to load /sbin/launchd` runs |
| dyld shared region | **blocked** | `check_np(...) vm_shared_region_start_address() failed` |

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

## Current state (2026-11-15 20:20, flashed boot-trustcache3.img, sha256 eefde20a…)

Storage, root mount and AMFI all pass. The stop is dyld's shared region, with no panic.

Measured, in boot order:

```
NativeUfs: SystemOS volume 556915A0-5005-4DE5-B3E4-6B489DBB4C1A ready
NativeUfs: published OS
Got boot device = IOService:/NativeUfs/NativeUfsBlock/IOBlockStorageDriver/Native OS Media/
  IOGUIDPartitionScheme/Untitled 101/AppleAPFSContainerScheme/AppleAPFSMedia/
  AppleAPFSContainer/Sydney20F66.D22D2210S01
BSD root: disk3s1, major 1, minor 6
apfs_vfsop_mountroot:2740: apfs: mountroot called!
handle_mount:765: disk3s1 vol-uuid: 97A3EB1A-5218-4936-BC85-9574EC2CC9
load_init_program: attempting to load /sbin/launchd
shared_region: ... [(launchd)] check_np(0x16f8cbbb0) vm_shared_region_start_address() failed
```

AMFI accepts `/sbin/launchd` and `/usr/lib/dyld`: the `trust_cache = "device:bitra-trust.bundle"`
key in `[payload]` is documentation only, nothing reads it — the bundle reaches the image solely
through `--trust-cache FILE` (`scripts/unixnu/payload.py:122-129`). Built without the flag,
`payload.json` records `trust_cache_sha256: None` and the boot panics at
`AMFI: '/sbin/launchd': unsuitable CT policy 0 for this platform/device`.

The shared cache lives in the SystemOS cryptex, so `/System/Cryptexes/OS` must be mounted before
launchd starts. Same situation, same fix as `sirius-huajifruit`:

> Building the ARM64 series' owner SystemOS mount (OWNER_CACHE_MOUNT, OWNER_CACHE_STARTUP,
> OWNER_UNION_SYSTEMOS, with BRINGUP_OWNER_CACHE as the uke port has it) and answering its two
> block hooks from the board's own block driver (sirius-allow-unverified=1) mounts the cryptex as
> a union over / before launchd starts; dyld then opens the cache.

Two further gaps this boot exposed, both independent of the shared region:

- `Failed to open swap file 30` / `vm_swap_create_file failed @ 18 secs` — no swap device.
- `apfs_find_named_root_snapshot_xid:1925: disk3s1 failed to retrieve default root snapshot xid:
  No such file or directory (2)` and `failed to find named root snapshot: Need authenticator (81)`,
  with `apfs_extract_root_hash_arm:12124: could not retrieve system-volume-auth-blob from device
  tree`. The volume mounts anyway (`handle_mount:765`, `nx_volume_group_update:7903`), so this is
  the sealed-snapshot path, not the mount.

Also off and needed later: `CONFIG_XNU_NATIVE_CS_HASH_CACHE` (default 0). Per the sirius record,
registering the cache's code signature returns 85 (EBADEXEC) on a 4 KiB kernel until that switch
is on, because iPadOS signs code in 16 KiB pages.

## Superseded blocker (kept for the mechanism)

`failed to get mix-n-match policy` from the prelinked AppleImage4, which reads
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
