# AMFI, PMGR and `vmm-present`

Why bitra's ADT carries `[adt.defaults.u32] vmm-present = 1`, what it fixes, and what it
costs. Written 2026-11-15 after the panic below was measured on hardware.

## The panic

```
AMFI: No PMGR?
"AMFI: No PMGR?\n" @%s:%d        ← ConfigurationSettings.cpp:152 on 20F66
```

It appears after `apfs_module_start`, `IOSurfaceRoot::installMemoryRegions()` and
`Surface disallowing global lookups`, and after the root-device wait
(`waiting on <dict ... IOProviderClass media ... Content Apple_HFS`) has already timed out.
The HFS wait is a separate blocker (no storage component is selected); the AMFI panic is not
caused by it.

## Mechanism, from the 20F66 kernelcache

Strings in `AppleMobileFileIntegrity`'s `__cstring`, in address order:

```
AMFI: not booted with security-mode-change-enabled   ConfigurationSettings.cpp
AMFI: Developer Mode is off (%i)
AMFI: Enabling developer mode since protected data is not available
AMFI: Developer Mode Is On
ApplePMGRNub                       ← IOService::serviceMatching("ApplePMGRNub")
AMFI: PMGRAON latched to: %x
"AMFI: No PMGR?\n" @%s:%d
```

`scripts/audit-amfi-pmgr-contract.py` in the UniXNU checkout pins the exact contract:

| Fact | Value |
| --- | --- |
| Service class matched | `ApplePMGRNub` |
| Provider field in the nub | `+0x88` |
| Read slot / write slot | 320 / 321 (vtable byte offsets `0xa00` / `0xa08`) |
| AMFI's update | read 32-bit, OR `0x4`, write back |
| `ApplePMGR` `__TEXT_EXEC` sha256 | `2c433279d004803b7ef02948e550ad6b77aa3f84b02a06a357e00fa738310a99` |

So the developer-mode latch needs a live `ApplePMGRNub` service. bitra publishes none.

## Why the board cannot simply publish one

`ApplePMGR`'s only personality matches `IONameMatch = "pmgr1,bring-up"` with
`IOProviderClass = AppleARMIODevice`. bitra's ADT exports only `intc`, `ufshc` and `ufsphy`
(`unixnu,adt-name`), so the kext never matches and never loads. It is in the OS profile's
prelink roots, which therefore adds dead weight only.

## Why removing the roots does not work

`kits/XnuPrelink/native_prelink.py:147` expands the roots through `OSBundleLibraries`:

```python
pending = list(roots)
while pending:
    ...
    pending.extend(entry.get('OSBundleLibraries') or {})
```

AMFI is a dependency of six roots this port needs, and two of those sit on chains that cannot
be cut:

| Root depending on AMFI | Also required by |
| --- | --- |
| `com.apple.driver.AppleEffaceableStorage` | `com.apple.filesystems.apfs` |
| `com.apple.security.sandbox` | — |
| `com.apple.iokit.IOHIDFamily` | input drivers |
| `com.apple.iokit.IOMobileGraphicsFamily` | `AppleMobileDispH10P` |
| `com.apple.iokit.IOAVFamily` | `AppleMobileDispH10P` |
| `com.apple.iokit.IOGPUFamily` | `AGXG10P` |

Measured: dropping `com.apple.driver.AppleMobileFileIntegrity` and `com.apple.driver.ApplePMGR`
from `[kernel.prelink] roots` rebuilt the kernel (sha256 `3d028491…`) but the image still
contained `AppleMobileFileIntegrity`, `ApplePMGRNub` and the panic string. The override was
reverted. The erhai (SM8750) record does drop both roots, but that board also drops APFS and
the graphics stack — a different architecture.

## The fix in use: declare the VM

AMFI asks `kern.hv_vmm_present` first. When the ADT declares a VM, it takes the virtual branch
and never queries PMGR.

```toml
[adt.defaults.u32]
vmm-present = 1
```

`[adt.defaults.u32]` is merged per key, so the OS profile's `kern.maxvnodes` survives and only
this entry is added.

Evidence, in the order it was checked:

1. **UniXNU docs.** `docs/devices/d1x.md:492`: "No regulator, clock or PMIC driver. The ADT
   declares `vmm-present=1` so AMFI does not wait for a PMGR that this board does not have."
   Also `docs/devices/evb10.md:52`, `docs/devices/orangepi5.md:41`,
   `docs/devices/opi5plus.md:623`.
2. **UniXNU repository check.** `scripts/check-qemu-vmm-checkpoints.py` requires the ADT
   property `defaults/vmm-present == 1`, requires the original AMFI sysctl to answer 1, and
   keeps the absent-declaration control that reproduces `AMFI: No PMGR?`.
