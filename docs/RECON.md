# RECON — reference projects and bitra hardware evidence

All facts below were read from the sources in `SOURCES.md`. Anything marked **INFERRED** was not
measured on a bitra device.

## 1. UniXNU architecture (upstream `7d85ede8`)

- Device = separate repository consuming a shared `UniXNU` checkout via `./unixnu` CLI.
- Resolution layers, in order: `profiles/arch/<arch>/profile.toml` → SoC repository `soc.toml` →
  `profiles/os/<os_profile>/profile.toml` → device `board.toml`. Tables merge by key; **ordinary
  arrays replace the inherited array**.
- Format 2 output path: `out/<device>/<os_profile>/<config>/`.
- Component catalog: `components.toml` (schema 1) pins each component's git URL + revision.
- OS profiles shipped upstream: `ipados-17.7.11-21H461`, `ipados-26.5.2-23F84`,
  `ipados-27.0.1-24A446`, `macos-27.3-26C5035r`. **No iOS 16 profile.**
- Requirement gate: `board.example` must be removed before `build`/`bootimg` will run, and
  `scripts/porting-record.py check --device <dir>` must pass before publication.

## 2. iOS 16.5 support path

- `Pistachio-Project/UniXNU-apollo` carries `os-profiles/ios-16.5-20F66/` (format-1 style copy,
  linked into `UniXNU/profiles/os/` by `scripts/install-os-profile.sh`).
- Profile facts: `xnu 8796.121.2` (`xnu-8796.121.2`, commit `c54f35ca…`), `darwin 22.5.0`,
  `driverkit_tag xnu-8796.121.2`, `trustcache_tag xnu-8796.101.5`.
- IPSW identity in the profile: `iPhone10,3`, `16.5`, `20F66`, `d22ap`, `chip_id 32789`, `board_id 6` —
  matches the local archive byte for byte (see `PHASE0_REPORT.md`).
- `kernel.prelink`: kernel path
  `build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/mach.development.bcm2837.unstripped`,
  `kernelcache_sha256 e6fa7559…`, `slide -0x1000000`, `early_security_init` **unmeasured**
  (emit_prelink skips the hook).
- `devices.toml` shows two boards on `ios-16.5-20F66`: `apollo` (record available) and `nio`
  (SM8250-AC, record **missing**).

## 3. SM8250 reference boards (from `devices.toml`)

| Board | SoC field | Components (count) | Record state |
|---|---|---|---|
| alioth | SM8250 | 16 | available — "kernel and image integration pending" |
| apollo | SM8250 | 8 | available |
| umi | SM8250 | — | format 1; "iPadOS 17.7.11 Hello/Setup with touch; CPU display, UFS and persistent Data" |
| nio | SM8250 (AC in title) | 8 | missing |
| dagu / elish / enuma | SM8250-AC | 4 | available / scaffold / EL1 diagnostics |

Board `nio` is titled "SM8250-AC" but declares `soc = "SM8250"` — a reminder that the SoC string is a
reporting label, not a hardware identity check.

## 4. Mu-Silicium v3.7 bitra support (verified in the tag tree)

Tag `v3.7` = `1a25cfd678d0061483b4cebd1b4339a01ce5cfe5`. Files:

- `Platforms/Realme/bitraPkg/bitra.dsc`, `bitra.fdf`, `bitra.dec`, `DeviceBuild.py`,
  `Include/{ACPI,APRIORI,DXE,RAW}.inc`,
  `Library/MemoryMapLib/{MemoryMapLib.c,.inf}`,
  `Library/ConfigurationMapLib/{ConfigurationMapLib.c,.inf}`
- `Resources/Configs/bitra.toml`
- `Resources/DTBs/bitra.dts`, `Resources/DTBs/bitra.dtb`

### bitra.dsc

```
SOC_TYPE = 2          # 0 = SM8250, 1 = SM8250-AB, 2 = SM8250-AC
PcdSystemMemoryBase  0x80000000
PcdCPUCoresStackBase 0x9FF90000 / size 0x40000
framebuffer 1080x2400x32, USE_CUSTOM_DISPLAY_DRIVER = 0
SMBIOS: Realme / GT NEO 2 / bitra
```

### bitra.toml

```
fd_base 0x9FC00000, fd_size 0x300000
boot_image.header_version 1, kernel_compression gzip, dtb_location kernel
boot_shim.requires_kernel_header true
```

### MemoryMapLib.c (DDR and reserved)

| Region | Base | Length |
|---|---|---|
| HYP | 0x80000000 | 0x00600000 |
| AOP CMD DB | 0x80860000 | 0x00020000 |
| XBL Log Buffer | 0x80884000 | 0x00010000 |
| SMEM | 0x80900000 | 0x00200000 |
| TZApps Reserved | 0x82400000 | 0x0B400000 |
| PIL Reserved | 0x8DA00000 | 0x0AD00000 |
| DXE Heap | 0x98900000 | 0x03300000 |
| Sched Heap | 0x9BC00000 | 0x00400000 |
| Display Reserved | 0x9C000000 | 0x02400000 |
| DBI Dump | 0x9E400000 | 0x00F00000 |
| FV Region | 0x9F800000 | 0x00200000 |
| UEFI FD | 0x9FC00000 | 0x00300000 |
| SEC Heap | 0x9FF00000 | 0x0008C000 |
| MMU PageTables | 0x9FF8D000 | 0x00003000 |
| UEFI Stack | 0x9FF90000 | 0x00040000 |
| Log Buffer | 0x9FFF7000 | 0x00008000 |
| Info Blk | 0x9FFFF000 | 0x00001000 |

