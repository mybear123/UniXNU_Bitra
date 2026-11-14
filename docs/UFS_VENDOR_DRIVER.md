# UFS on bitra: where the driver actually is

## Correction to an earlier conclusion

An earlier note said Mu-Silicium v3.7 has no UFS driver. That was wrong, and the mistake
was looking for source: `Silicon/Qualcomm/*Pkg` contains no UFS implementation because the
Qualcomm UFS driver is **proprietary and shipped prebuilt**.

## Where it is

```
Binaries/bitra/QcomPkg/Drivers/UFSDxe/UFSDxe.efi   139264 bytes
Binaries/bitra/QcomPkg/Drivers/UFSDxe/UFSDxe.inf
```

The INF is a binary INF:

```ini
[Binaries.AARCH64]
  DXE_DEPEX|UFSDxe.depex|*
  PE32|UFSDxe.efi|*
```

It is already in the build: `Platforms/Realme/bitraPkg/Include/DXE.inc` lists

```
  INF Binaries/bitra/QcomPkg/Drivers/UFSDxe/UFSDxe.inf
```

so `SILICIUM_UEFI.fd` carries the vendor's real UFS driver. alioth is identical in this
respect.

## What HakiOS documents, and what it means here

`oosexgang/hakios-uefi` explains the split:

> A phone's UEFI is made of open code (Project Mu, EDK2) and of drivers that Qualcomm and
> Xiaomi wrote for that phone: display, storage, USB, secure boot and more. They are
> proprietary and have not been licensed for redistribution, so a device repository carries
> neither them nor the UEFI image built with them.

Mu-Silicium v3.7 *does* ship them under `Binaries/<device>/`, extracted from that device's
own `xbl` with WEFIReader. HakiOS strips them from its repositories for licensing reasons;
Mu-Silicium keeps them, which is why bitra's UFSDxe is present.

## Version check

Local checkout: `v4.1-30-g27c8ff61`. Upstream tags end at `v4.1`, and upstream `main` HEAD
`fb4efb37` is already in this history. So the tree is current; the UFS driver being present
is not a version problem.

## Consequence for the port

UFS is not blocked on writing a driver. It is blocked on the driver *binding and starting*,
which is where the earlier attempts failed. Points to inspect next:

- Whether `UFSDxe` reports `started` in the UniXNU driver log, or a start failure status.
- `EnableUfsIOC` and `UfsSmmuConfigForOtherBootDev` in the platform configuration, which
  earlier commits already toggled (`935a5df8`, `5b72a835`, `5782bbc6`).
- The SMMU: `HALIOMMUDxe` is in `DXE.inc`; a stream/context-bank conflict leaves UFS unable
  to complete transfers even when the controller is programmed.
