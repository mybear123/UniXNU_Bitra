# 转向 UniXNU-alioth 的完整记录

分支 `ufs-alioth`。压缩上下文后**先读 `docs/PRINCIPLES.md`，再读本文件**。

---

## 一、为什么要转向

### 根本原因

我们的 UFS 驱动来自 `UniXNU/ShengUfs`（或基于它的本地副本 `99d8bcd`），**那是 SM8550 的驱动**。

上游把 apps-SMMU stream 硬编码为 `0x60`（sheng/SM8550 的值），而 **SM8250 走 `0xe0` / `0x4e0`**，
所以 `SMR[6]`/`S2CR[6]` 写入读不回，bring-up 直接 panic：

```
NATIVE_UFS SMMU: SMMU stream mapping readback idx=06 bank=73 cba2r=1 @NativeUfs.cpp:426
```

我们的本地副本（`local-drivers/ShengUfs`）只加了 `native-ufs-stream` 这一个参数来绕开，
**但底座仍然是 SM8550 的驱动**。用户明确指出这是 launchd 卡 exit 的根因：

> 我真气笑了 tm upstream 的 shengufs 是 sm8550 的 之前造成的 launchd 卡 exit 问题 已经卡我们一个晚上了

### alioth 是什么

`FFT-infra/NativeUfs-alioth` —— **红米 K40 / POCO F3（alioth，SM8250-AC）的社区驱动**，
官方文档《驱动仓库》里登记为社区驱动。与我们**同 SoC**。

它的设备仓库 `FFT-infra/UniXNU-alioth` **已跑到锁屏界面**：

> UFS root with `launchd` as PID 1, a stable lock screen, touch input and a published GPU device
> driving the staged Metal accelerator.

### 已 clone 到本地（持久）

```
~/unixnu-work/reference/UniXNU-alioth     (6.1 MB)
~/unixnu-work/reference/NativeUfs-alioth  (844 KB)
```

**不要在 /tmp 里分析，会随死机丢失。**

---

## 二、alioth 与我们的关键差异

### 2.1 驱动功能差异（实测的启动参数对比）

| 仅 fork 有 | 作用 |
| --- | --- |
| `native-ufs-stream` / `stream2` | **SM8250 的 SMMU stream 配置**（`0xe0` / `0x4e0`）。这是我们必须换驱动的直接原因 |
| `native-ufs-verify` | 额外校验读路径 |
| `native-ufs-whole-userdata-root` | HFS whole-userdata 根卷模式 |
| `ufsrw` | 允许写 |

| 仅上游有 | 说明 |
| --- | --- |
| `sheng-dpu` / `sheng-dpu-scanout` | sheng（平板）的 DPU 显示通道 |
| `sheng-wifi` / `sheng-wifi-attr` | sheng 的 Wi-Fi 固件加载 |

即 fork **去掉了平板专属逻辑，换成了 SM8250 的 stream 配置**。

### 2.2 `whole-userdata` 是什么（重要，别误解）

代码事实（`NativeUfs.cpp:1583`）：

> The ios-sweet whole-userdata root contract ... It exposes partition-relative 512-byte sectors
> and keeps every physical operation in 4 KiB units strictly inside GPT userdata.

`renameWholeUserdataThread` 把这个 whole-userdata 卷的 BSD 名字**强制改成 `ufsroot0`**，
并轮询 300 次验证（防止 `IOMediaBSDClient` 抢先赋名），以确保 `IOFindBSDRoot` 选中它。

**两种根卷方式互斥**（代码硬检查）：

```c
if (wholeUserdataRoot && (probe || rootMode)) {
    IOLog ("NativeUfs: native-ufs-whole-userdata-root conflicts with probe=%u root=%u\n", ...);
    return false;
}
```

| 方式 | 根卷来源 | 启动参数 |
| --- | --- | --- |
| 我们用 | SHNGROOT 窗口（OS / SystemOS 两个 IOMedia） | `native-ufs-root=1` |
| whole-userdata | 整个 userdata 分区作为单个 HFS 卷 | `native-ufs-whole-userdata-root=1` |