I/O windows include `IMEM 0x14680000+0x40000`, `IMEM Cookie 0x146BF000+0x1000`,
`QUPV3_{0,1,2}_GSI` at `0x009/0x00A/0x008` MB, `USB30_PRIM 0x0A600000+0x11B000`,
`USB30_SEC 0x0A800000+0x11B000`, `AOSS 0x0B000000+0x4000000`,
`TLMM_{WEST,SOUTH,NORTH}` at `0x0F1/0x0F5/0x0F9` MB, `SMMU 0x15000000+0xD0000`.

### Resources/DTBs/bitra.dts (decompiled Android DTB)

- `qcom,msm-id = <0x164 0x20001>` → 0x164 = 356 = SM8250, revision 0x20001 (2.1)
- `qcom,board-id = <0x10008 0x00>`
- `oplus,dtsi_no = <0x5473>` → 21619
- `memory.reg = <0 0x80000000 0 0x39900000  2 0 0x1 0x80000000  0 0xc0000000 0x1 0x40000000>`
  — **this encoding is not a valid 2-cell/2-cell memory list**; treat as corrupted/Android-specific
  and do not transcribe. Real DRAM size must come from the device's own boot log or `mem-offline`.
- `mem-offline.offline-sizes` lists 4 GiB / 6 GiB / 12 GiB granularity groups, and
  `ddr_device_type = <0x07>` (LPDDR5).
- UFS: `ufshc@1d84000` (`reg 0x1d84000+0x3000`, ICE `0x1d90000+0x8000`), `interrupts <0 0x109 4>`,
  `ufsphy_mem@1d87000` (`0x1d87000+0xe00` + ICE), `lanes-per-direction 2`.
- Touch candidates present in the merged tree: `synaptics-s3706` at i2c `0x20`,
  `synaptics-s3908` at `0x4B`; a `goodix,gpio_fp` fingerprint node on TLMM 0x5c.
  Which of the two touch parts bitra ships is **unresolved**.
- Panel candidates in the official kernel tree:
  `dsi-panel-oppo21619-samsung-ams662zs01-1080-2400-dsc-cmd.dtsi` and two DVT variants
  (`dvt`, `dvt-id13`). The production part for RMX3370 is **unresolved**.

## 5. Official realme kernel

Two repositories downloaded in full (1.2G each):

| Repo | Revision | Contents relevant to bitra |
|---|---|---|
| `realmeGT-Neo2_AndroidR-kernel-source` | `076f8d81d2cb7b9a1ebc444b4b9b27c877defb5e` | `arch/arm64/boot/dts/vendor/21619/` (`kona.dts`, `kona-mtp-overlay.dts`, panel dtsi), `vendor/oplus/*` |
| `realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source` | `bcb4c2dc361921c06ded49154d595ad428ee2ced` | matching tree for Android 13; `defconfig` synchronised for GT Neo2 / X50 Pro / Q5 Pro |

`arch/arm64/boot/dts/vendor/21619/kona.dts` carries `qcom,board-id = <0 0>` and
`oplus,dtsi_no = <21619>`; `kona-mtp-overlay.dts` carries `qcom,board-id = <0x10008 0>` and
`oplus,dtsi_no = <21619>` — the same identity the Mu-Silicium DTB reports.

## 6. bitra Lineage device trees

| Repo | Revision | Content |
|---|---|---|
| `SathamHussainM/device_realme_bitra` | `847ca40f…` (2024-01-04, A14) | `BoardConfig.mk` includes `device/realme/sm8250-common/BoardConfigCommon.mk`, `TARGET_OTA_ASSERT_DEVICE := RE5473,RE879AL1,bitra` |
| `PalyrimOS-Devices/device_realme_bitra` | `ff2eefa6…` (2022-08) | same layout, older |

Both inherit DTS from `device/realme/sm8250-common`, which is not vendored in either repository;
`RE5473` is the retail model of the Chinese GT Neo2.

## 7. Open hardware questions

1. Real DRAM size and the exact reserved window list for bitra — Mu's table is a UEFI memory map for
   a *4/6/8 GiB-class* Kona board and must be re-derived from bitra's own `mem-offline` and the
   stock Android `dmesg`.
2. `cont_splash_region` address/size for bitra (alioth uses `0x9C000000+0x2300000`; Mu reserves
   `0x9C000000+0x2400000`).
3. Which touch controller and which panel variant the retail RMX3370 (EU `RE879AL1`) carries.
4. GPT `userdata` first/last LBA — required for `board.toml [userdata]`, unobtainable without the
   device.
5. `[payload.adt] chip_id` for SM8250 is `0x164`; `unique_chip_id` requires a real device value.
