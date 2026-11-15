# Complete build and flash procedure

Recovered 2026-11-15 from the session transcript after a context compaction lost it. Every
command below is the one that actually ran in this project, not a guess. Copy them verbatim.

## Inputs that must not be changed by accident

| Input | Path | Notes |
| --- | --- | --- |
| UEFI firmware volume | `~/unixnu-work/source/uefi-bitra-latest/Build/bitraPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd` | sha256 `01800e36…` |
| Bootloader device tree | `~/unixnu-work/source/uefi-bitra-latest/Resources/DTBs/bitra.dtb` | sha256 `590896fb…` |
| Payload volume | `out/bitra/ios-16.5-20F66/bitra/payload/payload.img` | 64 MiB, holds `kernel.macho` and `kernel.macho.adt` |

## The `--dtb` mistake

`./unixnu bootimg --dtb <something>` needs **Mu-Silicium's `Resources/DTBs/bitra.dtb`**, the
tree the stock bootloader reads. It is *not*:

- `device-tree/hardware.dtb` — that is the FDT the **ADT converter** consumes, an input to
  `make-adt.py`. Passing it changes the boot image's DTB digest and the ABL refuses the image:
  the device drops to fastboot before Mu-Silicium ever runs.

| `--dtb` passed | `dtb_sha256` | `image_bytes` | Result on device |
| --- | --- | --- | --- |
| `Resources/DTBs/bitra.dtb` | `590896fb…` | 69,492,736 | reaches Mu-Silicium, then XNU |
| `device-tree/hardware.dtb` | `6af28d76…` | 68,325,376 | **fastboot, no Mu-Silicium** |

Check `boot/boot.json` after every `bootimg`: `dtb_sha256` must be `590896fb…` and
`image_bytes` must be `69492736`.

## Kernel

```sh
cd ~/unixnu-work/source/UniXNU
JOBS=4 ./unixnu kernel -j 4 -D ~/unixnu-work/device/UniXNU-bitra
```

`-j 4` is not optional on this workstation. `scripts/unixnu/config.py` defaults to
`os.cpu_count()` (16 here) when neither `--jobs` nor `JOBS` is set, which is what makes WSL
unstable. The script's own internal default (`${JOBS:-4}`) is not what you get through the
`unixnu` wrapper.

For a patch-only edit inside `.cache/xnu-work`, use `scripts/dev-fast-kernel.sh` instead: it
refuses to run when a patch file changed, which is what keeps the prepared tree from being
deleted and re-cloned (a re-prepare cost ~260 s with zero objects recompiled).

A crash mid-build leaves truncated zero-byte files that break the next build with
`No rule to make target 'build_all'`. Detect and clear them:

```sh
find out/bitra/ios-16.5-20F66/bitra/tree/build/xnu -type f -size 0 -delete
```

Earlier this removed six zero-byte `ios-obj/SETUP/*` tools (including `config`), which is why
every `DEVELOPMENT/Makefile` came out empty.

## Payload

```sh
JOBS=4 ./unixnu payload -j 4 -D ~/unixnu-work/device/UniXNU-bitra
```

`unique_chip_id` comes from `~/unixnu-work/source/UniXNU/unixnu.local.toml`, so no flag is
needed. This step regenerates `device-tree/hardware.dtb` and the ADT — it does **not** affect
the boot image's `--dtb`, which is a separate input.

## Boot image

```sh
JOBS=4 ./unixnu bootimg -j 4 -D ~/unixnu-work/device/UniXNU-bitra \
  --fd ~/unixnu-work/source/uefi-bitra-latest/Build/bitraPkg/DEBUG_CLANGPDB/FV/SILICIUM_UEFI.fd \
  --dtb ~/unixnu-work/source/uefi-bitra-latest/Resources/DTBs/bitra.dtb
```

`kernel_sha256` in `boot/boot.json` is the digest of the **gzip-compressed shim+firmware**,
not of the XNU kernel. The kernel travels in the ramdisk. To check the kernel actually in the
image:

```sh
python3 - <<'PY'
import struct,hashlib
d=open('out/bitra/ios-16.5-20F66/bitra/boot/boot.img','rb').read()
ks,ka,rs,ra = struct.unpack_from('<4I', d, 8)
page=4096; off=page+((ks+page-1)//page)*page
ram=d[off:off+rs]
print('ramdisk sha256:', hashlib.sha256(ram).hexdigest())
print('matches payload:', hashlib.sha256(ram).hexdigest()==hashlib.sha256(open('out/bitra/ios-16.5-20F66/bitra/payload/payload.img','rb').read()).hexdigest())
PY
```

## Flash

The device is reached through the Windows host's adb/fastboot; WSL's own binaries do not see
it.

```sh
A=/mnt/c/AdbExecutable
cp out/bitra/ios-16.5-20F66/bitra/boot/boot.img /mnt/c/bitra-flash/<name>.img
cd /mnt/c/bitra-flash
$A/fastboot.exe devices
$A/fastboot.exe flash boot <name>.img
$A/fastboot.exe reboot
```

Keep every flashed image under `/mnt/c/bitra-flash/` named for its change, so a rollback is
`fastboot flash boot <previous>.img`.

Stock images for a full rollback: `~/unixnu-work/backup/` (`boot.img`, `dtbo.img`,
`vbmeta.img`, `SHA256SUMS`).

## Reading the result

XNU does not run adbd, so `adb devices` stays empty. Boot state is read from the screen
(the console is the framebuffer patch). `fastboot devices` answering instead of a screen means
the ABL refused the image, which is a boot-image problem, not a kernel one.
