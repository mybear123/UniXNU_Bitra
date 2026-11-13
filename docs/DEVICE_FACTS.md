# bitra 真机取证记录

设备：realme GT Neo2，`RMX3370` / `RE5473`（国行），`RMX3370_11_A.03`，Android 11。
取证方式：Windows `adb.exe`（`C:\AdbExecutable\adb.exe`），MagiskSU 提权（`su -c`），
时间 2026-11-13。设备序列号与 `unique_chip_id` 不入库。

## 身份

| 项 | 值 | 命令 |
|---|---|---|
| 型号 | `RMX3370` | `getprop ro.product.model` |
| 设备代号 | `RE5473` | `getprop ro.product.device` |
| 版本 | `RMX3370_11_A.03`（Android 11） | `getprop ro.build.display.id` |
| SoC ID | `356` | `cat /sys/devices/soc0/soc_id` |
| SoC 名 | `SM8250_AC` | `cat /sys/devices/soc0/machine` |
| DDR 类型 | LPDDR5（`ddr_device_type = 0x07`） | 厂商 DTB |

`soc_id 356` = `0x164`，与 Mu-Silicium `bitra.dts` 的 `qcom,msm-id = <0x164 0x20001>`
及本仓库 `[payload.adt] chip_id = "164"` 一致。

## 内存

| 项 | 值 | 命令 |
|---|---|---|
| MemTotal | `11790156 kB`（11.24 GiB） | `cat /proc/meminfo` |
| SwapTotal | `4194300 kB`（zram0，4 GiB） | 同上 |
| 结论 | **12 GiB 机型**，DRAM 基址 `0x80000000`，长度 `0x300000000` | — |

## 存储（GPT，`/dev/block/sda`）

`sgdisk --print /dev/block/sda`：62056448 扇区，4096/4096 字节，236.7 GiB，
首个可用扇区 6，最后一个 62056442。

| # | 起始扇区 | 结束扇区 | 名称 |
|---|---|---|---|
| 1 | 6 | 7 | ssd |
| 2 | 8 | 8199 | persist |
| 3 | 8200 | 8455 | misc |
| 4 | 8456 | 8583 | keystore |
| 5 | 8584 | 8711 | frp |
| 6 | 8712 | 123399 | cache |
| 7 | 123400 | 127495 | metadata |
| 8 | 127496 | 160263 | vm-system |
| 9 | 160264 | 193031 | rawdump |
| 10 | 193032 | 2683399 | super（9.5 GiB，动态分区） |
| 11 | **2683400** | **62056442** | **userdata（226.5 GiB）** |

→ `board.toml [userdata]`: `first_lba = 0x28f208`, `last_lba = 0x3b2e7fa`, `lba_bytes = 4096`。

注意 `super` 是动态分区容器，Android 的 boot/system/vendor 都在里面，因此没有独立的
boot/system 分区项；而 `vbmeta` 也未出现在 GPT 中（A/B 槽位为 `false`，`ro.boot.slot_suffix` 为空）。

## 触摸

| 项 | 值 |
|---|---|
| 控制器 | **Synaptics S3908** |
| 总线 | i2c-7（`a94000.i2c`），地址 `0x4b` |
| 驱动 | `syna-tcm` |
| 固件 | `tp/21619/FW_S3908_SAMSUNG.img` |
| 输入节点 | `/dev/input/event1`，名称 `touchpanel` |
| 坐标范围 | X `0..8639`，Y `0..19199`（10 点 `ABS_MT_SLOT 0..9`） |

证据（`dmesg`）：

```
[TP]touchpanel: tp_fw_update_work: fw_name = tp/21619/FW_S3908_SAMSUNG.img
syna-tcm 7-004b: Falling back to syfs fallback for: tp/21619/FW_S3908_SAMSUNG.img
ueventd: firmware: loading 'tp/21619/FW_S3908_SAMSUNG.img' for
         '/devices/platform/soc/a94000.i2c/i2c-7/7-004b/firmware/...'
```

`getevent -pl` 显示单一 `touchpanel` 设备（event1）+ `touchpanel_kpd`（event2，按键）。
**DTB 里同时存在的 `synaptics-s3706 @ 0x20` 未被使用**，那是同批 DTSI 里的其它机型变体。

## 面板

| 项 | 值 |
|---|---|
| 节点 | `/proc/device-tree/soc/qcom,mdss_mdp@ae00000/qcom,mdss_dsi_oppo21619samsung_ams662zs01_1080_2400_cmd_dvt` |
| 面板 | 三星 **AMS662ZS01**，1080x2400，cmd 模式 |
| 变体 | **DVT**（非基础版、非 `dvt-id13`） |
| 分辨率 | `1080x2400`（`wm size` 与 DRM modes 一致） |
| 刷新率 | 60/90/120 Hz（DRM modes: 120、138.333、90） |
| 密度 | 480 |

DRM 卡片：`card0-DSI-1`，modes 为 `1080x2400x120x133333x0cmd`、`1080x2400x120x138333x0cmd`、
`1080x2400x90x138333x0cmd`。

## 其它外设（未接入，仅记录）

| 项 | 值 |
|---|---|
| 音频功放 | TFA98xx ×2（i2c 0x34、0x35） |
| 马达 | AW8697（`aw8697_container_update: base_addr=0x800`） |
| 按键 | `gpio-keys`（音量±）、`qpnp_pon`（电源） |
| 电池 | `charge_full_design 4370000` µAh，`voltage_now 4078000` µV |
| PCIe | 3 个 root complex（`1c00000`/`1c08000`/`1c10000`） |
| UFS | `ufshc@1d84000` + `ufsphy@1d87000`（与 SM8250 通用一致） |

## 取证命令清单

```sh
A=/mnt/c/AdbExecutable/adb.exe
$A shell getprop ro.product.model
$A shell getprop ro.build.display.id
$A shell 'cat /sys/devices/soc0/soc_id /sys/devices/soc0/machine'
$A shell 'su -c "head -1 /proc/meminfo"'
$A shell 'su -c "sgdisk --print /dev/block/sda"'
$A shell 'su -c "dmesg | grep -iE \"synaptics|s3908|TP\" "'
$A shell 'getevent -pl'
$A shell 'wm size; wm density'
$A shell 'su -c "find /proc/device-tree -name \"*ams662*\" "'
```
