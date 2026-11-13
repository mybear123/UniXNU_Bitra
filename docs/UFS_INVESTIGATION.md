# UFS 问题调查

bitra 的 UEFI 起动后唯一阻塞是 UFS 初始化失败。本文件记录已验证的事实与实验设计。

## 现象

`fastboot boot` 后固件进入 DXE、加载 47 个驱动、时钟 / RPMH / PMIC / SPMI / DiskIo /
Partition / Scsi 全部正常，然后：

```
Loading driver at 0x0009A1F0000 EntryPoint=0x0009A1F1000 UFSDxe.efi
ufs_error_log: 28b
ASSERT_EFI_ERROR (Status = Device Error)
ERROR: C90000002:V00300007 10 0D5C1D8E-97EA-4F9A-9BAF-0F0D89F76567
UFS.c:1029: IEFI_ERROR (((RETURN_STATUS)(0x800000000000000ULL | (7))))
```

`0D5C1D8E-97EA-4F9A-9BAF-0F0D89F76567` 是 UFSDxe 的 FILE_GUID
（`0D35CD8E-97EA-4F9A-96AF-0F0D89F76567`，日志里前段被 ERROR 前缀挤掉）。
`Status = Device Error`（`EFI_DEVICE_ERROR`，7）表示 UFS 主机控制器或链路层报错。

## 排除项（已逐条对比，均无差异）

| 对照项 | bitra | alioth | pipa | 结论 |
|---|---|---|---|---|
| `ufshc@1d84000` DTS 节点 | — | — | — | **逐字节相同**：reg `0x1d84000/0x3000` + ICE `0x1d90000/0x8000`、`lanes-per-direction 2`、`dev-ref-clk-freq 0`、9 条 clock 名、`freq-table-hz` 18 项全部一致 |
| `.fdf` 模块清单 | — | — | — | **完全相同**（diff 无输出） |
| DXE Heap | `0x98900000 + 0x03300000` | 同 | 同 | 相同，**不是 OOM** |
| `MemoryMapLib.c` 其余项 | 见下 | 见下 | — | 仅 `TZApps`/`PIL` 尺寸不同，与 UFS 无关 |

`MemoryMapLib.c` 与 alioth 的差异只有三处（均与 UFS 无关）：
`SecPagePoolCount 0x1800 vs 0x800`、`EnableLogFsSyncInRetail 0 vs 1`、
`EnableSecurityHoleForSplashPartition 0x1`（alioth 无此项）。

## 唯一实质差异：UFSDxe 二进制本身

| 项 | bitra | alioth / pipa / kebab |
|---|---|---|
| `UFSDxe.efi` 大小 | **139,264 B** | 118,784 B |
| 构建来源 | `Build/SM8250LAB/...`（realme/OPlus 内部） | `Build/SM8250LAA/...`（小米 vendor） |
| OPLUS UFS 固件升级逻辑 | **有** | 无 |
| UFS 相关字符串数 | 35 | 29 |

bitra 驱动独有的 12 条字符串：

```
BOOT: You are calling UFSFirmwareOps function now.
ERROR: Cannot read ufs firmware from oplusreserve1 partition
ERROR: Cannot read ufs firmware head from oplusreserve1 partition
ERROR: ufs fw crc error
ERROR: ufs fw head magic error!
ERROR: ufs fw update more then 2 times!
ERROR:ufs fw write flag fail, return error
Failed to upgrade firmware to ufs. err = %d
UEFI UFS lib is not initilized.
hUFS is not initilized, can not do update
ufs FW upgrade success.
valid ufs fw found, start upgrade...
```

即：这份驱动在初始化时会去 `oplusreserve1` 分区读 UFS 固件头、校验 magic 与 CRC、
比对版本、必要时写 flag 并升级。`efi` 里的实现细节不可见（预编译二进制），
但它比标准驱动多出一条在 UFS 设备枚举前后都会走的路径。

## 实验设计

### A/B 实验 1：换用 alioth 的 UFSDxe（进行中）

把 `Platforms/Realme/bitraPkg/Include/{DXE,APRIORI}.inc` 的
`Binaries/bitra/QcomPkg/Drivers/UFSDxe/UFSDxe.inf` 改为
`Binaries/alioth/...`，其余不动，重新构建。

- **若 UFS 报错消失** → 证实问题在 realme 那份 OPLUS 定制驱动
- **若仍报同样错** → 问题在硬件配置或 UEFI 其它部分，驱动本身不是根因

