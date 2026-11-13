# UniXNU-bitra — realme GT Neo2 移植仓库

本仓库是 **realme GT Neo2**（设备代号 `bitra`，国内型号 `RMX3370`/`RE5473`，欧版 `RE879AL1`）
的 UniXNU 设备仓库。SoC 为高通 **SM8250-AC**（骁龙 870）。

目标系统：**iOS 16.5 (20F66)**，当前移植工作以此 OS profile 为基准。

## 当前状态

**仅脚手架。** 内容来自 `UniXNU/examples/device` 模板，除两个文件改名
（`configs/example_defconfig` → `configs/bitra_defconfig`、`dts/board.dts` → `dts/bitra.dts`）
之外未做任何改动。尚无任何板级参数、pin、补丁或驱动。

| 级别 | 状态 |
|---|---|
| 源码与工程结构 | 脚手架已就位，参数未填 |
| 编译 | 未尝试 |
| 启动链路 | 未尝试 |
| 真机测试 | 无 |

本仓库内没有任何内容在硬件上验证过。`board.example = true` 仍然存在，
因此 `unixnu build` 与 `unixnu bootimg` 会按设计拒绝本仓库。

## 文档

| 文件 | 内容 |
|---|---|
| `docs/RECON.md` | UniXNU 架构、iOS 16.5 剖面来源、SM8250 同代设备对比、Mu-Silicium v3.7 的 bitra 事实、官方内核与设备树核实结果、待解硬件问题 |
| `docs/PHASE0_REPORT.md` | 主机磁盘清单、IPSW 身份与成员哈希、清理计划 |
| `docs/SOURCES.md` | 全部来源链接与读取时的确切 commit |

## 已确认的硬件输入

| 项目 | 值 | 来源 |
|---|---|---|
| SoC ID | `0x164`（356，SM8250 rev 2.1） | Mu-Silicium v3.7 `Resources/DTBs/bitra.dts` 的 `qcom,msm-id` |
| Board ID | `0x10008` | 同文件 `qcom,board-id` |
| OPLUS DTSI 编号 | `0x5473`（21619） | `oplus,dtsi_no`；与官方内核 `arch/arm64/boot/dts/vendor/21619/` 对应 |
| UEFI FD 窗口 | `0x9FC00000`，`0x300000` | Mu-Silicium v3.7 `Resources/Configs/bitra.toml` |
| DRAM 基址 | `0x80000000` | Mu-Silicium `bitra.dsc`、`MemoryMapLib.c` |
| 屏幕参数 | 1080x2400x32 | Mu-Silicium `bitra.dsc` |
| 显示保留区 | `0x9C000000` + `0x2400000` | Mu-Silicium `MemoryMapLib.c` |
| UFS | `ufshc@1d84000`、PHY `0x1d87000`、中断 SPI 0x109 | 官方内核 DTS |
| 触摸 | `synaptics-s3706`（i2c 0x20）或 `synaptics-s3908`（0x4B）— **未确定** | 合并后的 DTB |
| 面板 | `ams662zs01 1080x2400 dsc cmd`（三个 DVT 变体）— **未确定** | 官方内核 `vendor/21619/` |

未确定的项目按"未确定"标注，不猜测；详见 `docs/RECON.md` 第 7 节。

## 参考来源

| 仓库 | 版本 |
|---|---|
| [UniXNU/UniXNU](https://github.com/UniXNU/UniXNU) | `7d85ede80092050f4d87f72ac7229bb605ce07fb` |
| [realmeGT-Neo2_AndroidR-kernel-source](https://github.com/realme-kernel-opensource/realmeGT-Neo2_AndroidR-kernel-source) | `076f8d81d2cb7b9a1ebc444b4b9b27c877defb5e` |
| [realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source](https://github.com/realme-kernel-opensource/realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source) | `bcb4c2dc361921c06ded49154d595ad428ee2ced` |
| [Project-Silicium/Mu-Silicium](https://github.com/Project-Silicium/Mu-Silicium) `v3.7` | `1a25cfd678d0061483b4cebd1b4339a01ce5cfe5` |

Mu-Silicium 的 bitra UEFI 支持只作为启动链路与内存映射的参考。它是一个 UEFI 固件项目，
不是 UniXNU 移植，也不包含任何 iOS 支持——两者不可混为一谈。

## 编译

目前尚不可运行。板级参数与 pin 填好后：

```sh
./unixnu defconfig bitra_defconfig -D ../UniXNU-bitra
./unixnu fetch -D ../UniXNU-bitra
./unixnu status --json -D ../UniXNU-bitra
python3 scripts/porting-record.py check --device ../UniXNU-bitra
```

## 指南

- [移植步骤](https://unixnu.com/porting/steps)
- [设备仓库要求](https://unixnu.com/porting/device-repository)
- [设备树](https://unixnu.com/porting/device-tree)
- [UEFI 固件](https://unixnu.com/porting/uefi-firmware)
- [组件目录](https://unixnu.com/reference/components)

---

## English summary

Device repository for the realme GT Neo2 (`bitra`, SM8250-AC / Snapdragon 870), targeting
iOS 16.5 (20F66). **Scaffold only**: the tree is the upstream `examples/device` template with
two files renamed. No board value, pin, patch or driver is filled in, nothing has been built
or tested on hardware, and `board.example = true` still makes `unixnu build` / `unixnu bootimg`
refuse the repository.

Confirmed inputs (SoC ID `0x164`, board ID `0x10008`, OPLUS DTSI `0x5473`, UEFI FD
`0x9FC00000+0x300000`, DRAM base `0x80000000`, 1080x2400 panel, display reservation
`0x9C000000+0x2400000`, UFS `1d84000`/`1d87000`) come from Mu-Silicium v3.7 and the official
realme kernel DTS. Touch controller and panel variant remain unresolved and are marked as such
in `docs/RECON.md` §7.