3. **Same-class device on the same SoC family.** dby-w09 (SM8250) instead uses
   `sheng-pmgr=2` with a `ShengPlatformPower` provider — the other documented route.

## What `vmm-present` actually causes

It is not a private AMFI hint. The property backs `kern.hv_vmm_present`, and **MobileGestalt
then answers `IsVirtualDevice` = true for the whole system**. Everything below follows from
that one answer, and all of it is recorded in the UniXNU docs.

| Consequence | Detail | Source |
| --- | --- | --- |
| **Brightness slider stops working** | CoreBrightness selects `VMBLControl` instead of the real backlight control and drops every brightness request. The documented fix is to patch only backboardd: `initBLControl:` gets mode 1 instead of 3 (UniXNU `scripts/appsync/BacklightMode.m`). | `docs/devices/aston.md:309`, `sheng-111027866.md:369`, `sheng-4545189wj.md:329` and every other sheng record |
| **Framebuffer pixel format changes** | QuartzCore presents half-float because the device answers as virtualized; `ca-fb-8bit=1` is needed so WindowServer presents 8-bit BGRA, which the display pipes scan out directly. Recorded for macOS 27.3; not run on hardware there. | `sheng-111027866.md:365`, `sheng-abdulfarizi.md:365` |
| **Settings Wi-Fi row depends on a `/chosen` property** | In a VM, the wifi capability is read from `/chosen/mac-address-wifi0` instead of the wireless stack. If it is absent the row is hidden — and MobileGestalt **caches the answer on the Data volume at first boot**, so a Data volume that booted without the property keeps answering false until that cache file is deleted or the volume is rebuilt. | `docs/devices/evb10.md:463` |
| **`watchdogd` behaviour (opposite direction)** | Without `vmm-present`, `watchdogd` traps with SIGTRAP three times and the kernel panics when the third instance exits. On a board with no watchdog backend the declaration is what keeps launchd from restarting it into a panic. | `docs/devices/evb10.md:52`, `opi5plus.md:623`, `orangepi5.md:41` |

Two caveats for bitra specifically:

- The brightness and pixel-format findings are recorded for **iPadOS 27 / macOS 27.3**. bitra
  targets **iOS 16.5 (20F66)**; whether iOS 16's CoreBrightness also takes `VMBLControl` is not
  measured yet. Treat the brightness row as "expected, unverified on this OS".
- The Wi-Fi cache caveat only bites once a Data volume exists. Today there is no storage
  component at all, so it cannot trigger yet — but it will, and the fix is deleting the cached
  MobileGestalt answer, not re-flashing.

So this is a deliberate bring-up trade, not a free switch: it buys a bootable kernel on a board
with no PMGR, and costs the virtual-device answer from then on.


## Deferred: the real PMGR bridge

Restoring full security (entitlements, code signing policy, trust caches) needs a real
`ApplePMGRNub`. That is the `ShengPlatformPower` route used by dby-w09 (SM8250), gta4l,
amethyst and fuxi:

1. Measure, from the 20F66 kernelcache, the `ApplePMGR` class size and the vtable slots
   320/321 of the target PMGR provider (the audit script prints the base provider slots and the
   T8011 target slots; the 20F66 variant has not been measured).
2. Measure the addresses behind `sheng_original_pmgr_nub_create` / `_read` / `_write`.
3. Build a `ShengPlatformPower`-equivalent that publishes the original nub from an empty
   resource description, reads `0xffffffff` and writes nothing.
4. Set `CONFIG_XNU_SHENG_PMGR=y` and `sheng-pmgr=2`, then remove `vmm-present`.

Reference source: `UniXNU-sheng` `package/ShengPlatformPower.cpp` and
`scripts/build-platform-power.py`. Do not copy the hardcoded `0x4b8a8` / `0x740` class sizes or
the sheng slot addresses: they belong to that board's kernelcache, and the `NativeAES` failure
(`scripts/data/native-aes-original-bindings.S` measured on iPadOS 17.7.11, all zero on 20F66)
is exactly what happens when they are reused.

## Verifying the declaration reached the image

```sh
python3 - <<'PY'
d = open('out/bitra/ios-16.5-20F66/bitra/payload/payload.img','rb').read()
i = d.find(b'vmm-present')
print('vmm-present:', hex(i) if i >= 0 else 'MISSING')
if i >= 0:
    print('length/value bytes:', d[i+32:i+40].hex())   # 04000000 01000000
PY
```

`04000000 01000000` is a 4-byte property whose value is 1.
