# Local changes against UniXNU/ShengUfs 99d8bcd

Source: https://github.com/UniXNU/ShengUfs.git at `99d8bcd3e43dd24fc3c8437c67b5d4cc71ab94d0`
(the revision `components.toml` pins), copied here so one board-specific change can be carried.

## `native-ufs-stream`

`NativeUfs.cpp` had the apps-SMMU stream hard-coded as `0x60`, which is sheng's SM8550 value.
SM8250 routes the UFS host through `0xe0` (and `0x4e0`), so the write to `SMR[6]`/`S2CR[6]`
did not read back and the driver panicked:

```
NATIVE_UFS SMMU: SMMU stream mapping readback idx=06 bank=73 cba2r=1 @NativeUfs.cpp:426
```

UniXNU documents this for two SM8250 boards (`docs/devices/alioth.md:225`,
`alioth-taishang1024.md:204`): "NativeUfs defaults to sheng's 0x60 and SM8250 routes the UFS
host through both 0xe0 and 0x4e0", with `native-ufs-stream=0xe0` in `board.toml`. The pinned
revision does not implement the argument, and upstream `main` (`b6fe07b`) does not either, so
this copy adds it with the upstream default kept for sheng.

The change is one helper plus two call sites:

- `native_ufs_stream()` reads `native-ufs-stream`, defaulting to `0x60`
- both storage `smmuBypassStream` calls use it instead of the literal

Nothing else differs from the pin. `--local-module driver:ShengUfs=drivers/ShengUfs` in the
board's local inputs selects this copy; delete it and the pinned upstream is used again.