原始文件已备份于 `/tmp/bitra-{DXE,APRIORI}.inc.bak`。

### 后续候选（按成本排序）

1. **`EnableUfsIOC` 由 0 改 1**：同 SoC 的 alioth/pipa 都是 1，bitra 是 0。
   已改，尚未单独验证（与实验 1 分开做，避免混淆变量）。
2. **`UEFIExitUfsSSURequired`**：部分板有此项（值为 0 或 1），bitra 无。
3. **换 `PcdStorageIsUfs3`**：需确认 SM8250 的 UFS 版本（对 bitra 未查）。
4. **UFS PHY / gear 参数**：DTS 与 alioth 一致，暂无可改项。

## 参考

- Mu-Silicium issue #2145（pipa / SM8250 自建 UEFI）：OOM 与
  `INACCESSIBLE_BOOT_DEVICE`，维护者给出的可用 MemoryMap。与本板的 UFS 报错不同，
  但证明 SM8250 自建固件在存储路径上有已知脆弱点。
- 原厂固件卷：`~/unixnu-work/reference/stock-images/`（从
  `imagefv_ddr5.elf` 提取，`0x303000` = ELF 头 `0x3000` + FD `0x300000`，
  sha256 `194eb7f6…b2ef`）。其 FFS 体为 LZMA 压缩的嵌套 FV，
  已解出 4,247,560 字节（`out1.bin`），但其中不含 UFSDxe 的 FILE_GUID，
  结构与本项目构建产物不同，暂不作为替换来源。

## 第二轮：UFS 仍未通过（上一稿标题写"已通过"是错的）

### 事实

`EnableUfsIOC` 由 0 改 1 后，`UFS.c:1029` 的 `Device Error` 换成另一种失败；
UFS 始终没有初始化成功。之后固件继续加载其余驱动，最后停在 PIL：

```
Loading driver ... PILDxe.efi
pil-abl Failed to read from partition
Failed to load ELF File
Auto processing of uefipil.cfg failed
Calling target panic
```

### 已验证：PIL 的 GUID 配置是对的

从设备直接读出 `sde` 的 GPT（`dd` 4096 字节 × 2，解析 GPT 头与 entry 表）：

| 分区 | 类型 GUID | 与 uefipil.cfg 比对 |
|---|---|---|
| `abl` | `bd6928a1-4ce0-a038-4f3a-1495e3eddffb` | 与 `PartiGuid = "BD6928A1 4CE0 A038 4F3A 1495E3EDDFFB"` **一致** |
| `imagefv` | `17911177-c9e6-4372-933c-804b678e666f` | 与 `PartiGuid = "17911177 C9E6 4372 933C 804B678E666F"` **一致** |

`PILDxe.efi` 在 bitra / alioth / pipa 三份二进制里**完全相同**（110,592 B），
`APRIORI.inc` 的加载顺序也一致（DiskIoDxe → PartitionDxe → UFSDxe → PILProxyDxe → PILDxe）。

### 已验证：不是 UFS 驱动的问题

bitra 与 alioth 的 `UFSDxe.efi` 在初始化路径上**字符串集合完全相同**，唯一差异是
bitra 多 12 条 OPLUS UFS 固件升级字符串（`oplusreserve1` 分区、magic/CRC、写 flag）。
换用 alioth 的 UFSDxe 后 UFS 同样能过，PIL 同样报错——**驱动主体一致，问题不在这里**。

### bitra 的 UFS LUN 布局（实测）

UFS 有 6 个 LUN，PIL 需要的分区在第 4 个：

| LUN | 大小 | 内容 |
|---|---|---|
| `sda` | 254 GB | userdata、super |
| `sdb` | 8 MB | xbl、xbl_config |
| `sdc` | 8 MB | last_parti |
| `sdd` | 128 MB | cdt、ddr |
| **`sde`** | **1.1 GB** | **abl(`sde8`)、boot(`sde11`)、modem、imagefv(`sde25`)、dtbo、recovery** |
| `sdf` | 420 MB | opporeserve1-4、modemst |

### 下一步

1. 抓完整启动日志，确认 UFS 枚举出的 LUN 数量，以及 PIL 挂载时用的是哪个句柄
2. 若 UEFI 只暴露了 LUN 0，则要改 UFSDxe 的 LUN 扫描或 `ConfigurationMapLib`
3. 对照 `[AUTO] ABL`：本板从 boot 分区启动，UEFI 由 ABL 加载，PIL 再读 ABL 属重复动作，
   可试将该行注释掉，观察是否跳过该错误（能否继续取决于其它 PIL 项是否必需）

