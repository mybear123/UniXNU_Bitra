# 工作原则、方法论与流程

压缩上下文后**先读本文件**，再读 `HANDOFF.md` 与 `docs/ALIOTH-PIVOT.md`。

---

## 一、用户定的第一原则（最高优先级，不可违背）

> **先查官方文档 docs → 再看官方工程项目如何实现 → 最后才是自己做。**

违反过多次，代价是数小时。

具体含义：

1. **查官方文档**：`UniXNU/docs/`（本地 checkout 内）、<https://unixnu.com/zh/...>
2. **看官方工程实现**：同 SoC 或同 OS 的**设备仓库**（alioth、mondrian、sirius、e5、dodge、marly、nx769j……）。
   `UniXNU/docs/devices/*.md` 与 `docs/.vitepress/device-records/*.toml` 是官方汇总，
   但**原文仓库**（`github.com/<维护者>/UniXNU-<设备>`）常有更多细节，尤其 `porting.toml`、`board.toml`、`feeds.toml`。
3. **最后才自己动手**。自己动手时必须说明依据来自上面哪一条。

## 二、不要做没有根据的事情

用户明确强调过（重复 11 次）。含义：

- **不许"随意删了"**。发现代码/配置看不懂时，先**分析它到底干什么**，再决定。
- **不许推断当事实**。例如「`Alioth 的 LinkStubs 注释说 NATIVE_RAM_BLOCK off`」——那段注释讲的是**早期状态**，
  最终 alioth **开着** `NATIVE_RAM_BLOCK=y`。读注释要读完整，且以 `defconfig` 的实际值为准。
- 每个改动必须能回答：**依据是什么？是文档、是某个设备仓库的哪一行、还是我实测的哪个输出？**

## 三、加探针的方法论（用户要求）

> 「二分法探针：找到卡点就在这个模块里面再看看是卡在哪一步」
> 「C 语言是按过程编程，每一个都加输出，看看是在哪停止的」
> 「最好每一步每一行都加探针，毕竟我们没办法和 vscode 的 debugger 那样逐过程看见过程死在哪」

实践总结（有效）：

| 层级 | 探针位置 | 能看见什么 |
| --- | --- | --- |
| BSD syscall | `bsd/dev/arm/systemcalls.c` 返回处 | `pid1 syscall <code> -> <err> arg0 arg1` |
| **mach trap** | `osfmk/arm64/bsd_arm64.c` 派发处 | `pid1 mach <n> ENTER/RETURN` —— **dyld 的 VM 操作全在这里，BSD 探针看不见** |
| 返回用户态 | `osfmk/kern/ast.c` `ast_taken_user` | `pid1 AST tid N pc 0x...` —— 能看用户态执行到哪条指令 |
| 阻塞 | `osfmk/kern/sched_prim.c` `thread_block_reason` | `pid1 BLOCK reason <r> cont <p>` |
| 缺页 | `osfmk/vm/vm_fault.c` `vm_fault_enter` | `pid1 fault N at 0x... prot 0x...` |
| 进程退出 | `bsd/kern/kern_exit.c` `proc_exit` / `proc_handle_critical_exit` | `pid1 EXIT status N pc <用户态PC> lr` |
| 具体函数内部 | 逐语句 | 例：`SR 01..SR 50` 覆盖 `shared_region_check_np` 全部语句 |

**教训**：

- **`kprintf` 有开销**。在 `thread_block_reason` 这种调度核心路径上打印会改变时序，导致回归。
  必须**限流**（按 pid、按计数、按 PC 变化）或只在低频路径打。
- 探针预算要够。48 条不够时，`294 -> 12` 恰在末尾，误判为"停住"；提到 400 才发现后面还有 `mach 10`。
- **探针本身可能引入回归**。每次加探针后要确认"之前能到的位置还能到"。

## 三·补、修复第三方驱动时的规则

用户强调过「不要随意地就删了」。当官方驱动有 bug 时：

1. **先把副本放进设备仓库**（`local-drivers/<组件>/`），
   并在 `local-drivers/<组件>/LOCAL_CHANGES.md` 写清：
   - 上游来源与 commit
   - **实测的 panic 原文**（照抄屏幕）
   - 错误代码的原文
   - 为什么它是错的（引用官方文档或架构事实）
   - 修法与之前同类修复的对应关系
2. `local.toml` 加 `drivers = "local-drivers"` 让它优先于 `feeds.toml`。
3. **一次只改一处**，刷机验证，再改下一处。

已踩过的例子：`NativeUfs-alioth` 的 `SmmuTakeover.h` 把 FAULT 的 S2CR 当成"拥有该 bank"，
而本板把真实 BYPASS 读回成 FAULT 编码 —— 详见 `docs/ALIOTH-PIVOT.md` 4.3。