所以我们不开 `whole-userdata`——**不是因为可以随便删**，而是两条路互斥，我们走前者。

### 2.3 OS 版本差异（必须记住）

| 项 | alioth | bitra |
| --- | --- | --- |
| OS | **iPadOS 17.7.11 (21H461)** | **iOS 16.5 (20F66)** |
| kernelcache | `f18b4df8…` | `e6fa7559…` |
| boot 分区 | **192 MiB** (`0xC000000`) | **96 MiB** (`0x6000000`) |

**后果**：

- 绑定地址必须从**我们自己的** 20F66 kernelcache 测，不能用 alioth 的
- boot 分区只有一半，payload 最大 92 MiB（内容 85 MiB）
- iOS 16.5 的 AppleImage4 **要求** `/chosen/boot-manifest-hash`；iPadOS 17 不要求

---

## 三、`IOMedia::metaClass` 问题（本次解决的核心技术问题）

### 3.1 问题

alioth fork 的 `renameWholeUserdataThread` 用了 `OSDynamicCast(IOMedia, ...)`，
而上游用的是 `OSDynamicCast(IOService, ...)`。前者需要 `IOMedia::metaClass` 符号。

驱动一共需要 7 个元类，实测：

| 符号 | 内核里有？ |
| --- | --- |
| `IORegistryEntry::metaClass` | 有 |
| `IOPlatformExpertDevice::metaClass` | 有 |
| `OSData::metaClass` | 有 |
| `OSNumber::metaClass` | 有 |
| `OSString::metaClass` | 有 |
| `IOService::metaClass` | 有 |
| **`IOMedia::metaClass`** | **没有** |

`IOStorageFamily` kext **不导出自己的任何类**（alioth 的 `board.toml` 明写：
"IOStorageFamily is prelinked and exports none of them"），
所以地址必须像 `IOBlockStorageDevice` 那样**从预链 closure 测量**。

### 3.2 已排除的方案

**C 方案（拿 alioth 的现成绑定文件）——走不通**：

alioth 的 `board.toml` 引用 `scripts/data/native-storage-original-bindings.S`，但：

- 该文件**不在 alioth 仓库**（`scripts/data/` 目录根本不存在）
- 不在 `main` 或 `test` 分支
- 不在上游 `UniXNU` 的任何分支（全部分支已 `git fetch --all` 检查）

它是 alioth 本地未提交的产物。

### 3.3 采用的 A 方案：测量

新增 `scripts/measure-io-media-metaclass.py`（已提交）。

**测量链条**（全部可复现）：

1. 用 `refer/IOStorageFamily/IOMedia.cpp` 编译 reference 对象
   —— 与 `IOBlockStorageDevice` **完全相同的 recipe**（`IOPlatformExpert.cpo.json`）
2. 从 vtable 重定位提取 **191 个 slot 名**
3. 其中 **156 个** slot 名匹配 kernelcache 的导出符号（作为锚点）
4. 在 `__DATA_CONST`（`0xfffffff006c72c80`，23584 B）里扫描，找到 **3 个**候选 dispatch table
5. 用每个表 slot 7（`__ZNK7IOMedia12getMetaClassEv`）的 `adrp+add` 反解 metaclass
6. **用「kext-owned slot 的终值」区分**：

| address point | metaclass | kext-owned 终值 | 判定 |
| --- | --- | --- | --- |
| `0xfffffff006c75838` | `0x7a05298` | 179 | `IOStorage` 基类 |
| **`0xfffffff006c76520`** | **`0x7a052e8`** | **190** | **`IOMedia` 本体** |
| `0xfffffff006c77850` | `0x7a05360` | 159 | `IOMediaBSDClient` |

### 3.4 结果（实测值）

```
IOMedia::metaClass = 0xfffffff007a052e8  (unsld, kernelcache 里)
                   = 0xfffffff006a052e8  (slide -0x1000000 后，内核链接用)
```

**已写入两处**：