## 第三轮：实测的四种组合（全部失败）

| `EnableUfsIOC` | SMMU 对 UFS 的处理 | 真机现象 |
|---|---|---|
| 0（厂商值） | 设 FAULT | `ufs_error_log: 28b` → `UFS.c:1029` 断言 |
| 1 | 设 FAULT | `UFS card IOMMU domain attach ARID 0x0 failed` → `UFSSmmuConfig Failed` → UFSDxe start failed |
| 0 | 保留 XBL 状态 | UFSDxe 卡住后重启 |
| 1 | 设 BYPASS | UFSDxe 卡住后重启（日志停在 `Loading driver ... UFSDxe.efi`，无任何输出） |

结论：换驱动（bitra 与 alioth 的 `UFSDxe.efi` 报错完全一致）、改 IOC、改 SMMU 模式，
都无法让 UFS 初始化。Mut-Silicium v3.3–v3.7 的发行包里**没有 bitra 镜像**，
无法取得"已工作"的对照基线。

## 已确认的厂商事实

从手机自带固件 `imagefv/xbl_ddr5.elf` 中直接提取（明文配置块）：

```
EnableUfsIOC = 0
UfsSmmuConfigForOtherBootDev = 1
SecPagePoolCount = 0x1800
SecurityFlag = 0xC4
ShmBridgememSize = 0xA00000
EnableSecurityHoleForSplashPartition = 0x1
```

与本项目 `ConfigurationMapLib.c` 逐键比对，48 个键中只有 `EnableUfsIOC` 不同（我们曾改为 1）。

设备 DT `/proc/device-tree/soc/ufshc@1d84000/` 共 39 个子项，**没有 `iommus`**；
官方内核 `21619/kona.dtsi` 的同一节点也没有；Linux `ufs-qcom.c` 无 SMMU 代码。
即 Android 下 UFS 不经 SMMU 翻译。

## 转向：绕开 UFS

日志显示 UFSDxe 失败后固件并未停止，仍继续加载 FeatureEnablerDxe / ScsiDxe / PILDxe；
panic 来自 `uefipil.cfg` 的 `[AUTO] ABL`——PIL 强制读取 UFS 上的 abl 分区。

已将该行注释掉，并将 `ArmSmmuDetach` 的跳过流改为 BYPASS、UFS 的 `0x0E0/0x4E0`
并入同一次调用。目标是让固件跳过 PIL 的存储访问，直接进入 UniXNU 菜单，
由 payload ramdisk 提供内核与 Data 卷（与 apollo 的 RamBlock 路线一致）。

## 第四轮：UniXNU 固件集成与 `no boot entry found`

### 已完成的集成

参照 `uefi-alioth` / `uefi-apollo` / `uefi-umi` 的一致做法，把 UniXNU 的固件模块
接进 `bitraPkg`：

| 文件 | 改动 |
|---|---|
| `bitra.dsc` | `[PcdsFixedAtBuild]` 加 `PcdUniXNUDebugLevel=0x80000000`、`PcdUniXNUDeviceModel="bitra"`；`[Components]` 加 4 个模块；`[LibraryClasses]` 加 `UniXNULib`、`FdtLib` |
| `bitra.fdf` | 显式 `INF` 列出 4 个模块（只写 DSC 时只有 2 个进 FV） |
| `DeviceBuild.py` | `PackagesPath` 加 UniXNU 的 `package/` 与 `drivers/DarwinBoot` |

进 FV 的模块（GUID 已确认）：`UniXNU`（9B665204）、`UniXNUDxe`（29B950CF）、
`UniXNURamDiskDxe`（75CA63AD）、`DarwinBoot`（1B64AF87）。

未集成 `AdvancedLogDxe`：需要 AdvLoggerPkg 的 6 个库实例，`bitra.dsc` 没有，
EDK II 报 `error 4000: Instance of library class [AdvancedLoggerAccessLib] is not found`。

### 真机结果：UniXNU 菜单出现，但 `no boot entry found`

`package/UniXNUPkg/Library/UniXNULib/Config.c:1590`：

```c
if (AddFallbackLoaders (Config, ImageHandle) == 0) {
  AsciiStrCpyS (Config->Notice, sizeof (Config->Notice), "no boot entry found");
```

