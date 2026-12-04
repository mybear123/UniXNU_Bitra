# realme GT Neo2（bitra）— UniXNU 移植记录（`ufs-alioth` 实验分支）

[mybear123/UniXNU_Bitra_realme_GT_Ne2](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2) · 分支 `ufs-alioth` · `da4fd57`

本仓库是 **realme GT Neo2**（设备代号 `bitra`，国内型号 `RMX3370`/`RE5473`，欧版 `RE879AL1`）
的 UniXNU 设备仓库。SoC 为高通 **SM8250-AC**（骁龙 870，4×Cortex-A77 + 4×Cortex-A55），
目标系统 **iOS 16.5 (20F66)**（`iPhone10,3` / d22ap 还原镜像）。

本分支是一次**存储驱动换底座**的实验：把 `main` 上的 SM8550 版 `ShengUfs` 换成同 SoC 的
社区驱动 `FFT-infra/NativeUfs-alioth`，攻击 SMMU stream 接管。除存储外，其余各层与
`main` 相同（`main` 已实测到 launchd 进入用户态，停在 dyld 共享缓存）。

**当前进展一句话**：新驱动已编入并两次上机；两次 SMMU 拒绝都已定位到同一条规则
（SMMUv2 的 FAULT S2CR 不携带 context bank 归属），改动分别在冲突检测和共享计数两处；
第二次启动的 panic 已由第三处（共享计数）修复，**该修复尚未经过真机启动验证**。