- `scripts/prelink-storage-bindings.json`：新增 `io_media_metaclass` 字段 + `io_media_notes` 说明
- `scripts/build-storage-bindings.py`：在生成 assembly 时输出 `__ZN7IOMedia9metaClassE`

**内核验证通过**：

```
fffffff006a051d0 A __ZN20IOBlockStorageDevice10gMetaClassE
fffffff006a052e8 A __ZN7IOMedia9metaClassE
```

---

## 四、当前分支状态（`ufs-alioth`）

### 4.1 已提交

`dc2cdbf` — `storage: switch to the SM8250 UFS fork and bind IOMedia::metaClass`

内容：

1. `feeds.toml` 把 ShengUfs 组件的源指向 `FFT-infra/NativeUfs-alioth@355d174c`；
   `local.toml` 不再用本地覆盖
2. RamBlock 源 pin 到 `00a6e5dd`（2026-11-12）
3. `scripts/measure-io-media-metaclass.py` 新增
4. `prelink-storage-bindings.json` + `build-storage-bindings.py` 加 `IOMedia::metaClass`
5. `board.toml` `size_mib` 64 → 92

### 4.2 构建产物

| 构建 | kernel.macho | 镜像 |
| --- | --- | --- |
| 01（fork 原样） | 55,742,464 B，`e5d56d08…` | `boot-ufs-alioth-01.img`，`7a5b0840…` |
| 02（+stream2 +SMMU 修复） | `a8a600db…` | `boot-ufs-alioth-02.img`，`82b5f151…` |

payload 92 MiB，data seed `5fd2f356…`，boot.img 98,852,864 B。

### 4.3 第一次刷机结果（boot-ufs-alioth-01.img）——已观察到

```
NativeUfs: start provider=device probe=0 root=1 whole-root=0 stream=00e0 stream2=0000
panic: UFS ROOT FAILURE: conflicting UFS stream mapping
  stage=SMMU planning result=e00002d8
  smmU smr=800000e0 s2cr=00000000 cbar=00000000    SMMU slot=3 id1=6000004a
  @NativeUfs.cpp:2015
```

**两个独立问题**，各自有依据：

1. **`stream2=0000`** —— 没传 `native-ufs-stream2`。alioth 的 `board.toml:474-475` 两个都传：
   ```
   "native-ufs-stream=0xe0",
   "native-ufs-stream2=0x4e0",
   ```
   已补。

2. **`conflicting UFS stream mapping`** —— fork 的 `SmmuTakeover.h` 判定有 bug：
   ```c
   bool ourBank = ((s2cr >> 16) & 3) == 0 && (s2cr & 255) == p.bank;
   ```
   `p.bank` 从高往低选（`banks - 1 - bankFromTop`），而 `s2cr = 0` 的低字节读作 bank 0，
   所以 `ourBank = false`。槽位 3 的 `smr = 0x800000e0` 正好匹配我们的 stream，于是
   `!ourBank` 分支报冲突。

   SMMUv2 S2CR 的 17:16 位是 `0 FAULT / 1 TRANSLATE / 2 BYPASS`，而**本板把真实的 BYPASS
   读回成 FAULT 编码**，且未用槽位留着 stale CBNDX（`docs/devices/alioth.md:239` 记录
   `0x000203ff` 的 CBNDX 是 0xff）。所以 FAULT 的 bank 字节**不携带归属信息**。

   修复与旧本地副本 `095010c` 同一规则：只有 TRANSLATE（`type == 1`）才算拥有 bank。

**实现方式**：`local-drivers/ShengUfs` 现在放的是 `NativeUfs-alioth@355d174c` 的完整副本
（290 行 `SmmuTakeover.h`），只改这一处，理由写进 `local-drivers/ShengUfs/LOCAL_CHANGES.md`。
`local.toml` 的 `drivers = "local-drivers"` 让这份副本优先于 `feeds.toml` 的源。

### 4.4 待验证（压缩前最后一个动作）

**已刷入 `boot-ufs-alioth-02.img`（sha256 `82b5f151…`，kernel `a8a600db…`）并重启，尚未看到屏幕结果。**

下一步就是：看屏幕，记录结果。可能的情况：

