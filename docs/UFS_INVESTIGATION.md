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
