# 编译记录 — bitra

主机：WSL2，Ubuntu 24.04（noble），16 核 / 15 GiB。工具链 `/opt/unixnu-linux`（clang 24.0.0git @ `58c46bae`）。

## 工作区布局

```
~/unixnu-work/
  source/UniXNU          UniXNU 主仓库，origin = mybear123/UniXNU_Bitra
  source/UniXNU-bitra    -> ../device/UniXNU-bitra（同级的设备仓库链接）
  source/uefi-bitra      Mu-Silicium v3.7，origin = mybear123/uefi-bitra
  device/UniXNU-bitra    本仓库
  ipsw/                  iPhone10,3 16.5 20F66 原件
```

`os-profiles/ios-16.5-20F66` 通过 `scripts/install-os-profile.sh` 软链进
`UniXNU/profiles/os/`（上游没有 iOS 16 剖面）。

## 命令序列

```sh
cd ~/unixnu-work/source/UniXNU
./unixnu defconfig bitra_defconfig -D ../UniXNU-bitra
./unixnu fetch -D ../UniXNU-bitra
./unixnu build kernel  -D ../UniXNU-bitra --ipsw ~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw -j 6
./unixnu build package -D ../UniXNU-bitra -j 6
./unixnu build payload -D ../UniXNU-bitra --ipsw ~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw --unique-chip-id <设备序列号十六进制> -j 6
./unixnu build firmware -D ../UniXNU-bitra --uefi ~/unixnu-work/source/uefi-bitra --edk2 ~/unixnu-work/source/uefi-bitra/Mu_Basecore -j 6
./unixnu bootimg -D ../UniXNU-bitra ...
```

## 结果

| 阶段 | 状态 | 产物 |
|---|---|---|
| defconfig / fetch | 通过 | `unixnu.lock` |
| kernel（`--skip-prelink`） | **通过** | `kernel/kernel.macho` 17,495,624 B，sha256 `3486a821…5d0d` |
| kernel（完整 prelink） | **失败** | 见"prelink"一节 |
| package | 通过 | `package/Build/Out/` |
| payload | 通过 | `payload/payload.img` 192 MiB |
| firmware | 进行中 | — |

## 已解决的四个构建故障

### 1. SoC 补丁与 xnu-8796 不兼容

```
== kernel: patch native-smp-type-clusters.patch
error: patch failed: osfmk/kern/thread_group.c:1332
```

`FFT-infra/UniXNU-sm8250-common` 的两个补丁写在 xnu-10063 上。换成
`Pistachio-Project/UniXNU-sm8250-common`（apollo 用的同一份，series 对 xnu-8796 留空），
同时从 DTS 去掉 `unixnu,cluster-type`（该属性由缺失的补丁读取，单独开启会让拓扑解析
越界写 `cluster_phys_to_logical`）。

### 2. 死机残留的零字节目标文件

```
ld: file too small (length=0) file '.../osfmk/DEVELOPMENT/out_net.o' for architecture arm64
```

WSL 死机杀死编译进程，留下 106 个零字节 `.o`、37 个零字节 `.cpo`、37 个 `.cpd`。`ld` 只报
第一个。处理：`find build/xnu/ios-obj -type f -size 0 -delete`。

### 3. 编译记录残留导致 bootstrap 被跳过

```
Unavailable real kernel imports: ['__os_log_default', '__os_log_internal', '_clock_absolutetime_interval_to_deadline']
```

真实原因不是符号缺失：`scripts/unixnu/kernel.py:200` 看到
`osfmk/DEVELOPMENT/startup.o.json` 存在就跳过 bootstrap pass，而该文件是死机留下的零字节
残留，内核二进制从未生成。`build-libpthread-kernel.py` 随后去读不存在的内核符号表，报的
是症状。

另外：只删记录不行。已经编译过的 `.o` 不会重编，`-MJ` 记录就不会重新生成
（991 个对象只有 107 个记录），`build-mockfs-fixture.py` 接着报
`FileNotFoundError: .../vfs_conf.o.json`。必须 `rm -rf build/xnu/ios-obj` 全量重编。

### 4. 固件包路径与 v3.7 布局不符

```
error 000E: One Path in PACKAGES_PATH doesn't exist .../Silicium-ACPI/Silicon/Qualcomm
error 000E: ArmPkg/Library/ArmLib/ArmBaseLib.inf is not found in packages path
```

- v3.7 的 `Silicium-ACPI` 布局是 `Common/ Compiler/ Platforms/ SoCs/`，没有 `Silicon/`。
  alioth 记录里的 `Silicium-ACPI/Silicon/Qualcomm` 来自更新的分支。
- UniXNU 的 edk2 feed（mu_basecore `release/202608`）已移除 `ArmPkg/Library/ArmLib`；
  必须用固件仓库自带的 `Mu_Basecore` 子模块（`8d72fb32`，`release/202511`）。
- `Mu_Basecore` 自己的 Brotli 子模块未初始化时报
  `fatal error: ./brotli/c/common/constants.h: No such file or directory`。

## prelink 阻塞（未解决）

```
ValueError: External PC-relative encoding at 0xfffffff005b8e1cc; no instruction rewrite supported
```

`kits/XnuPrelink/emit_prelink.py:111` 拒绝把 PCs 相对引用指向 roots 之外模块的指令搬移。
诊断结果（复现脚本见本节）:原 kernelcache 的 roots 有 30 个 kext，但有 **86 处** PC 相对
引用落在这些 extents 之外，其中 75 处来自 `com.apple.kec.Libm`、8 处来自
`com.apple.kec.corecrypto`、3 处来自 `com.apple.AppleFSCompression.AppleFSCompressionTypeZlib`。

两种候选解法，都需要验证而非猜测：

1. 把这些被引用的 kext 补进 `[kernel.prelink] roots`（可能级联扩大）；
2. 把 `Libm` / `corecrypto` 移出 roots（它们由组件层以源码形式加入内核，可能本就不该
   作为 prelinked kext 参与）。

当前用 `--skip-prelink` 产出 native 内核推进链路；该内核不含 prelinked kext，
因此不满足 iOS 用户态所需的 APFS / AMFI 路径。

## 复现 prelink 诊断

```sh
cd out/bitra/ios-16.5-20F66/bitra/tree/kits/XnuPrelink
python3 - <<'PY'
# 见本次会话记录：用 emit_prelink 的 plan()/macho() 构造 modules，
# 逐条解码 __TEXT_EXEC 的 PC 相对指令并与 extents 比对
PY
```