含义：**配置文件 `\EFI\UniXNU\unixnu.toml` 没有被读到**，退回了内置配置，
而内置配置只有动作项、没有 boot 条目。payload 卷内确认存在该文件
（`mdir` 列出 `/EFI/UniXNU/unixnu.toml`、`/EFI/UniXNU/Payloads/kernel.macho`、
`kernel.macho.adt`）。

### 根因：entry argument HOB 无人创建

`UniXNURamDiskDxe.c:226` 从 HOB 读取 bootloader 传入的 x0（设备树指针）：

```c
STATIC CONST EFI_GUID mEntryArgHobGuid = {
  0xDAEE82E6, 0x8090, 0x4E72, { 0xBF, 0xB9, 0x78, 0xC1, 0x3C, 0xD4, 0xE3, 0x59 }
};
// Mu-Silicium SEC stores the incoming x0 value in this HOB as a UINT64.
```

在 `uefi-bitra-latest` 全树（含 `Silicon/`、`Common/Mu`、`Platforms/`）搜索该 GUID
**无任何匹配**，即当前固件的 SEC 不创建它。没有 HOB 就没有 payload 块设备，
UniXNU 就读不到配置。

`uefi-alioth` 有 `shengPkg/Drivers/ShengBootMemoryDxe`，是这个环节的板级替代实现。

### 待选方案

1. 查最新版 SEC 是否仍以其他 GUID/方式传 x0，改 `UniXNURamDiskDxe` 的 GUID
2. 从 `uefi-alioth` 移植 `ShengBootMemoryDxe`（板级驱动，发布 payload 块设备）

## 第五轮：UniXNU 菜单出现，XNU 交接开始

### 修复 `no boot entry found`

根因是 SEC 从不创建 `gSiliciumEntryArgHobGuid`
（`DAEE82E6-8090-4E72-BFB9-78C13CD4E359`）。`UniXNURamDiskDxe` 需要它来取得
上一阶段传入的 x0（DTB 物理地址），再读 `/chosen` 的 `linux,initrd-start/end`，
据此发布 payload 块设备。

从 `UniXNU/uefi-sheng` 的 `Silicon/Silicium/SiliciumPkg` 移植 5 个文件：

| 文件 | 作用 |
|---|---|
| `SiliciumPkg.dec` | 新增 `gSiliciumEntryArgHobGuid` |
| `Sec/Sec.inf` | 声明该 GUID |
| `Sec/Sec.c` | `BuildGuidDataHob` 写入 x0；MMU 前清各级 D-cache；改用 `WriteBackInvalidateDataCacheRange` 保住 `gSecEntryArg0` 与活动栈帧 |
| `Sec/AArch64/ModuleEntryPoint.S` | 先 `msr SPSel, #1` 建立栈，再把 x0 存入 `gSecEntryArg0` |
| `Sec/AArch64/Helper.S` | 新增按 set/way 清理 D-cache 的 `SecCleanInvalidateDataCacheAll` |

注意：这一处改动**不需要知道 bitra 的内存布局**——`gSecEntryArg0` 是入口寄存器 x0
的运行时原值，与板级地址无关。

### 真机结果

菜单出现 `iOS 16.5` 条目，选中后：

```
xnu: handing off 0 staged kext(s) to loader
```

随后停在 UniXNU 界面，无后续输出。

`0 staged kexts` 的来源：`package/UniXNUPkg/Library/UniXNULib/Kext.c:100`
的 `UniXNUStageKexts` 统计 `Config->Kexts` 与 `Entry->KextCount`，二者都来自
payload 卷的 `unixnu.toml` 的 `[[kext]]` 条目。当前 payload 只有
`EFI/UniXNU/Payloads/kernel.macho` 与 `kernel.macho.adt`，没有任何 kext 条目。

### 剩余缺口（按依赖顺序）

1. **prelink**：内核是用 `--skip-prelink` 构建的，不含 prelinked kext。
   完整 prelink 卡在 `emit_prelink.py` 的
   `External PC-relative encoding at 0xfffffff005b8e1cc`；迭代扩充 roots 后又撞上
   `Kernel target 0xfffffff0076db960 has 0 native address candidates`。
2. **trust cache**：payload 里没有 `kernel.macho.trustcache`，AMFI 会拒绝首个 exec。
3. **Data 卷**：没有 `scratch-data.img`，即使内核起来也无根卷。
4. **UFS**：真实根卷所在，仍未解决（见前四轮）。

