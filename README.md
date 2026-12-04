# realme GT Neo2（bitra）— UniXNU 移植记录（`main` 分支）

[mybear123/UniXNU_Bitra_realme_GT_Neo2](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2) · 分支 `main` · `80c1fb9`

本仓库是 **realme GT Neo2**（设备代号 `bitra`，国内型号 `RMX3370`/`RE5473`，欧版 `RE879AL1`）
的 UniXNU 设备仓库。SoC 为高通 **SM8250-AC**（骁龙 870，4×Cortex-A77 + 4×Cortex-A55），
目标系统 **iOS 16.5 (20F66)**（`iPhone10,3` / d22ap 还原镜像）。

**分支状态**：`ufs-alioth` 的 UFS 替换实验已上机验证、无法启动，实验终止；本分支（`main`）
是后续开发线。

**当前进展一句话**：UEFI → DarwinBoot → 帧缓冲控制台 → prelink → UFS 根卷 → APFS 挂载 →
AMFI → launchd 全部走通；launchd 进入用户态后，dyld 在共享缓存处停下
（`shared_region_check_np` 返回 12），随后干净退出（`exit_status 0`），没有 panic。

| 部分 | 状态 |
| --- | --- |
| [配置](#configuration) | `implemented` |
| [固件与启动](#firmware) | `implemented` |
| [CPU 与中断](#cpu) | `implemented` |
| [内存与 DMA](#memory) | `implemented` |
| [存储与根卷](#storage) | `device-verified` |
| [显示](#display) | `implemented` |
| [输入](#input) | `planned` |
| [GPU](#gpu) | `planned` |
| [网络](#network) | `planned` |
| [音频](#audio) | `planned` |
| [电源](#power) | `planned` |
| [镜像组装](#packaging) | `device-verified` |
| [诊断](#diagnostics) | `device-verified` |

## 配置

`implemented`

组件: `ArmDTPlatform`, `ArmCpu`, `SoftwareAES`, `XnuPrelink`, `DarwinBoot`, `AppleKeyStoreState`, `GopFramebuffer`, `RamBlock`, `VirtioMmioBlock`, `ShengUfs`.

### 硬件与依赖

- SM8250-AC（骁龙 870），GICv3 + ARM 架构定时器；UFS 3.1 主控 `ufshc@1d84000`，
  PHY `0x1d87000`，中断 SPI `0x109`；DRAM 12 GiB @ `0x80000000`。
- 目标 OS：iOS 16.5 (20F66)。IPSW sha256 `c1091c40…`、6,165,698,198 字节，
  BuildManifest 16.5 / 20F66，Erase identity `d22ap` / ApChipID `0x8015` / ApBoardID `0x06`。
  三个成员的 sha256 与 UniXNU-apollo 的 `os-profiles/ios-16.5-20F66` pin 完全一致。
- SoC 支持：`Pistachio-Project/UniXNU-sm8250-common@13f1d873`。
- 固件：`mybear123/UEFI_Bitra_1`，Mu-Silicium `v4.1-30-g27c8ff61` 的导入快照加本板提交，
  `UniXNUPkg` / `DarwinBootPkg` 收在仓库根；FD 3 MiB @ `0x9FC00000`。
- 工具链：`/opt/unixnu-linux`（clang 24.0.0git）；EDK2 的 CLANGPDB 需要 LLVM 18 的
  `llvm-lib`，通过 `shims/llvm18` 前置到 PATH。

### 配置

- `board.toml` 为 schema_version 2：`name = "bitra"`、`soc = "SM8250"`、
  `soc_source = "sm8250"`、`os_profile = "ios-16.5-20F66"`、`kit = "bitra"`。
- `[components] include` 为十项启动集合；`[kernel] config_fragments` 依次叠加
  `arch:configs/common.config`、`soc:configs/sm8250.config`、`os:configs/ios.config`。
- `[kernel] patch_series` 为 `soc:`、`os:`、`device:` 三个系列。**不要**再列
  `arch:patches/xnu/series`：iOS 16.5 profile 已逐条点名它保留的 arch 补丁，
  再列一遍会重复应用并被解析器拒绝。
- `[userdata]` 来自真机 GPT（`sgdisk --print /dev/block/sda`，2026-11-13）：
  sda 62,056,448 个 4 KiB 扇区，第 11 项 `userdata` 为 `0x28f208..0x3b2e7fa`，
  OS / Cryptex1,SystemOS 两个窗口。
- 启动参数：

  ```
  -v serial=3 debug=0x14e -enable_kprintf_spam amfi_get_out_of_my_way=1
  native-ufs-root=1 native-ufs-stream=0xe0 native-ufs-diagnostics=1
  rd=md0-ramblock
  ```

  `serial=3` 是串口后端路由；`-enable_kprintf_spam` 在 DEVELOPMENT 构建下必需；
  `amfi_get_out_of_my_way=1` 是诊断开关，最终要被真实的 Image4/PMGR 输入取代；
  `rd=md0-ramblock` 让 `bsd_rooted_ramdisk()` 为真，这是非 macOS 启动绕过
  “rootvp not authenticated” 的唯一方式（根卷仍由 `root_match_volume_uuid` 选择）。

### 操作步骤

```sh
cd ~/unixnu-work/source/UniXNU
./unixnu defconfig bitra_defconfig -D ~/unixnu-work/device/UniXNU-bitra
JOBS=4 ./unixnu kernel -j 4 -D ~/unixnu-work/device/UniXNU-bitra
JOBS=4 ./unixnu build payload -j 4 -D ~/unixnu-work/device/UniXNU-bitra \
  --ipsw ~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw \
  --trust-cache ~/unixnu-work/device/UniXNU-bitra/bitra-trust.bundle \
  --data-ramdisk ~/unixnu-work/device/UniXNU-bitra/seed/data-seed.dbr
JOBS=4 ./unixnu bootimg -j 4 -D ~/unixnu-work/device/UniXNU-bitra \
  --fd ~/unixnu-work/source/uefi-bitra-latest/Build/bitraPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd \
  --dtb ~/unixnu-work/source/uefi-bitra-latest/Resources/DTBs/bitra.dtb
```

- 固件构建（EDK2 CLANGPDB 需要 LLVM 18）：

  ```sh
  PATH=$HOME/unixnu-work/shims/llvm18:$PATH \
  JOBS=4 ./unixnu build firmware -D ~/unixnu-work/device/UniXNU-bitra \
    --uefi ~/unixnu-work/source/UEFI_Bitra_1
  ```

- `--trust-cache` 必须显式传入。`[payload] trust_cache` 这个键没有代码读取，
  真正生效的是命令行开关；漏掉它 `payload.json` 记录 `trust_cache_sha256: null`，
  AMFI 以 `unsuitable CT policy 0 for this platform/device` 拒绝 launchd 并 panic。
- `JOBS=4` 是硬约束；`-j8`/`-j16` 会拖死主机。构建期间不要运行 git。
- 刷机走 Windows 侧 fastboot（WSL 看不到设备）：镜像拷到 `/mnt/c/bitra-flash/`，
  用 `/mnt/c/AdbExecutable/fastboot.exe flash boot <img>` 后 `reboot`。

### 开发经验

- SoC 源三选一，不是随便挑的：`FFT-infra` 的两个 XNU 补丁写于 xnu-10063，套到本板的
  xnu-8796 在 `osfmk/kern/thread_group.c:1332` 失败；`ht94911` 只有 ArmCpu，没有补丁也没有
  ADT 命名；`Pistachio` 是 iOS 16 能应用的那份，且 DTSI 带驱动要匹配的 ADT 名字。
- `profiles.merge` 是递归字典合并、列表整体替换：`board.toml` 的 `config_fragments`、
  `patch_series`、`archives` 都是最终列表，不是在 profile 上追加。
- `components.toml` 里没有组件点名 `ios-16.5-20F66`。`ArmCpu` 与 `ArmDTPlatform` 照样
  能编能跑；`GopFramebuffer` 不能（`OSValueObject unused1` 字段），所以本板的帧缓冲
  控制台是自带的 `console-framebuffer.patch`，不是组件。
- `unixnu` 的 devicetree 生成器有一处本地修改（让 `[adt.chosen.manifest-properties]`
  可配置），该修改在 UniXNU checkout 里，不在本仓库，换机器会丢。见“当前范围”。

### 完成条件

- `unixnu status --json` 解析出 arch/SoC/OS/device 四份 profile、非空补丁顺序，
  并显示本仓库覆盖的组件与 `kits/bitra`。
- 合并后的硬件树带一个与 `payload.dram_size` 相等的内存段、八个启用的 CPU 与 PSCI 方法。

### 当前范围

- `porting.toml` 仍是模板（`name = "example"`、全部 `planned`），尚未改为本板记录；
  本 README 暂时承担记录职责。
- `unixnu` devicetree 生成器的本地修改不在仓库内，是复现性的已知缺口。

### 下一步

- 把本 README 的内容迁移进 `porting.toml`，并用官方 `porting-record.py check` 验证。
- 把 devicetree 生成器的修改做成设备仓库可携带的补丁或记录。

### 证据

- `source`: [board.toml（组件、IPSW pin、UFS 窗口、kernel_args、ADT 注入值）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/board.toml)
- `source`: [feeds.toml（Pistachio SoC 源及选择理由）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/feeds.toml)
- `source`: [configs/bitra_defconfig（29 个开关及逐条注释）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/configs/bitra_defconfig)

## 固件与启动

`implemented`

组件: `DarwinBoot`.

### 硬件与依赖

- `uefi-bitra`：Mu-Silicium 的 bitra 平台包（基于 `v4.1-30`），FD 窗口
  `0x9FC00000 + 0x300000` 取自 `Resources/Configs/bitra.toml [uefi_fd]`。
- 真机 boot 分区 96 MiB（`fastboot getvar partition-size:boot` = `0x6000000`）。
- 固件构建出的 FD 实测 3,145,728 字节（`0x300000` 整），DTB 1,175,368 字节。

### 配置

- `[firmware]`：`config = "bitra"`、`dsc = Platforms/Realme/bitraPkg/bitra.dsc`、
  `fd = Build/bitraPkg/{target}_CLANGPDB/FV/SILICIUM_UEFI.fd`；
  补丁为 Mu-Silicium 自带的 `Auth-Service.patch`、`Timer.patch`、`Usb-Bus.patch`。
- `[bootimg.image]` 按本机 stock boot.img 的头部取值：header v1、base 0、
  kernel `0x8000`、ramdisk `0x1000000`、tags `0x100`、page 4096、gzip。

### 操作步骤

- `unixnu build firmware` 构建 EDK II；`bootimg` 用 `--fd` 与 `--dtb` 打包；
  刷入后屏上出现 UniXNU 菜单与 `iOS 16.5` 条目。

### 开发经验

- 固件的默认值会让 stock ABL 拒绝启动镜像：UniXNU 默认 header v1/tags `0x1e00000`，
  本机 ABL 回答 `Failed to load/authenticate boot image: Load Error`；
  改成 board 自己的 v1 几何后通过。
- 固件内存表必须声明两个保留区：`QTEE`（`0x80B00000..0x82400000` 的 25 MiB 洞）与
  `XBL AOP`（`0x80700000`）。前者未声明时内核缓冲区落在 `0x81350000`，
  一次未映射写直接把机器停住。
- `CONFIG_XNU_DT_PANIC_REGION=y` 必须开：否则 `PE_create_console()` 会无条件写
  BCM2837 的 `0x3c0fc000`，执行在 “ARM: before PE_create_console” 停住再不返回。
- 绿条只表示 DarwinBoot 交棒完成。入口探针在 MMU 关闭时画蓝条、开启前画品红条；
  实测绿+蓝+品红，说明入口代码已跑到 MMU 打开前。`_arm_init` 的后续顺序是
  `_patch_low_glo` → `_PE_consistent_debug_inherit` → `_serial_init` →
  `_kernel_startup_initialize_upto` → 第一次 `_kprintf`；reset 时延探针正是按这个顺序推进的。
- EDK2 的 CLANGPDB 需要版本一致的 LLVM：Apple 工具链 clang 是 24，而系统 `llvm-lib`
  是 18，混用会报 `Unknown attribute kind (102)`。解法是
  `PATH=$HOME/unixnu-work/shims/llvm18:$PATH`。

### 完成条件

- FD 为 `0x300000` 字节，菜单列出 `iOS 16.5`，payload 卷可读，
  DarwinBoot 把内核、DTB、帧缓冲与命令行交给 XNU。

### 当前范围

- `panic_screen` 关闭：panic 屏需要 `0xa2f` 字节 `__TEXT` 填充，只剩 `0xa00`
  （“the padding ends at 0xfffffff0073faff0”），生成器拒绝。
- 本机没有可用串口，早期（控制台建立前）只能靠探针色带与 PSCI reset 时延判断进度。
- 固件仓库已迁移到 `mybear123/UEFI_Bitra_1`（独立历史，只保留 bitra 的 `Binaries`，
  `UniXNUPkg` / `DarwinBootPkg` 收进仓库）。用 `unixnu build firmware` 重建通过：
  FD 3,145,728 字节，FV 内确认 `UniXNU`、`UniXNUDxe`、`UniXNURamDiskDxe`、`DarwinBoot`。
  远端仍是 SHA-256 对象格式，而 Mu-Silicium 的子模块是 SHA-1，需要把远端重建为 SHA-1
  才能推送本地历史。

### 下一步

- 把 `UEFI_Bitra_1` 远端重建为 SHA-1 后推送；本地树与重建结果已就绪。

### 证据

- `source`: [board.toml 的 [firmware]/[bootimg.image] 段与逐条实测注释。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/board.toml)
- `device`: [HANDOFF 记录 FD 大小、菜单、交棒日志与入口探针结论。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Command: `./unixnu build firmware ...; ./unixnu bootimg ... --fd ... --dtb ...; fastboot flash boot; fastboot reboot` Revision: `80c1fb9`.

## CPU 与中断

`implemented`

组件: `ArmCpu`.

### 硬件与依赖

- 八核：cpu0-3 Cortex-A55，cpu4-7 Cortex-A77；GICv3 + ARM 架构定时器。
- 本板 DTS 是标准 `arm,gic-v3` 节点，不带 prexpert 查找需要的 `"master"` 属性。

### 配置

- `[components] include` 选中 `ArmCpu`；`dts/bitra.dts` 描述八核与内存。
- 启动参数不含 sheng 的 SMP 开关，本板走组件默认路径。

### 操作步骤

- 正常构建启动；CPU 起不来时第一处可见现象是 panic 或控制台停在 early init。

### 开发经验

- `pe_arm_map_interrupt_controller: failed to find the interrupt-controller` 是预期现象：
  prexpert 的查找要求 `"master"` 属性，SM8550 的 DTSI 也这么写。`ArmCpu` 自己映射
  distributor 与 redistributor，控制台随后正常工作。
- 能走到 launchd 就证明 GICv3、架构定时器、IPI 与 PSCI 路径在八核上可用；
  但本板尚未单独记录每核 timer/IPI 计数，所以状态记 `implemented` 而非 `device-verified`。

### 完成条件

- 每个启用的 CPU 到达入口检查点，timer/IPI 在该核上工作。

### 当前范围

- 没有 per-core 计数器证据；单核/多核对比实验未做。

### 下一步

- 下次启动同时记录各核 timer/IPI 计数，补上 `device-verified` 的条件。

### 证据

- `source`: [dts/bitra.dts（八核、内存、UFS 节点）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/dts/bitra.dts)
- `device`: [HANDOFF 记录 GIC 查找告警为预期、ArmCpu 自行映射控制器。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Revision: `80c1fb9`.

## 内存与 DMA

`implemented`

### 硬件与依赖

- DRAM 12 GiB，基址 `0x80000000`（`/proc/meminfo` MemTotal 11,790,156 kB），
  `[payload] dram_size = 0x300000000`。
- 本板内存图被 TZApps/PIL/显示保留区切碎；apps-SMMU 在 `0x15000000`，由 XNU 的 UFS 驱动接管。
- 显示保留区 `0x9C000000 + 0x2400000`；payload 卷与 kernel window 在 UEFI 内存图里分配。

### 配置

- `[payload.adt] owned_memory_size = "0x10000000"`（256 MiB，DarwinBoot 的 `WINDOW_SIZE`）。
- `owned_memory_excluded_ranges = 64`：本板拿不到 256 MiB 连续段（实测 16 MiB
  `AllocatePages` 立即返回 `0x81400000`，32 MiB 永远失败），排除表让 DarwinBoot 走
  `AllocateSpan` 路径，只分配窗口头部，剩余交给最终内存图。
- `[adt.chosen.u32] vmm-present = 1`（AMFI 的 PMGR 分支，见“电源”）。

### 操作步骤

- 构建 payload 后从 `kernel.macho.adt` 读回 `/chosen` 与内存属性；
  启动时控制台打印帧缓冲与窗口信息。

### 开发经验

- 排除表是本板启动的前提，不是优化：没有它，窗口分配在碎片化的内存图上失败，
  表现为 DarwinBoot 停在 “NO WINDOW”。
- UFS 的 SMMU 接管是 XNU 侧行为：apps-SMMU 的 stream/S2CR 由 `NativeUfs` 规划；
  本分支使用上游 SM8550 驱动加 `native-ufs-stream` 参数，细节见“存储与根卷”。

### 完成条件

- 每个交接区域都有归属，DMA 引擎按文档的缓存策略访问到分配范围。

### 当前范围

- DMA 只经 UFS 验证过；GPU SMMU 未接。

### 下一步

- 记录内存窗口实际落点与 UFS SMMU 事务，再谈 GPU SMMU。

### 证据

- `source`: [board.toml 的 [payload]/[payload.adt] 段（256 MiB 窗口、排除表、16/32 MiB 实测对比）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/board.toml)
- `source`: [dts/bitra.dts 的单段 DRAM 描述。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/dts/bitra.dts)

## 存储与根卷

`device-verified`

组件: `ShengUfs`, `VirtioMmioBlock`, `VerifiedRoot`, `RamBlock`.

### 硬件与依赖

- UFS 3.1 主控 `0x1d84000`（`0x3000`）、PHY `0x1d87000`、中断 SPI `0x109`；
  根卷在 `userdata`（GPT 第 11 项，`0x28f208..0x3b2e7fa`）。
- 驱动：`UniXNU/ShengUfs@99d8bcd`（组件目录解析），本仓库 `local-drivers/ShengUfs`
  是它的本地副本，只加了 `native-ufs-stream` 参数来绕过硬编码的 `0x60`。
  这是 SM8550 底座；SM8250 的 stream 是 `0xe0`。
- 存储 ABI 绑定由 `scripts/build-storage-bindings.py` 从本板 kernelcache 的
  `scripts/prelink-storage-bindings.json` 生成，替换 `IOBlockStorageDevice` 的父类符号。

### 配置

- `CONFIG_XNU_NATIVE_UFS=y`、`CONFIG_XNU_NATIVE_CS_HASH_CACHE=y`、
  `CONFIG_XNU_OWNER_CACHE_MOUNT/STARTUP/UNION_SYSTEMOS=y`、
  `CONFIG_XNU_OWNER_CACHE_VOLUME_UUID="556915A0-…"`、
  `CONFIG_XNU_OWNER_BOOT_MANIFEST=y`、
  `CONFIG_XNU_OWNER_ROOT_VOLUME_UUID="97A3EB1A-…"`、
  `CONFIG_XNU_OWNER_DATA_MOUNT=y`、
  `CONFIG_XNU_OWNER_DATA_VOLUME_UUID="6DCCF70A-…"`、
  `CONFIG_XNU_OWNER_ROOT_AUDIT/TRUST=y`、`CONFIG_XNU_SOURCE_STORAGE=y`。
- `CONFIG_XNU_EXTRA_LD_ARCHIVES` 强制加载三个归档：`libStorageBindings.a`、
  `libVerifiedRoot.a`、`libVirtioMmioBlock.a`。`build-xnu-4k-baseline.sh` 没有给
  storage-bindings 留槽，`kern_exec.c` 的两个 owner 钩子又在 verified 分支里。
- `CONFIG_XNU_NATIVE_RAM_BLOCK` 未开：RamBlock 需要 `native_ufs_store_write_cached` 与
  `ml_static_mfree_prepare`，driver 与本 kernel 都不提供；用 weak stub 补是无依据的绕过。
- `--data-ramdisk seed/data-seed.dbr`：32 MiB APFS seed，sha256 `5fd2f356…`，
  卷 `OwnerData 6DCCF70A-…`，由 `NativeRamBlock` 以稀疏页发布。

### 操作步骤

- 构建 payload 时同时传 `--trust-cache` 与 `--data-ramdisk`；刷入后屏上依次读
  `NativeUfs: …`、`BSD root: disk3s1`、`apfs: mountroot called!`、`load_init_program`。

### 开发经验

实测启动顺序（`boot-trustcache3.img`，sha256 `eefde20a…`）：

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
```

- root 卷与 SystemOS cryptex 都挂上：`owner cache: err 0 auth 1 recheck 1 union 1 ro 1 mntst 0`，
  `owner cache file: ok ino 45`，说明 union 后的路径确实能看到缓存文件。
- AMFI 接受 `/sbin/launchd` 与 `/usr/lib/dyld`：`trust_cache = "device:bitra-trust.bundle"`
  这个键只是文档，bundle 只通过 `--trust-cache FILE` 进入镜像；
  不带该开关时 `payload.json` 记录 `trust_cache_sha256: None`，启动 panic 在
  `AMFI: '/sbin/launchd': unsuitable CT policy 0 for this platform/device`。
- 启动参数里的 `native-ufs-stream=0xe0` 是必须的：SM8250 的 UFS host 走 apps-SMMU
  stream `0xe0`，而驱动默认 `0x60`；用 `0x60` 时 SMR/S2CR 写回读不出，
  panic 在 `SMMU stream mapping readback idx=06 bank=73 cba2r=1`。
- 共享缓存本身没有映射：`carrier: accepts 0 rejects 0`，`map_and_slide` 从未被调用。
  dyld 的用户态路径停在 `shared_region_check_np -> 12`，随后
  `mach 10 _kernelrpc_mach_vm_allocate_trap`，最后 `EXIT exit_status 0`。
  这是 dyld/Image4 的共享区载体问题，不是内核存储路径的失败。
- 密封快照仍未认证：`apfs_find_named_root_snapshot_xid … No such file or directory (2)`、
  `failed to find named root snapshot: Need authenticator (81)`、
  `could not retrieve system-volume-auth-blob from device tree`；卷仍能挂载，
  所以这是密封快照路径，不是挂载失败。
- 没有 swap：`Failed to open swap file 30`、`vm_swap_create_file failed @ 18 secs`。

### 完成条件

- 配置的 OS 卷挂载、launchd 启动；Data 卷以 APFS 读写挂载并被
  `native_owner_data_prepare` 接受；写入在分配的 Data 区域内跨重启保留。

### 当前范围

- launchd 进入用户态后退出（status 0），dyld 未映射共享缓存；
  没有 swap；密封快照认证缺失；Data 卷持久化未演示。
- 驱动是 SM8550 底座 + 参数绕过，SM8250 的双 stream 路径不完整；
  `ufs-alioth` 分支正在替换为同 SoC 的社区驱动，见该分支的 README。

### 下一步

1. 按官方 dodge/e5 记录检查共享缓存载体（mounted graph 与 original cache header），
   不要在 launchd 退出路径继续加探针。
2. 补 `system-volume-auth-blob` 之外的真实认证链，替换 `amfi_get_out_of_my_way=1`。

### 证据

- `source`: [ShengUfs 本地副本与 LOCAL_CHANGES.md。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/local-drivers/ShengUfs/LOCAL_CHANGES.md)
- `source`: [STORAGE_ABI.md 记录本板存储绑定与测量方法。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/STORAGE_ABI.md)
- `device`: [HANDOFF 的 “Current state” 一节带完整启动日志与退出链。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Command: `fastboot flash boot boot-trustcache3.img; fastboot reboot` Revision: `80c1fb9`.

## 显示

`implemented`

组件: `GopFramebuffer`（仅配置；实际控制台是本仓库补丁）.

### 硬件与依赖

- 面板 1080×2400×32；帧缓冲由固件交出，位于显示保留区 `0x9C000000 + 0x2400000`。
- 上游 `GopFramebuffer` 组件不兼容本 OS profile（`OSValueObject unused1`），
  所以控制台不走组件。

### 配置

- `patches/xnu/console-framebuffer.patch` 改三个文件：`pexpert/arm/protos.h` 加
  `SERIAL_FBCON=0x20`，`pexpert/arm/pe_serial.c` 实现帧缓冲后端、强制路由、节奏与
  panic 冻结，`osfmk/kdp/kdp_udp.c` 在没有真实 UART 时跳过串口 KDP。

### 操作步骤

- 正常启动，屏上应出现逐字可读的 kprintf 输出。`fbcon-spin=<n>` 调字符节奏，
  `fbcon-slow=0` 关闭慢速模式。

### 开发经验

- 没有 `SERIALMODE_OUTPUT` 时，`arm_init.c` 不会调用 `switch_to_serial_console()`，
  所有 kprintf 落到 `PE_create_console` 的缓冲区，而该缓冲区随后被清零
  （本板没有 `0x3C0FC000` 的 CRBT/CMSH/UNFK magic）。这是“屏幕变黑但一个字都不画”的原因。
- DEVELOPMENT 构建必须带 `-enable_kprintf_spam`：`pe_kprintf.c` 默认把
  `disable_kprintf_output` 置真，`kprintf()` 立即返回。实测不带时是 `D0K1`——
  后端、路由、发送门都正确，却一个字符都没有。
- 一个映射同时服务 `PE_kputc -> serial_putc_crlf -> uart_putc` 和
  `console_write -> cons_ops[SERIAL_CONS_OPS]`；`serial_console_enabled = TRUE;
  cons_ops_index = SERIAL_CONS_OPS;` 是直接路由，因为本板没有别的控制台，
  而 `switch_to_serial_console()` 只在该标志已置时动作。
- panic 屏清屏后从顶部重画、写满即冻结，保证原因可读；但 `panic_screen` 因 `__TEXT`
  填充不足仍关闭（见“固件与启动”）。

### 完成条件

- 已知画面以正确几何与颜色出现，随后用户态呈现与背光可控。

### 当前范围

- 只有内核态帧缓冲控制台；没有用户态显示栈、没有背光控制。

### 下一步

- 显示栈在共享缓存与 launchd 通过后再接。

### 证据

- `source`: [console-framebuffer.patch。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/patches/xnu/console-framebuffer.patch)
- `device`: [HANDOFF 记录 “kprintf initialized”、D0K1 实测与路由机制。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Revision: `80c1fb9`.

## 输入

`planned`

### 硬件与依赖

- 触摸控制器未最终确定：官方内核 DTB 合并后同时出现 `synaptics-s3706`（i2c 0x20）
  与 `synaptics-s3908`（0x4B）候选。

### 配置

- 未配置。

### 操作步骤

- 无。

### 开发经验

- 不猜测：控制器型号必须由真机 I2C 扫描或官方 DTS 的 status 确认后再写驱动。

### 完成条件

- 触摸映射到显示、多指 ID 稳定、抬起事件到达，按键产生预期 HID 报告。

### 当前范围

- 未选型，未接驱动。

### 下一步

- 在 Android 侧确认实际触摸芯片与 I2C 地址。

### 证据

- `source`: [RECON.md 的硬件清单把两项标为“未确定”。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/RECON.md)

## GPU

`planned`

### 硬件与依赖

- Adreno 650（SM8250-AC）；本分支未接 GPU 组件。

### 配置

- `CONFIG_XNU_NATIVE_ADRENO` 未开。

### 开发经验

- 无（本分支不涉及）。

### 完成条件

- GPU 提交完成、映射/fence 正确、已知图像渲染、选定的 Metal 客户端呈现。

### 当前范围

- 未开始。

### 下一步

- 共享缓存与 launchd 通过后再接。

### 证据

- 无。

## 网络

`planned`

### 硬件与依赖

- 未调查。

### 配置

- 无。

### 开发经验

- 无。

### 完成条件

- 扫描、关联、地址配置与持续收发通过。

### 当前范围

- 未开始。

### 下一步

- 先确认 Wi-Fi 模组型号与固件来源。

### 证据

- 无。

## 音频

`planned`

### 硬件与依赖

- 未调查。

### 配置

- 无。

### 开发经验

- 无。

### 完成条件

- 每条声明路由按选定格式完成播放/采集并正确处理启停。

### 当前范围

- 未开始。

### 下一步

- 先确认 ADSP/GPR 拓扑。

### 证据

- 无。

## 电源

`planned`

### 硬件与依赖

- 本板没有 `ApplePMGRNub` provider；AMFI 会因此走 bare-metal 分支并在
  `ConfigurationSettings.cpp:152` panic “AMFI: No PMGR?”。

### 配置

- `[adt.defaults.u32] vmm-present = 1` 让 AMFI 读 `kern.hv_vmm_present` 并跳过 PMGR 查询。
- 这是诊断开关，不是免费的：MobileGestalt 会对整个系统回答 `IsVirtualDevice`，
  代价包括背光走 `VMBLControl`、QuartzCore 半浮点呈现（需 `ca-fb-8bit=1`）、
  Wi-Fi 从 `/chosen/mac-address-wifi0` 读能力、MobileGestalt 首启缓存到 Data 卷。
- 真正的修法是实现 `ShengPlatformPower` 等价的 `ApplePMGRNub` 并提供 `sheng-pmgr=2`，
  然后删掉这个键。

### 操作步骤

- 无（只有诊断绕过，没有真实电源驱动）。

### 开发经验

- 记录在 `docs/AMFI_PMGR.md`：机制、证据链、代价清单与延后的 PMGR 桥路线。
- 不能靠删 prelink 根绕过：依赖闭包会把 AMFI 拉回来。

### 完成条件

- 声明的电源控制与电池读数与观测一致；每个声称的睡眠/恢复转换恢复其依赖外设。

### 当前范围

- 只有 `vmm-present` 绕过；没有 PMGR 驱动、没有电池/充电/温控。

### 下一步

- 实现 PMGR 等价 provider，删 `vmm-present`。

### 证据

- `source`: [AMFI_PMGR.md 与 board.toml 中该键上方的完整代价注释。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/AMFI_PMGR.md)
- `device`: [HANDOFF 记录带该属性后越过 AMFI panic、停在预期的无根停止点。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Revision: `80c1fb9`.

## 镜像组装

`device-verified`

### 硬件与依赖

- boot 分区 96 MiB（100,663,296 字节）；payload FAT 卷里放 `kernel.macho` 与
  `kernel.macho.adt`，外加信任缓存、Data seed。

### 配置

- `[payload] size_mib = 64`（本分支）；`volume = "BITRAESP"`；`loader = "firmware"`；
  `timeout = 3`；`dram_size = "0x300000000"`。
- 信任缓存来自本板 IPSW 成员：`Firmware/096-04088-077.dmg.trustcache`（2759 个模块）在前，
  `Firmware/096-04666-078.dmg.trustcache`（61 个）在后，bundle sha256 `d29198a3…`。
- Data seed 32 MiB，sha256 `5fd2f356…`。

### 操作步骤

- 上面“配置/操作步骤”的构建序列；`unixnu bootimg` 用 `--fd` 与 `--dtb` 打包 Android boot image。

### 开发经验

- kernel 与 prelink 成功：30 个组件、65,319 条绑定。
- `payload.json` 必须记录 `trust_cache_sha256`；为 `null` 的镜像会在 launchd 处 panic。
- `payload.json` 的 `hardware_tested` 字段只是构建元数据，不代表真机结论。

### 完成条件

- 内核与 prelink 成功，payload 含全部声明输入，boot image 符合 bootloader 格式且不超过分区。

### 当前范围

- 64 MiB 的 payload 余量足够；Data seed 扩容或 GPU addon 加入后需要重新核对 96 MiB 上限。

### 下一步

- 每次构建后用 `payload.json` 与 `boot.img` 的实际大小核对余量。

### 证据

- `source`: [board.toml 的 [payload]/[bootimg.image] 段。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/board.toml)
- `source`: [bitra_defconfig 的 force-load 归档与信任缓存说明。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/configs/bitra_defconfig)

## 诊断

`device-verified`

### 硬件与依赖

- 无串口；日志走帧缓冲控制台。早期启动只有入口探针色带与 PSCI reset 时延可用。

### 配置

- `serial=3 debug=0x14e -enable_kprintf_spam`；`native-ufs-diagnostics=1`；
  `fbcon-spin=<n>`、`fbcon-slow=0` 调控制台节奏。
- 用户态路径用探针分类：BSD syscall 返回处、mach trap 派发处、`ast_taken_user`、
  `thread_block_reason`、`vm_fault_enter`、`proc_exit`。

### 操作步骤

- 快速迭代：编辑 `.cache/xnu-work` 后用 `scripts/dev-fast-kernel.sh` 重编，热路径约 50 s；
  改 patch 文件会让 `patches.py` 看到新 sha256，删 `.cache/xnu-work` 重来，约 260 s。
- 构建崩溃的恢复：删 `out/.../ios-obj` 下 0 字节 `*.json` 与 `*.tmp`，或删
  `startup.o.json` 强制 bootstrap，再不行删 `xnu-inputs.json` 重新准备。

### 开发经验

- `scripts/dev-export-patch.sh` 对多文件补丁是坏的：它追加而不是替换，生成重复的
  `--- a/` 段。用 `git show HEAD:<path>` 加 `diff -u` 生成。
- 探针有开销：在 `thread_block_reason` 这类调度核心路径上打印会改变时序，必须限流。
- 探针预算要够：48 条时 `294 -> 12` 恰好在末尾，误判为“停住”；提到 400 才看到后面的
  `mach 10` 与 `EXIT`。

### 完成条件

- 每个声称的里程碑都有可复现命令、对应的源码/镜像修订与可访问的结果。

### 当前范围

- 没有持久化日志通道；结论以屏摄与 panic 文本为准。

### 下一步

- 把关键启动日志落到持久化通道，减少“屏幕看不清”导致的重复实验。

### 证据

- `source`: [BUILD_LOOP.md / BUILD_RUNBOOK.md 记录快速循环与崩溃恢复。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/BUILD_LOOP.md)
- `source`: [PRINCIPLES.md 的探针方法论（syscall/mach trap/AST/阻塞/缺页/退出）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/PRINCIPLES.md)
- `device`: [HANDOFF 的 launchd 退出链：syscall 74/294、mach 10、EXIT status 0。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Neo2/blob/80c1fb9/docs/HANDOFF.md) Revision: `80c1fb9`.

---

## 与 `ufs-alioth` 分支的关系

- `ufs-alioth`（已终止实验）：把 `ShengUfs` 换成同 SoC 的
  `FFT-infra/NativeUfs-alioth@355d174c`；两次 SMMU 拒绝已定位并修复，但上机验证仍无法启动，
  分支关闭，后续在本分支继续。
- 本分支（`main`）：上游 SM8550 `ShengUfs` + `native-ufs-stream` 参数，存储链路已
  `device-verified`，停在 dyld 共享缓存。
- 两分支共享固件、ADT、显示控制台、CPU/内存配置；**不可互换**的是
  `local-drivers/ShengUfs/` 整个驱动、`SmmuTakeover.h`、`feeds.toml` 的 `ShengUfs` 段、
  `board.toml` 的 `native-ufs-stream2`、`scripts/prelink-storage-bindings.json` 的
  `io_media_metaclass`。