## 四、改补丁的方法论

- 补丁文件在 `patches/xnu/`，`series` 决定顺序。
- **上游 profile 序列已应用的补丁不能重复加**（例：`offline-owner-boot-manifest.patch` 已在
  `xnu-patches.list:37`，重复加会 `patch does not apply`）。
- 改补丁时 **hunk 行数必须同步**，否则 `corrupt patch at line N`。
  重建 hunk 头的脚本模式（可复用）：

```python
import re
lines = path.read_text().split('\n')
start = next(i for i, l in enumerate(lines) if l.startswith('@@') and '<NNNN>' in l)
end = start + 1
while end < len(lines) and not lines[end].startswith('@@') and not lines[end].startswith('--- '):
    end += 1
body = lines[start+1:end]
o = sum(1 for l in body if l.startswith('-') or l.startswith(' ') or l == '')
n = sum(1 for l in body if l.startswith('+') or l.startswith(' ') or l == '')
m = re.match(r'@@ -(\d+),(\d+) \+(\d+),(\d+) @@', lines[start])
lines[start] = f'@@ -{m.group(1)},{o} +{m.group(3)},{n} @@'
```

- 更稳的做法：**在源文件上直接改，然后 `diff -u` 重新生成整个补丁**。

## 五、构建流程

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

**硬约束**：

| 项 | 值 | 原因 |
| --- | --- | --- |
| `JOBS=4` | 固定 | `-j8`/`-j16` 打死过主机 |
| **构建时不做 git / 重 I/O** | 固定 | 会死机 |
| `--trust-cache` 必须传 | 固定 | `[payload] trust_cache` 键没有任何代码读取，只是文档 |
| `size_mib` | 92 | payload 内容 85 MiB，95% 阈值；boot.img = 92 MiB + 2,383,872 = 98,852,864 < 96 MiB 分区 |
| 刷完立刻 git | 用户要求 | 顺序是「刷入 → 用户验证 → 立刻 git」 |

**快速循环**（不触发重新 clone）：改 `.cache/xnu-work` 里的源码 → `bash scripts/dev-fast-kernel.sh 4`（约 54 s，对比全量 250 s）。
注意：如果同时改了 `patches/xnu/*.patch`，脚本会检测到并提示需要先跑一次全量构建同步签名。

**死机恢复**：

```sh
cd out/bitra/ios-16.5-20F66/bitra/tree
find build/xnu/ios-obj -type f -size 0 -delete
find . -name '*.tmp' -delete
rm -f build/xnu/ios-obj/DEVELOPMENT_ARM64_BCM2837/osfmk/DEVELOPMENT/startup.o.json
rm -f ../xnu-inputs.json
```

## 六、刷机与验证流程

```sh
A=/mnt/c/AdbExecutable
cp out/bitra/ios-16.5-20F66/bitra/boot/boot.img /mnt/c/bitra-flash/<名字>.img
cd /mnt/c/bitra-flash
$A/fastboot.exe devices
$A/fastboot.exe flash boot <名字>.img
$A/fastboot.exe reboot
```

- 真机在 Windows 侧 fastboot；WSL 自己的 adb/fastboot 看不到设备。
- **XNU 不跑 adbd**，`adb devices` 永远为空。
- 结果靠**屏幕**（帧缓冲控制台是 `console-framebuffer.patch`）。
- 用户会拍照放在 `C:\Users\MokoB\Downloads\`；**以修改时间最新的为准**，
  除非用户明确指定文件名。

## 七、git 流程

- 设备仓库 `~/unixnu-work/device/UniXNU-bitra`，远程 `git@github.com:mybear123/UniXNU_Bitra_realme_GT_Neo2.git`
- `main` 是已知可启动到 launchd 的基线（`80c1fb9`）
- 实验分支：`ufs-alioth`
- 提交用 `commit` 命名空间（`d = await commit.draft(repo=...)`），只提交自己写的行
- 每次刷机后立即提交并推送，验证远程 SHA

## 八、仓库位置（持久，不在 /tmp）

| 内容 | 路径 |
| --- | --- |
| UniXNU 主仓库 | `~/unixnu-work/source/UniXNU` |
| 设备仓库 | `~/unixnu-work/device/UniXNU-bitra` |
| 固件 | `~/unixnu-work/source/uefi-bitra-latest` |
| 构建输出 | `~/unixnu-work/source/UniXNU/out/bitra/ios-16.5-20F66/bitra` |
| IPSW | `~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw` |
| 刷机暂存 | `/mnt/c/bitra-flash/` |
| 原厂备份 | `~/unixnu-work/backup/` |
| **参考仓库（clone 的 alioth）** | `~/unixnu-work/reference/UniXNU-alioth`、`~/unixnu-work/reference/NativeUfs-alioth` |