| 现象 | 含义 | 下一步 |
| --- | --- | --- |
| UFS 起来、root 挂载、launchd 不 exit | **重大突破** | 继续推进（Data 卷、共享缓存） |
| `NATIVE_UFS smmu: ...` 之类报错 | stream 配置不对 | 检查 `native-ufs-stream=0xe0` / `stream2=0x4e0` 是否传入 |
| panic 在 `IOMedia::metaClass` 相关 | 绑定地址错了 | 重新核对 3 个候选表 |
| 其它 | 记录 | 按探针方法论定位 |

---

## 五、当前 `bitra_defconfig` 的关键开关

```
CONFIG_XNU_NATIVE_UFS=y
CONFIG_XNU_OWNER_CACHE_MOUNT=y
CONFIG_XNU_OWNER_CACHE_STARTUP=y
CONFIG_XNU_OWNER_UNION_SYSTEMOS=y
CONFIG_XNU_OWNER_CACHE_VOLUME_UUID="556915A0-5005-4DE5-B3E4-6B489DBB4C1A"
CONFIG_XNU_OWNER_ROOT_AUDIT=y
CONFIG_XNU_OWNER_ROOT_TRUST=y
CONFIG_XNU_SOURCE_STORAGE=y
CONFIG_XNU_NATIVE_PAN=y
CONFIG_XNU_NATIVE_CS_HASH_CACHE=y
CONFIG_XNU_DT_PANIC_REGION=y
```

**关着的**（有原因）：

- `CONFIG_XNU_NATIVE_RAM_BLOCK` — RamBlock 需要 `native_ufs_store_write_cached` 与
  `ml_static_mfree_prepare`。前者 alioth fork 也没有，后者 xnu-8796 没有。曾试过写 weak
  LinkStubs 补上，属于**没有根据的绕过**，已弃用。alioth 的做法需要整套 fork。
- `CONFIG_XNU_OWNER_DATA_MOUNT` — 依赖 `BOOT_MANIFEST` 与 RamBlock 路径，见上

**`board.toml` 的 ADT 关键项**：

```
[adt.chosen.u32]
mix-n-match-prevention-status = 0    # elden 记录：必须 0，否则 Image4 因缺 manifest hash panic
[adt.chosen.bytes]
boot-manifest-hash = "ac4d75ac..."   # iOS 16.5 的 Image4 强制要求，必须预注入
system-volume-auth-blob = "0200..."  # 208 字节，从 096-04088-077.dmg.root_hash 解出
```

---

## 六、已查清的历史事实（不要重复调查）

### 6.1 已验证可行的部分（main 分支 `80c1fb9`）

| 层 | 状态 | 关键日志 |
| --- | --- | --- |
| UEFI (Mu-Silicium) | 通 | 菜单、payload 卷 |
| DarwinBoot 交棒 | 通 | `DARWINBOOT: ... owned=...` |
| 帧缓冲控制台 | 通 | `console-framebuffer.patch` |
| prelink | 通 | 30 组件、65,319 绑定 |
| UFS 根挂载 | 通 | `NativeUfs: published OS`、`BSD root: disk3s1` |
| APFS mountroot | 通 | `apfs: mountroot called!` |
| AMFI 接受 launchd/dyld | 通 | 无 `unsuitable CT policy` |
| SystemOS cryptex 挂载 | 通 | `disk1s1 ... SystemCryptex`、`vol-uuid: 556915A0…` |
| launchd 进入用户态 | 通 | `pid1 syscall 294 -> 12` |

### 6.2 launchd 为什么 exit（未解决）

**用户明确要求：不要再在这个方向加探针，换路线。**

已知（实测，非推断）：

```
pid1 syscall 74  mprotect              -> 0
pid1 mach 28     task_self_trap
pid1 mach 26     mach_reply_port
pid1 syscall 372 thread_selfid         -> 0
check_np: kr 1 (region empty，正常)
pid1 syscall 294 shared_region_check_np -> 12
pid1 mach 10     _kernelrpc_mach_vm_allocate_trap
   vm_allocate: enter target 0x203 size 0x41000 flags 0x3c000001
   vm_allocate: have task
pid1 EXIT exit_status 0
```