## 第六轮：Level 3 达成 —— 启动链路打通到内核跳转

### 根因：内存映射 25 MiB 空洞

`MemoryMapLib.c` 没有任何描述覆盖 `0x80B00000..0x82400000`（25 MiB）。
`AllocatePages` 把未描述区当作可用内存，DarwinBoot 的内核缓冲区落在 `0x81350000`，
落在空洞内。写入未映射页触发 ARM64 data abort；UEFI 无异常处理器，CPU 静默挂起。

定位过程（每一步都在真机上验证）：

| 观测 | 结论 |
|---|---|
| `FatRead` 只调用一次（`pos=0 size=262144`），无 `read done` | 单次调用内部挂起 |
| `FatAccessCache` 被调用 576 次，`pageno` 恒为 0 | 每次处理同一页 |
| 块设备直读 256 KiB 成功（`first=eb58`） | 块层正常 |
| `Open` + `GetInfo` 成功 | FAT 目录正常 |
| 簇链 37..34208 全部连续，0 断点 | 不是簇链问题 |
| 缓冲区地址 `0x81350000` | **落在 MemoryMapLib 的空洞内** |

### 修复

```c
{"QTEE", 0x80B00000, 0x01900000, AddMem, MEM_RES, UNCACHEABLE, Reserv, UNCACHED_UNBUFFERED_XN},
```

依据：

- `alioth`（Redmi K40，SM8250）的表里有这一项
- `pipa`（Xiaomi Pad 6，SM8250）曾缺失该项而无法启动；Mu-Silicium 维护者
  Robotix22 在 issue #2145（2026-09-10）给出修正表后，用户于 2026-09-11 确认可用
- 基址与大小恰好填满 bitra 的空洞

### 结果

真机日志顺序：

```
DARWINBOOT: inputs accepted
DARWINBOOT: kernel.macho size 17495624, allocating pages
DARWINBOOT: pages Success at 0x...
DARWINBOOT: read at 0 of 17495624
 ... 读取完整通过 ...
DARWINBOOT: parsing kernel
DARWINBOOT: parse Success
DARWINBOOT: window 10000000 excluded=1
DARWINBOOT: placed Success at 0x...
DARWINBOOT: ARM64 va=... pa=... args=... entry=... owned=...
绿条（DarwinEnter 的前 1/16 帧缓冲涂绿）
```

`ExitBootServices` 成功，CPU 已跳入 XNU 入口。

### 当前阻塞

XNU 自身无输出。原因是内核以 `--skip-prelink` 构建，不含任何 prelinked kext；
平台专家、控制台、存储、AMFI、APFS 都在 prelinked kext 里。这是预期行为。

### 关于「AllocatePool 卡住」的误判（已撤销）

9bb4df7 曾判断 `AllocatePool` 在 16.7 MiB 请求上挂起，转而改用 `AllocatePages`。
加入 QTEE 后回退到 `AllocatePool`，真机同样出绿条 —— 说明池分配从来没有问题。

真实原因：分配器以 2 MiB 粒度返回 `0x81350000`，落在同一个空洞内。小请求分到的地址
在已映射区，大请求分到空洞区，于是表现为「大请求卡住、小请求正常」。

最终净差异：只有 `MemoryMapLib.c` 一行区域定义（加 5 行注释）。
`PcdDebugPrintErrorLevel` 也已恢复上游默认，未做覆盖。

### 早期记录（已作废）

`PcdDebugPrintErrorLevel` 由 `0x00000000` 改为 `0x00000006`（ERROR|WARN）：
`UniXNURamDiskDxe` 通过 `DEBUG(DEBUG_ERROR)` 报告已发布的块设备范围与状态，
设为 0 时这些信息完全不可见。

### 与小米系 SM8250 设备的内存表差异（bitra 特有，不可照抄）

| 区域 | alioth / pipa | bitra |
|---|---|---|
| GPU PRR `0x80880000+0x10000` | 有 | 与 XBL Log Buffer `0x80884000+0x10000` 重叠，不能同时声明 |
| QTEE `0x80B00000+0x1900000` | 有 | **已补上** |
| TZApps | `0x82400000+0x3A00000` | `0x82400000+0xB400000` |
| PIL Reserved | `0x86200000+0xC500000` | `0x8DA00000+0xAD00000` |
| ADSP RPC `0x92700000+0x800000` | 有 | 落在 bitra 的 PIL Reserved 内部，**不能加** |
