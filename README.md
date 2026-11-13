# UniXNU-bitra — realme GT Neo2

UniXNU device repository for the **realme GT Neo2** (codename `bitra`, retail `RMX3370`,
EU `RE879AL1`, CN `RE5473`), Qualcomm **SM8250-AC** (Snapdragon 870).

Target OS: **iOS 16.5 (20F66)**, the OS profile this port is being built against.

## Status

**Scaffold only.** The repository was created from `UniXNU/examples/device` and has not been
modified beyond renaming `configs/example_defconfig` → `configs/bitra_defconfig` and
`dts/board.dts` → `dts/bitra.dts`. No board value, pin, patch or driver exists yet.

| Level | State |
|---|---|
| Source and project layout | scaffold present, values not filled |
| Build | not attempted |
| Boot chain | not attempted |
| Device test | none |

Nothing in this repository has been verified on hardware. `board.example = true` is still set,
so `unixnu build` and `unixnu bootimg` refuse this repository by design.

## Documents

| File | Content |
|---|---|
| `docs/RECON.md` | UniXNU architecture, iOS 16.5 support path, SM8250 board comparison, Mu-Silicium v3.7 bitra facts, official kernel and device-tree findings, open hardware questions |
| `docs/PHASE0_REPORT.md` | Host disk inventory, IPSW identity and member hashes, cleanup plan |
| `docs/SOURCES.md` | Every source URL with the exact commit read |

## Known inputs

| Input | Value | Source |
|---|---|---|
| SoC ID | `0x164` (356, SM8250 rev 2.1) | `qcom,msm-id` in Mu-Silicium v3.7 `Resources/DTBs/bitra.dts` |
| Board ID | `0x10008` | `qcom,board-id`, same file |
| OPLUS DTSI id | `0x5473` (21619) | `oplus,dtsi_no`; matches `arch/arm64/boot/dts/vendor/21619/` in the official kernel |
| UEFI FD window | `0x9FC00000`, `0x300000` | Mu-Silicium v3.7 `Resources/Configs/bitra.toml` |
| DRAM base | `0x80000000` | Mu-Silicium `bitra.dsc`, `MemoryMapLib.c` |
| Framebuffer | 1080x2400x32 | Mu-Silicium `bitra.dsc` |
| Display reserved | `0x9C000000` + `0x2400000` | Mu-Silicium `MemoryMapLib.c` |
| UFS | `ufshc@1d84000`, PHY `0x1d87000`, IRQ SPI 0x109 | official kernel DTS |
| Touch | `synaptics-s3706` @ i2c 0x20 or `synaptics-s3908` @ 0x4B — **unresolved** | merged DTB |
| Panel | `ams662zs01 1080x2400 dsc cmd` (three DVT variants) — **unresolved** | official kernel `vendor/21619/` |

Unresolved values are marked rather than guessed; see `docs/RECON.md` §7.

## Reference sources

| Repo | Revision |
|---|---|
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | `7d85ede80092050f4d87f72ac7229bb605ce07fb` |
| [realmeGT-Neo2_AndroidR-kernel-source](https://github.com/realme-kernel-opensource/realmeGT-Neo2_AndroidR-kernel-source) | `076f8d81d2cb7b9a1ebc444b4b9b27c877defb5e` |
| [realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source](https://github.com/realme-kernel-opensource/realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source) | `bcb4c2dc361921c06ded49154d595ad428ee2ced` |
| [Project-Silicium/Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium) `v3.7` | `1a25cfd678d0061483b4cebd1b4339a01ce5cfe5` |

Mu-Silicium's bitra UEFI support is a reference for the boot chain and memory map only. It is not
a UniXNU port and carries no iOS support.

## Build

Not yet runnable. Once the board values and pins are filled:

```sh
./unixnu defconfig bitra_defconfig -D ../UniXNU-bitra
./unixnu fetch -D ../UniXNU-bitra
./unixnu status --json -D ../UniXNU-bitra
python3 scripts/porting-record.py check --device ../UniXNU-bitra
```

## Guides

- [Port a device](https://unixnu.com/porting/steps)
- [Device repository](https://unixnu.com/porting/device-repository)
- [Device tree](https://unixnu.com/porting/device-tree)
- [UEFI firmware](https://unixnu.com/porting/uefi-firmware)
- [Component catalog](https://unixnu.com/reference/components)
