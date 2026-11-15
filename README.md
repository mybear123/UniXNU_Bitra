# UniXNU-bitra — realme GT Neo2 移植仓库

本仓库是 **realme GT Neo2**（设备代号 `bitra`，国内型号 `RMX3370`/`RE5473`，欧版 `RE879AL1`）
的 UniXNU 设备仓库。SoC 为高通 **SM8250-AC**（骁龙 870）。

目标系统：**iOS 16.5 (20F66)**，当前移植工作以此 OS profile 为基准。

## 当前状态

内核已编到能刷、能起、能挂根的地步。最近一次真机启动（`boot-trustcache3.img`，
sha256 `eefde20a…`）实测到下表位置，**卡在 dyld 共享缓存，不是 panic**。
完整证据链与下一步见 `docs/HANDOFF.md`。

### 已完成各层（真机实测）

| 层 | 状态 | 实测证据 |
|---|---|---|
| UEFI 固件（Mu-Silicium v4.1-30） | 通过 | 菜单列出 `iOS 16.5`，payload 卷可读 |
| DarwinBoot 交棒 | 通过 | `DARWINBOOT: ARM64 va=… pa=… args=… entry=… owned=…`，绿条 |
| 帧缓冲控制台 | 通过 | `kprintf initialized`，逐字可读 |
| prelink | 通过 | `kernel.macho` 55,664,640 B，30 个组件，65,319 条绑定 |
| 内核深跑 | 通过 | pmap、zones、OSLog、Scheduler、BANK、FIPS POST 全过 |
| 存储链（ShengUfs / UFS） | 通过 | `NativeUfs: SystemOS volume 556915A0-… ready`、`published OS` |
| APFS 根挂载 | 通过 | `BSD root: disk3s1, major 1, minor 6`、`apfs: mountroot called!`、`disk3s1 vol-uuid: 97A3EB1A-…` |
| AMFI 信任校验 | 通过 | launchd 与 dyld 均未被 `unsuitable CT policy 0` 拒绝 |
| launchd 执行 | 通过 | `load_init_program: attempting to load /sbin/launchd` 实际发生 |
| **dyld 共享缓存** | **阻塞** | `check_np(…) vm_shared_region_start_address() failed` |

### 已知缺口

| 缺口 | 现象 | 归属 |
|---|---|---|
| SystemOS cryptex 未挂载 | dyld 找不到共享缓存，`shared_region_check_np` 返回 ENOMEM | `/System/Cryptexes/OS` 未挂 |
| 无 swap | `Failed to open swap file 30`、`vm_swap_create_file failed @ 18 secs` | 设备无 swap 载体 |
| 密封快照未认证 | `failed to retrieve default root snapshot xid`、`Need authenticator (81)`、`could not retrieve system-volume-auth-blob from device tree` | ADT 缺 system-volume-auth-blob |
| 4 KiB 签名页 | `CONFIG_XNU_NATIVE_CS_HASH_CACHE` 未开（默认 0） | 注册共享缓存签名时会返回 EBADEXEC |

### 刷机方式

真机经 Windows 侧 fastboot 刷入，WSL 自身的 adb/fastboot 看不到设备：

```sh
A=/mnt/c/AdbExecutable
cp out/bitra/ios-16.5-20F66/bitra/boot/boot.img /mnt/c/bitra-flash/<名字>.img
cd /mnt/c/bitra-flash && $A/fastboot.exe flash boot <名字>.img && $A/fastboot.exe reboot
```

boot 分区实测 `0x6000000` = 96 MiB，镜像必须小于该值。回滚备份在 `~/unixnu-work/backup/`。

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

```sh
cd ~/unixnu-work/source/UniXNU
./unixnu defconfig bitra_defconfig -D ~/unixnu-work/device/UniXNU-bitra
JOBS=4 ./unixnu kernel  -j 4 -D ~/unixnu-work/device/UniXNU-bitra
JOBS=4 ./unixnu build package -j 4 -D ~/unixnu-work/device/UniXNU-bitra
JOBS=4 ./unixnu build payload -j 4 -D ~/unixnu-work/device/UniXNU-bitra \
  --ipsw ~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw \
  --trust-cache ~/unixnu-work/device/UniXNU-bitra/bitra-trust.bundle
JOBS=4 ./unixnu bootimg -j 4 -D ~/unixnu-work/device/UniXNU-bitra \
  --fd ~/unixnu-work/source/uefi-bitra-latest/Build/bitraPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd \
  --dtb ~/unixnu-work/source/uefi-bitra-latest/Resources/DTBs/bitra.dtb
```

`--trust-cache` 不可省略：`[payload] trust_cache` 这个键没有任何代码读取，它只是文档，
真正生效的只有命令行开关。漏掉它则 `payload.json` 记录 `trust_cache_sha256: null`，
启动时 AMFI 以 `unsuitable CT policy 0 for this platform/device` 拒绝 launchd 并 panic。

`JOBS=4` 是硬约束：`-j8` 与 `-j16` 都曾把主机打死。

EDK2 的 CLANGPDB 后端需要**版本一致**的 LLVM。Apple 工具链的 clang 是 24，
而系统 `llvm-lib` 是 18，混用会让归档报
`Unknown attribute kind (102) (Producer: 'LLVM24.0.0git' Reader: 'LLVM 18.1.3')`：

```sh
PATH=$HOME/unixnu-work/shims/llvm18:$PATH JOBS=4 ./unixnu build package -j 4 -D ~/unixnu-work/device/UniXNU-bitra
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
iOS 16.5 (20F66).

Current state, measured on hardware with `boot-trustcache3.img` (sha256 `eefde20a…`): UEFI, the
DarwinBoot handoff, the framebuffer console, prelink (55,664,640-byte kernel, 30 components,
65,319 bindings), the ShengUfs UFS stack, APFS root mount (`BSD root: disk3s1`) and AMFI all
pass, and launchd is executed. The boot stops without panicking at
`shared_region_check_np` → `vm_shared_region_start_address() failed`: dyld finds no shared
cache because the SystemOS cryptex is not mounted at `/System/Cryptexes/OS`.

Open gaps: the SystemOS cryptex mount, no swap device, the sealed-snapshot authenticator
(`system-volume-auth-blob` absent from the device tree), and `XNU_NATIVE_CS_HASH_CACHE` still
off for 16 KiB→4 KiB signature pages.

Flashing goes through the Windows host's fastboot; the boot partition is `0x6000000` (96 MiB),
so every image must stay under that. See `docs/HANDOFF.md` for the full evidence trail.