反汇编 dyld 的 PC（基址 `0x100600000`）：

| 偏移 | 符号 |
| --- | --- |
| `0x69418` | `dyld4::RuntimeState::appendInterposingTuples(...)_block_invoke_2` cold 路径 |
| `0x664cc` | `_AccelerateCrypto_SHA256_compress` |
| `0x44c00` | **`dyld4::Atlas::Mapper::map`**（共享缓存映射器）|
| `0x461b0` | **`dyld4::Atlas::ProcessSnapshot::removeImageAtAddress`** |

**已排除**：

- `dyld_flags` bit 3（skipIgnition）：设了和清掉，行为完全一样
- `DYLD_*` 环境变量注入：注入成功（`DYLDENV injected 8 vars`），dyld release 版不响应
- PAN：`-march=armv8.1-a` 确实进了 `pcb.o` 编译参数，PAN 代码已编入
- `/private/preboot/Cryptexes/OS` 挂载点：**该路径在 OS 卷不存在**（`7z` 证实
  `private/preboot` 是空目录，`System/Cryptexes/OS` 只是 35 字节符号链接指向它），
  挂载返回 ENOENT
- 内核能看到缓存文件：`owner cache file: ok ino 45` —— union **是对的**
- owner 链：`owner cache: err 0 auth 1 recheck 1 union 1 ro 1 mntst 0` 全部通过
- carrier：`accepts 0 rejects 0` —— `map_and_slide` 从未被调用

**官方对照**：`docs/devices/e5.md:384`

> original `/sbin/launchd` reaches libignition. It then fails Preboot lookup with entitlement
> error 1 and reports missing `/usr/lib/libSystem.B.dylib` / no dyld cache

### 6.3 已知的官方参考结论

| 来源 | 结论 |
| --- | --- |
| `dodge` | 跑通时 **"Ignition remains enabled"**；验收条件是 "cache header and init entry bytes match the originals" |
| `e5` | 设置 skipIgnition **之前**必须先检查 mounted graph 与 original cache header |
| `amethyst` | "Mounting SystemOS alone did not satisfy the **shared-region carrier policy**" |
| `nx769j` | iOS 16 系列需预注入 `boot-manifest-hash` + `mix-n-match-prevention-status` + `BNCH` |
| `elden` | "Do not pre-inject boot-manifest-hash"（适用于**开了 BOOT_MANIFEST 的情况**） |

**注意**：`elden` 与 `nx769j` 看似矛盾，实际取决于 `OWNER_BOOT_MANIFEST` 是否开启。
我们的做法是预注入 + 让补丁在已存在时视为成功（`status 5`），这是在 iOS 16.5 上两者都要的调和。

### 6.4 已确认的环境事实

- 工具链 `/opt/unixnu-linux`（clang 24.0.0git）
- EDK2 package 需要 **LLVM 18**（clang 24 + llvm-lib 18 会报
  `Unknown attribute kind (102) (Producer 'LLVM24' Reader 'LLVM 18')`），
  解法：`PATH=$HOME/unixnu-work/shims/llvm18:$PATH`
- boot 分区 `0x6000000` = 96 MiB（`fastboot getvar partition-size:boot`）
- 设备序列号 `53184de4`，fastboot 在 `/mnt/c/AdbExecutable/fastboot.exe`
- TWRP 可用：`C:\Users\MokoB\Downloads\TWRP_3.7.1_v2.2_RMX3370_by-Ben_Corden.img`
  （用于官方「持久化日志 + recovery 读取」方案，脚本 `read-sheng-log.py` 已取到）

---

## 七、下一步

1. **看 `boot-ufs-alioth-01.img` 的屏幕结果**，按第 4.3 节判读
2. 若 UFS 起来：继续推进 Data 卷（可能需要整套 alioth fork）
3. 若仍卡 launchd exit：这是 iOS 16.5 的 dyld/Image4 路径问题，
   **必须先读 dodge 和 e5 的完整记录**，不要自己加探针
