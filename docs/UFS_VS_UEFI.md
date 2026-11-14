# Can UniXNU compensate for Mu-Silicium's UFS failure?

Yes, and that is the design: UniXNU drives the UFS controller from inside XNU, so the
platform's UEFI `UFSDxe` does not have to work.

## Two independent UFS paths

| Path | Runs in | Consequence of failure |
| --- | --- | --- |
| `Binaries/bitra/QcomPkg/Drivers/UFSDxe` (vendor, prebuilt) | UEFI DXE | No block device in firmware; boot menu, payload and FAT still work from the ramdisk |
| `ShengUfs` / `NativeUfs` (UniXNU component) | XNU kernel | The OS has no storage |

The firmware driver is only needed for anything that reads disk *inside UEFI*. UniXNU's boot
chain reads the kernel and ADT from the payload FAT volume, which `UniXNURamDiskDxe`
publishes from the initrd — not from UFS. So a failing `UFSDxe` does not block reaching the
kernel, and `NativeUfs` can then take the controller over.

That takeover is explicit in the design: `ShengUfs` "adopts the firmware's controller and
link state, then moves the request list to its own write-combined page". It inherits the
state the bootloader left behind instead of cold-initialising the PHY.

## Evidence from the same SoC

`alioth` (Redmi K40 / POCO F3, **SM8250**, the same platform as bitra) is recorded as
**device-verified** for storage:

- `ShengUfs` bound from the community fork `FFT-infra/NativeUfs-alioth` — an SM8250-specific
  driver, not the SM8550 reference.
- `CONFIG_XNU_NATIVE_UFS=y`, plus `CONFIG_XNU_VERIFIED_ROOT_PROBE=y`,
  `CONFIG_XNU_OWNER_ROOT_AUDIT=y`, `CONFIG_XNU_OWNER_ROOT_TRUST=y`.
- `CONFIG_XNU_NATIVE_RAM_BLOCK=y` and `CONFIG_XNU_OWNER_DATA_MOUNT=y`.
- Completion recorded: "The configured OS volume mounts and launchd starts; the Data volume
  mounts read-write as apfs and is accepted by native_owner_data_prepare."

Two SM8250 details that bitra must copy rather than inherit from the SM8550 reference:

- `native-ufs-stream=0xe0` and `native-ufs-stream2=0x4e0`, because SM8250 routes the UFS host
  through two streams; the driver defaults to sheng's `0x60`.
- The apps SMMU at `0x15000000` belongs to XNU, which maps it in `NativeUfs.cpp` and programs
  the UFS streams. The bypass is adopted, not built: after hand-off USFCFG is set, there is
  no stream-match entry for the UFS host, and a TYPE=BYPASS S2CR reads back as FAULT.

## Consequences for this port

`CONFIG_XNU_NATIVE_RAM_BLOCK=y` was enabled here and the kernel link then failed, which is
the same integration point alioth solves with ShengUfs:

```
Undefined symbols:
  IOBlockStorageDevice::*        <- original IOStorageFamily, via storage ABI bindings
  _native_ufs_store_*            <- provided by ShengUfs
  _ml_static_mfree_prepare       <- original kernel
```

`RamBlock`'s store hooks are declared `weak_import`, but something must still answer them.
There are two known shapes for that:

| Board | How the hooks are answered |
| --- | --- |
| `alioth` (SM8250, verified) | real `ShengUfs`, linked through `build-storage-bindings.py --component NativeUfs --archive libShengUfs.a` |
| `fuxi` | a stub: `package/FuxiRamBlockStore.cpp` answers the persistent-store hooks with no store, plus `scripts/fuxi_storage_abi.py` for the `IOBlockStorageDevice` addresses |

For bitra the alioth shape is the right one: same SoC, verified, and it delivers both RAM
root and real UFS instead of RAM root alone.

## What this means for the goal

RAM root alone still needs the storage ABI bindings (the `IOBlockStorageDevice` addresses)
because `RamBlock` is an `IOBlockStorageDevice` subclass. Those addresses are per-kernelcache,
so they must come from this device's IPSW rather than from another board's numbers. Adding
`ShengUfs` supplies them along with the store, which is why it is the shorter path.