| 部分 | 状态 |
| --- | --- |
| [配置](#configuration) | `implemented` |
| [固件与启动](#firmware) | `implemented` |
| [CPU 与中断](#cpu) | `implemented` |
| [内存与 DMA](#memory) | `implemented` |
| [存储与根卷](#storage) | `implemented`（未 device-verified） |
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

- SM8250-AC（骁龙 870），GICv3 + ARM 架构定时器；UFS 3.1 主控 `ufshc@1d84000`，PHY `0x1d87000`，中断 SPI `0x109`。
- 目标 OS：iOS 16.5 (20F66)，IPSW sha256 `c1091c40…`、6,165,698,198 字节；iOS profile 来自 `iPhone10,3`。
- SoC 支持：`Pistachio-Project/UniXNU-sm8250-common@13f1d873`。选它的原因见“开发经验”。
- UFS 驱动：`FFT-infra/NativeUfs-alioth@355d174c`（社区维护的 SM8250 UFS 驱动），以
  `local.toml` 的 `[local] drivers = "local-drivers"` 让仓库内副本优先于 `feeds.toml` 的源。
- 固件：`uefi-bitra-latest`（Mu-Silicium `v4.1-30-g27c8ff61`），FD 3 MiB @ `0x9FC00000`。

### 配置

- `board.toml` 为 schema_version 2：`name = "bitra"`、`soc = "SM8250"`、`soc_source = "sm8250"`、
  `os_profile = "ios-16.5-20F66"`、`kit = "bitra"`。
- `[components] include` 为十项启动集合；`[kernel] patch_series` 依次为 `soc:`、`os:`、`device:`
  三个系列（arch 系列已由 OS profile 逐条点名，重复列出会被解析器拒绝）。
- `feeds.toml` 增补两个 `[[source]]`：`ShengUfs` → `FFT-infra/NativeUfs-alioth@355d174c`，
  `RamBlock` → `UniXNU/RamBlock@00a6e5dd`。
- `configs/bitra_defconfig` 与 `main` 的差异只有一处：切换驱动时误删了四个 owner 配置项，
  见“当前范围”。
- `[userdata]` 来自真机 GPT：`first_lba = 0x28f208`、`last_lba = 0x3b2e7fa`、4 KiB 扇区，
  OS / Cryptex1,SystemOS 两个窗口。
- 启动参数（`[payload] kernel_args`）：

  ```
  -v serial=3 debug=0x14e -enable_kprintf_spam amfi_get_out_of_my_way=1
  native-ufs-root=1 native-ufs-stream=0xe0 native-ufs-stream2=0x4e0
  native-ufs-diagnostics=1 rd=md0-ramblock
  ```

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

- `--trust-cache` 必须显式传入：`[payload] trust_cache` 这个键没有代码读取，漏掉它
  `payload.json` 会记录 `trust_cache_sha256: null`，AMFI 以
  `unsuitable CT policy 0 for this platform/device` 拒绝 launchd。
- `JOBS=4` 是硬约束；`-j8`/`-j16` 会拖死主机。构建期间不要运行 git。
- 刷机走 Windows 侧 fastboot（WSL 看不到设备）：镜像拷到 `/mnt/c/bitra-flash/`，用
  `/mnt/c/AdbExecutable/fastboot.exe flash boot <img>` 后 `reboot`。boot 分区 96 MiB。

### 开发经验

- SoC 源三选一，不是随便挑的：`FFT-infra` 的两个 XNU 补丁写于 xnu-10063，套到本板的
  xnu-8796 在 `osfmk/kern/thread_group.c:1332` 失败；`ht94911` 只有 ArmCpu，没有补丁也没有
  ADT 命名；`Pistachio` 是 iOS 16 能应用的那份，且 DTSI 带驱动要匹配的 ADT 名字。
- profile 合并是递归字典合并、列表整体替换：`board.toml` 的 `config_fragments`、
  `patch_series`、`archives` 都是最终列表，不是在 profile 上追加。
- `components.toml` 里没有组件点名 `ios-16.5-20F66`；`ArmCpu` 与 `ArmDTPlatform` 照样能编能跑，
  `GopFramebuffer` 不能（`OSValueObject unused1` 字段），所以本板的帧缓冲控制台是自带的
  `console-framebuffer.patch`，不是组件。
- `unixnu` 的 devicetree 生成器需要一处本地修改（让 `[adt.chosen.manifest-properties]` 可配置），
  该修改在 UniXNU checkout 里，不在本仓库，换机器会丢。见“当前范围”。

### 完成条件

- `unixnu status --json` 解析出四份 profile、非空补丁顺序，并显示 `ShengUfs` 解析到本仓库副本。
- 编译树链接的 `ShengUfs` 与 `feeds.toml`/`local-drivers` 指向的源码一致。

### 当前范围

- `porting.toml` 仍是模板（`name = "example"`、全部 `planned`），尚未改为本板的真实记录；
  本 README 暂时承担记录职责。
- `configs/bitra_defconfig` 在切换 fork 时误删了四个配置项，`main` 与 alioth 官方 defconfig
  都有：

  ```
  CONFIG_XNU_OWNER_BOOT_MANIFEST=y
  CONFIG_XNU_OWNER_ROOT_VOLUME_UUID="97A3EB1A-5218-4936-BC85-9574EC2C8CC9"
  CONFIG_XNU_OWNER_DATA_MOUNT=y
  CONFIG_XNU_OWNER_DATA_VOLUME_UUID="6DCCF70A-6FD6-403E-ACED-95313CD7CBB8"
  ```

  恢复前必须先确认它们与 `native-ufs-root=1` 的 SHNGROOT 路线不冲突；且本分支的
  `patches/xnu/owner-systemos-mount.patch` 已把 manifest UUID 从配置项改成硬编码
  `04769D26-2CA0-4825-B443-E2E5F88300F2`，两项要一起改。
- `unixnu` devicetree 生成器的本地修改不在仓库内，是复现性的已知缺口。

### 下一步

- 先跑只读基线：加 `native-ufs-probe=7`（调用 `NativeUfs::inspectSmmu`，只读打印 SMMU 状态），
  确认 bitra 自己的 stream/S2CR 布局，而不是继续用 alioth 的值。
- 恢复上述四个配置项并重新对齐 SystemOS 补丁的 manifest UUID。

### 证据

- `source`: [board.toml，含十项组件、UFS 窗口、kernel_args 与 ADT 注入值。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/board.toml)
- `source`: [feeds.toml，两条新增 source 与选 Pistachio 的实测理由。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/feeds.toml)
- `source`: [local.toml 让 local-drivers 优先于 feeds.toml。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/local.toml)

## 固件与启动

`implemented`

组件: `DarwinBoot`.

### 硬件与依赖

- `uefi-bitra-latest` 是 Mu-Silicium 的 bitra 平台包；FD 窗口 `0x9FC00000 + 0x300000`
  来自其 `Resources/Configs/bitra.toml [uefi_fd]`。
- 真机 boot 分区 96 MiB（`fastboot getvar partition-size:boot` = `0x6000000`）。

### 配置

- `[firmware]`：`config = "bitra"`、`dsc = Platforms/Realme/bitraPkg/bitra.dsc`、
  `fd = Build/bitraPkg/{target}_CLANGPDB/FV/SILICIUM_UEFI.fd`，补丁为 Mu-Silicium v3.7 自带的
  `Auth-Service.patch`、`Timer.patch`、`Usb-Bus.patch`。
- `[bootimg.image]` 按本机 stock boot.img 的头部取值：header v1、base 0、kernel `0x8000`、
  ramdisk `0x1000000`、tags `0x100`、page 4096、gzip。
- `[payload] size_mib = 92`（本分支从 64 提到 92，为 Data seed 与信任缓存留空间）。

### 操作步骤

- 固件由 `unixnu build firmware --uefi <uefi checkout>` 构建；`bootimg` 用 `--fd` 与 `--dtb`
  打包。`Resources/DTBs/bitra.dtb` 实测 1,175,368 字节。

### 开发经验

- 固件的缺省值会让 stock ABL 拒绝启动镜像：UniXNU 默认 header v1/tags `0x1e00000`，本机 ABL
  回答 `Failed to load/authenticate boot image: Load Error`；改成 board 自己的 v1 几何后通过。
- 内存表有两个必须由固件声明的保留区：`QTEE`（`0x80B00000..0x82400000` 的 25 MiB 洞）和
  `XBL AOP`（`0x80700000`）。前者未声明时内核缓冲区落在 `0x81350000`，一次未映射写直接把
  机器停住。
- 绿条只表示 DarwinBoot 交棒完成。入口探针在 MMU 关闭时画蓝条、开启前画品红条；
  实测绿+蓝+品红，说明入口代码已跑到 MMU 打开前。
- `CONFIG_XNU_DT_PANIC_REGION=y` 必须开：否则 `PE_create_console()` 会无条件写
  BCM2837 的 `0x3c0fc000`，执行在“ARM: before PE_create_console”停住再不返回。

### 完成条件

- FD 为 `0x300000` 字节，菜单列出 `iOS 16.5`，payload 卷可读，DarwinBoot 把内核、DTB、
  帧缓冲与命令行交给 XNU。

### 当前范围

- `panic_screen` 关闭：panic 屏需要 `0xa2f` 字节 `__TEXT` 填充，只剩 `0xa00`
  （“the padding ends at 0xfffffff0073faff0”），生成器拒绝。
- 本机没有可用串口，固件/内核日志只能走帧缓冲控制台；早期（控制台建立前）只能靠探针色带
  与 PSCI reset 时延判断进度。

### 下一步

- 保持 uefi-bitra 的 pin 不变；任何固件改动都要重新核对 FD 大小与内存描述符。

### 证据

- `source`: [board.toml 的 [firmware]/[bootimg]/[payload] 段与每条注释里的实测依据。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/board.toml)
- `device`: [HANDOFF 记录了 FD 3 MiB、菜单、交棒日志与入口探针的结论。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/HANDOFF.md) Command: `./unixnu bootimg ... --fd .../SILICIUM_UEFI.fd --dtb .../bitra.dtb; fastboot flash boot; fastboot reboot` Revision: `da4fd57`.

## CPU 与中断

`implemented`

组件: `ArmCpu`.

### 硬件与依赖

- 八核：cpu0-3 Cortex-A55，cpu4-7 Cortex-A77；GICv3 + ARM 架构定时器，由 `ArmCpu` 组件驱动。
- 本板 DTS 是标准 `arm,gic-v3` 节点，不带 prexpert 查找需要的 `"master"` 属性。

### 配置

- `[components] include` 选中 `ArmCpu`；`dts/bitra.dts` 描述八核与内存。
- 启动参数不含 sheng 的 SMP 开关，本板走组件的默认路径。

### 操作步骤

- 正常构建内核后启动；CPU 起不来时第一处可见现象是 panic 或控制台停在 early init。

### 开发经验

- 启动日志里的 `pe_arm_map_interrupt_controller: failed to find the interrupt-controller`
  是预期现象：prexpert 的查找要求 `"master"` 属性，SM8550 的 DTSI 也这么写。
  `ArmCpu` 自己映射 distributor 与 redistributor，控制台随后正常工作。
- 能走到 launchd 本身就证明 GICv3、架构定时器、IPI 与 PSCI 路径在八核上可用；
  但本板尚未单独记录每核 timer/IPI 计数，因此状态记 `implemented` 而非 `device-verified`。

### 完成条件

- 每个启用的 CPU 到达入口检查点，timer/IPI 在该核上工作。

### 当前范围

- 没有 per-core 计数器证据；单核/多核对比实验未做。

### 下一步

- 下一次启动时同时在控制台记录各核 timer/IPI 计数，补上 `device-verified` 的条件。

### 证据

- `source`: [dts/bitra.dts（八核、内存、UFS 节点）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/dts/bitra.dts)
- `device`: [HANDOFF 记录 GIC 查找告警为预期、ArmCpu 自行映射控制器。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/HANDOFF.md) Revision: `da4fd57`.

## 内存与 DMA

`implemented`

### 硬件与依赖

- DRAM 12 GiB，基址 `0x80000000`（`/proc/meminfo` MemTotal 11,790,156 kB），`[payload] dram_size = 0x300000000`。
- 本板内存图被 TZApps/PIL/显示保留区切碎；apps-SMMU 在 `0x15000000`，由 XNU 的 UFS 驱动接管。
- 显示保留区 `0x9C000000 + 0x2400000`；payload 卷与 kernel window 在 UEFI 内存图里分配。

### 配置

- `[payload.adt] owned_memory_size = "0x10000000"`（256 MiB，DarwinBoot 的 `WINDOW_SIZE`；
  属性校验器拒绝更小的值）。
- `owned_memory_excluded_ranges = 64`：本板拿不到 256 MiB 连续段（实测 16 MiB `AllocatePages`
  立即成功返回 `0x81400000`，32 MiB 永远失败），排除表让 DarwinBoot 走 `AllocateSpan` 路径，
  只分配窗口头部，剩余交给最终内存图。
- `[adt.chosen.u32] vmm-present = 1`（AMFI 的 PMGR 分支，见“电源”）。

### 操作步骤

- 构建 payload 后从 `kernel.macho.adt` 读回 `/chosen` 与内存属性；启动时控制台打印帧缓冲与窗口信息。

### 开发经验

- 排除表是本板启动的前提，不是优化：没有它，窗口分配在碎片化的内存图上失败，表现为
  DarwinBoot 停在 “NO WINDOW”。
- UFS 的 SMMU 接管是 XNU 侧行为：apps-SMMU 的 stream/S2CR 由 `NativeUfs` 规划，
  本分支的 SMMU 细节见“存储与根卷”。

### 完成条件

- 每个交接区域都有归属，DMA 引擎按文档的缓存策略访问到分配范围。

### 当前范围

- DMA 只经 UFS 验证过；GPU SMMU 未接。

### 下一步

- UFS 起来后记录内存窗口实际落点与 SMMU 事务，再谈 GPU SMMU。

### 证据

- `source`: [board.toml 的 [payload]/[payload.adt] 段（256 MiB 窗口、排除表、实测 16/32 MiB 对比）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/board.toml)
- `source`: [dts/bitra.dts 的单段 DRAM 描述。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/dts/bitra.dts)

## 存储与根卷

`implemented`（代码就绪，尚未通过启动验证）

组件: `ShengUfs`, `VirtioMmioBlock`, `VerifiedRoot`, `RamBlock`.

### 硬件与依赖

- UFS 3.1 主控 `0x1d84000`（`0x3000`）、PHY `0x1d87000`、中断 SPI `0x109`；
  根卷在 `userdata`（GPT 第 11 项，`0x28f208..0x3b2e7fa`）。
- 驱动换为 `FFT-infra/NativeUfs-alioth@355d174c`：同 SoC 的社区驱动，带
  `native-ufs-stream` / `native-ufs-stream2` 两个参数；上游 `UniXNU/ShengUfs` 是 SM8550 驱动，
  stream 硬编码 `0x60`。
- fork 的 `renameWholeUserdataThread` 把 provider 转成 `IOMedia`，这个类内核不导出；
  本板用自己的 kernelcache 测出 `IOMedia::metaClass = 0xfffffff007a052e8`，写进
  `scripts/prelink-storage-bindings.json`。测量方法见 `scripts/measure-io-media-metaclass.py`：
  按 vtable 槽位提取，191 个槽中 156 个与内核导出匹配，kext 自有槽止于 190。

### 配置

- `CONFIG_XNU_NATIVE_UFS=y`、`CONFIG_XNU_NATIVE_CS_HASH_CACHE=y`、
  `CONFIG_XNU_OWNER_CACHE_MOUNT/STARTUP/UNION_SYSTEMOS=y`、
  `CONFIG_XNU_OWNER_CACHE_VOLUME_UUID="556915A0-…"`、
  `CONFIG_XNU_OWNER_ROOT_AUDIT/TRUST=y`、`CONFIG_XNU_SOURCE_STORAGE=y`。
- `CONFIG_XNU_EXTRA_LD_ARCHIVES` 强制加载三个归档：`libStorageBindings.a`、
  `libVerifiedRoot.a`、`libVirtioMmioBlock.a`。`build-xnu-4k-baseline.sh` 没有给
  storage-bindings 留槽，`kern_exec.c` 的两个 owner 钩子又在 verified 分支里，所以必须 force-load。
- `CONFIG_XNU_NATIVE_RAM_BLOCK` 未开：RamBlock 需要 `native_ufs_store_write_cached` 与
  `ml_static_mfree_prepare`，fork 与本 kernel 都不提供；用 weak stub 补是没依据的绕过，已弃用。
- 两个 SMMU stream：`native-ufs-stream=0xe0`（SM8250 的 UFS host）、
  `native-ufs-stream2=0x4e0`。**后者抄自 alioth 的 board.toml，bitra 上零实测。**

### 操作步骤

- 构建后刷入，屏上读 `NativeUfs: start …` 与 panic 文本；`native-ufs-diagnostics=1`
  让 root 准备失败时打印完整阶段表。
- 只读基线：加 `native-ufs-probe=7`，触发 `NativeUfs::inspectSmmu`（`NativeUfs.cpp:909`），
  不写 SMMU，只打印 IDR/SMR/S2CR/CBAR/CBA2R/SCTLR 与两个 stream 的 `safe=` 判定。

### 开发经验

**第一轮启动（`boot-ufs-alioth-01.img`，kernel `e5d56d08`）**

```
NativeUfs: start provider=device probe=0 root=1 whole-root=0 stream=00e0 stream2=0000
panic: UFS ROOT FAILURE: conflicting UFS stream mapping
stage=SMMU planning result=e00002d8
smmu smr=800000e0 s2cr=00000000 cbar=00000000
SMMU slot=3 id1=6000004a
```

原因：`planUfsSmmuBank` 的冲突判定写成 `((s2cr >> 16) & 3) == 0 && (s2cr & 255) == p.bank`。
`p.bank` 从高往低选，而 `s2cr = 0` 的低字节读作 bank 0，于是 `ourBank = false`；
槽位 3 的 `smr = 0x800000e0` 正好匹配本板 stream，`!ourBank` 分支就报冲突。

SMMUv2 S2CR 的 bit[17:16] 是 `0 FAULT / 1 TRANSLATE / 2 BYPASS`。本板把真实的 BYPASS
读回成 FAULT 编码，未用槽位还留着 stale CBNDX（UniXNU `docs/devices/alioth.md:237` 记录
`0x000203ff`，CBNDX 0xff），所以 FAULT 条目的 bank 字节**不携带归属信息**，只有 TRANSLATE
条目才拥有 bank（`alioth.md:240`；bank 0 不可达的测量见 `alioth.md:251`）。
修改：冲突判定改为 `type == 1` 才算占用。

**第二轮启动（`boot-ufs-alioth-02.img`，kernel `a8a600db`，sha256 `82b5f151…`）**

```
NativeUfs: start provider=platform probe=0 root=1 whole-root=0 stream=00e0 stream2=04e0
panic: NATIVE_UFS dual stream reuse refused: UFS context is shared
  sid=00e0 slot=3 bank=0 refs=4 smr=800000e0 s2cr=00000000
  cbar=00000000 cba2r=00000000 sctlr=00000000
  where=start probe=0 root=1 @NativeUfs.cpp:298
```

同一规则的第二个落点：`reuseUfsSmmuStream` 用 `((s2cr >> 16) & 3) == 0 && (s2cr & 255) == r.bank`
统计共享该 context bank 的条目。`r.bank` 来自本板自己的条目（`s2cr = 0` → bank 0），
每个未用槽位也读 `s2cr = 0`，四个槽位全被算到 bank 0 上，于是拒绝。日志同时证明 bank 0
从未初始化：`cbar=0 cba2r=0 sctlr=0`。

修改：只统计 `type == 1` 且 bank 字节匹配的条目，并把判定从 `!= 1` 改成 `> 1`
（调用方自己的匹配就是待复用的那一个）。这处修复当前在工作树中，**尚未提交、尚未启动验证**。

### 完成条件

- 主控、时钟、链路与 SMMU 事实与板级清单一致；SCSI 容量、GPT 与已知块读正确；
- OS/SystemOS 窗口不越出 userdata；配置的卷挂载且 launchd 启动。

### 当前范围

- `native-ufs-stream2=0x4e0` 是 alioth 的值，bitra 未测；可能在下一轮以另一种 SMMU 拒绝出现。
- 第三处修复（共享计数）未上机；前两轮都在 `start` 阶段被拒绝，驱动器尚未跑过任何一次
  块读。
- 四个 owner 配置项缺失（见“配置/当前范围”），Data 卷与 boot-manifest 路线暂不可用。

### 下一步

1. 先跑 `native-ufs-probe=7` 取 bitra 自己的 SMMU 基线，再决定 `stream2` 的值。
2. 刷入第三处修复的图像，确认 `dual stream reuse` 消失并进入块读。
3. 成功后恢复四个 owner 配置项，对齐 SystemOS 补丁的硬编码 manifest UUID。

### 证据

- `source`: [SmmuTakeover.h 的冲突判定与共享计数（含两轮 panic 原文注释）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/local-drivers/ShengUfs/SmmuTakeover.h)
- `source`: [LOCAL_CHANGES.md 记录相对 fork pin 的全部改动。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/local-drivers/ShengUfs/LOCAL_CHANGES.md)
- `source`: [measure-io-media-metaclass.py 与测得的 0xfffffff007a052e8。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/scripts/measure-io-media-metaclass.py)
- `device`: [两轮启动的 panic 原文与根因分析，见 ALIOTH-PIVOT 第 4 节。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/ALIOTH-PIVOT.md) Command: `fastboot flash boot boot-ufs-alioth-01.img; fastboot reboot` then `boot-ufs-alioth-02.img` Revision: `da4fd57`.

## 显示

`implemented`

组件: `GopFramebuffer`（仅配置；实际控制台是本仓库补丁）.

### 硬件与依赖

- 面板 1080×2400×32；帧缓冲由固件交出，位于显示保留区 `0x9C000000 + 0x2400000`。
- 上游 `GopFramebuffer` 组件不兼容本 OS profile（`OSValueObject unused1`），因此控制台不走组件。

### 配置

- `patches/xnu/console-framebuffer.patch` 改三个文件：`pexpert/arm/protos.h` 加
  `SERIAL_FBCON=0x20`，`pexpert/arm/pe_serial.c` 实现帧缓冲后端、强制路由、节奏与 panic 冻结，
  `osfmk/kdp/kdp_udp.c` 在没有真实 UART 时跳过串口 KDP。

### 操作步骤

- 正常启动，屏上应出现逐字可读的 kprintf 输出。`fbcon-spin=<n>` 调字符节奏。

### 开发经验

- `serial=3` 是路由开关：没有 `SERIALMODE_OUTPUT`，`arm_init.c` 不会调用
  `switch_to_serial_console()`，所有 kprintf 落到 `PE_create_console` 的缓冲区，
  而该缓冲区随后被清零（本板没有 `0x3C0FC000` 的 CRBT/CMSH/UNFK magic）。这是“屏幕变黑
  但一个字都不画”的原因。
- DEVELOPMENT 构建必须带 `-enable_kprintf_spam`：`pe_kprintf.c` 默认把
  `disable_kprintf_output` 置真，`kprintf()` 立即返回。实测不带时是 `D0K1`——后端、路由、
  发送门都正确，却一个字符都没有。
- 一个映射同时服务 `PE_kputc -> serial_putc_crlf -> uart_putc` 和
  `console_write -> cons_ops[SERIAL_CONS_OPS]`；`serial_console_enabled = TRUE;
  cons_ops_index = SERIAL_CONS_OPS;` 是直接路由，因为本板没有别的控制台，而
  `switch_to_serial_console()` 只在该标志已置时动作。
- panic 屏清屏后从顶部重画、写满即冻结，保证原因可读；但 `panic_screen` 因 `__TEXT` 填充
  不足仍关闭（见“固件与启动”）。

### 完成条件

- 已知画面以正确几何与颜色出现，随后用户态呈现与背光可控。

### 当前范围

- 只有内核态帧缓冲控制台；没有用户态显示栈、没有背光控制。

### 下一步

- 显示栈在存储与 launchd 通过后再接。

### 证据

- `source`: [console-framebuffer.patch。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/patches/xnu/console-framebuffer.patch)
- `device`: [HANDOFF 记录 “kprintf initialized”、D0K1 实测与路由机制。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/HANDOFF.md) Revision: `da4fd57`.

## 输入

`planned`

### 硬件与依赖

- 触摸控制器未最终确定：官方内核 DTB 合并后同时出现 `synaptics-s3706`（i2c 0x20）与
  `synaptics-s3908`（0x4B）候选。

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

- `source`: [RECON.md 的硬件清单把两项标为“未确定”。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/RECON.md)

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

- 存储与 launchd 通过后再接。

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

### 开发经验

- 记录在 `docs/AMFI_PMGR.md`：机制、证据链、代价清单与延后的 PMGR 桥路线。
- 不能靠删 prelink 根绕过：依赖闭包会把 AMFI 拉回来。

### 完成条件

- 声明的电源控制与电池读数与观测一致；每个声称的睡眠/恢复转换恢复其依赖外设。

### 当前范围

- 只有 `vmm-present` 绕过；没有真实 PMGR 驱动、没有电池/充电/温控。

### 下一步

- 实现 PMGR 等价 provider，删 `vmm-present`。

### 证据

- `source`: [AMFI_PMGR.md 与 board.toml 中该键上方的完整代价注释。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/AMFI_PMGR.md)

## 镜像组装

`device-verified`

### 硬件与依赖

- boot 分区 96 MiB（100,663,296 字节）；payload FAT 卷里放 `kernel.macho` 与
  `kernel.macho.adt`，外加信任缓存、Data seed。

### 配置

- `[payload] size_mib = 92`；`volume = "BITRAESP"`；`loader = "firmware"`；`timeout = 3`。
- `--data-ramdisk seed/data-seed.dbr`（32 MiB APFS seed，sha256 `5fd2f356…`，
  卷 `OwnerData 6DCCF70A-…`）。
- 信任缓存来自本板 IPSW 成员：`Firmware/096-04088-077.dmg.trustcache`（2759 个模块）在前，
  `Firmware/096-04666-078.dmg.trustcache`（61 个）在后，bundle sha256 `d29198a3…`。

### 操作步骤

- 上面“配置/操作步骤”的构建序列；`unixnu bootimg` 用 `--fd` 与 `--dtb` 打包 Android boot image。

### 开发经验

- 本分支最近一次构建：`payload.img` 96,468,992 字节（92 MiB 整）、`boot.img` 98,852,864 字节
  （约 94.3 MiB，小于 96 MiB 分区），payload sha256 `d4c30de5…`，kernel `a8a600db…`。
- `payload.json` 必须记录 `trust_cache_sha256`；为 `null` 的镜像会在 launchd 处 panic。
- `hardware_tested` 字段只是构建元数据，不代表真机结论。

### 完成条件

- 内核与 prelink 成功，payload 含全部声明输入，boot image 符合 bootloader 格式且不超过分区。

### 当前范围

- 92 MiB 的 payload 已接近 96 MiB 分区上限；再加 Data seed 扩容或 GPU addon 就要重新算。

### 下一步

- 每次提交后用 `payload.json` 与 `boot.img` 的实际大小核对余量。

### 证据

- `source`: [board.toml 的 [payload]/[bootimg.image] 段。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/board.toml)
- `host`: [最近一次构建的 payload.json：92 MiB、kernel a8a600db、trust cache d29198a3。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/HANDOFF.md) Command: `./unixnu build payload ... --trust-cache ... --data-ramdisk ...; ./unixnu bootimg ...` Revision: `da4fd57`.

## 诊断

`device-verified`

### 硬件与依赖

- 无串口；日志走帧缓冲控制台。早期启动只有入口探针色带与 PSCI reset 时延可用。

### 配置

- `serial=3 debug=0x14e -enable_kprintf_spam`；`native-ufs-diagnostics=1`；
  `native-ufs-probe=<n>` 为只读 SMMU 观察。
- `fbcon-spin=<n>`、`fbcon-slow=0` 调控制台节奏。

### 操作步骤

- 快速迭代：编辑 `.cache/xnu-work` 后用 `scripts/dev-fast-kernel.sh` 重编，热路径约 50 s；
  改 patch 文件会让 `patches.py` 看到新 sha256，删 `.cache/xnu-work` 重来，约 260 s。
- 构建崩溃的恢复：删 `out/.../ios-obj` 下 0 字节 `*.json` 与 `*.tmp`，或删
  `startup.o.json` 强制 bootstrap，再不行删 `xnu-inputs.json` 重新准备。

### 开发经验

- `scripts/dev-export-patch.sh` 对多文件补丁是坏的：它追加而不是替换，生成重复的
  `--- a/` 段。用 `git show HEAD:<path>` 加 `diff -u` 生成。
- 崩溃的典型症状是 `archive-NN-*.log` 里 `JSONDecodeError`，或一个本来干净的补丁
  “does not apply”；先按上面的顺序清缓存，别重编。
- UFS 的两轮失败都靠 `native-ufs-diagnostics=1` 的完整阶段表定位，而不是猜。

### 完成条件

- 每个声称的里程碑都有可复现命令、对应的源码/镜像修订与可访问的结果。

### 当前范围

- 没有持久化日志（TWRP 读取方案未接入本分支）；每次结论以屏摄与 panic 文本为准。

### 下一步

- 把关键启动日志落到持久化通道，减少“屏幕看不清”导致的重复实验。

### 证据

- `source`: [BUILD_LOOP.md / BUILD_RUNBOOK.md 记录快速循环与崩溃恢复。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/BUILD_LOOP.md)
- `source`: [PRINCIPLES.md 的探针方法论（syscall/mach trap/AST/阻塞/缺页/退出）。](https://github.com/mybear123/UniXNU_Bitra_realme_GT_Ne2/blob/da4fd57/docs/PRINCIPLES.md)

---

## 与 `main` 分支的关系

- `main`（`80c1fb9`）：上游 SM8550 `ShengUfs`，已实测到 launchd 进入用户态、停在 dyld
  共享缓存。存储、根挂载、AMFI 均通。
- 本分支只替换存储驱动与 SMMU 接管逻辑；固件、ADT、显示控制台、CPU/内存配置沿用 `main`
  的实测结论。
- 不可互换的部分：`local-drivers/ShengUfs/` 整个驱动、`SmmuTakeover.h`、`feeds.toml` 的
  `ShengUfs` 段、`board.toml` 的 `native-ufs-stream2`、`scripts/prelink-storage-bindings.json`
  的 `io_media_metaclass`，以及 fork 独有的 `WholeUserdataDisk.h`/`WholeUserdataRoot.h`/
  `DpuWindow.h`/`NativeUfsBsdRoot*`。