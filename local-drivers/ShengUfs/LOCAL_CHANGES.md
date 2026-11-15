# Local changes against FFT-infra/NativeUfs-alioth 355d174c

Source: https://github.com/FFT-infra/NativeUfs-alioth at
`355d174c6dcf42abea0bf5bf093fe4af0bbd2cbe`, copied here so board-side SMMU fixes can be
carried without forking the whole repository.

## `SmmuTakeover.h`: a FAULT S2CR cannot claim a context bank

Measured on bitra 2026-11-15, first boot on this fork:

```
NativeUfs: start provider=device probe=0 root=1 whole-root=0 stream=00e0 stream2=0000
panic: UFS ROOT FAILURE: conflicting UFS stream mapping
stage=SMMU planning result=e00002d8
smmu smr=800000e0 s2cr=00000000 cbar=00000000
SMMU slot=3 id1=6000004a
@NativeUfs.cpp:2015
```

The planner computed

```c
bool ourBank = ((s2cr >> 16) & 3) == 0 && (s2cr & 255) == p.bank;
```

`p.bank` is chosen from the top (`banks - 1 - bankFromTop`), so with `s2cr = 0` the bank byte
reads 0 and `ourBank` is false. Slot 3 carries this board's own SID (`smr = 0x800000e0`), so
`match` was true and the `!ourBank` branch refused the mapping.

That test is wrong: SMMUv2 S2CR bits 17:16 are 0 FAULT, 1 TRANSLATE, 2 BYPASS, and this part
reads a real BYPASS back as the FAULT encoding while leaving a stale CBNDX in unused slots
(UniXNU `docs/devices/alioth.md:239` records `0x000203ff` with CBNDX 0xff). A FAULT entry's
bank byte therefore carries no ownership information. The fix keeps the same rule the board's
earlier local copy used (`095010c`):

* a matching SMR is accepted unless it is masked, matched twice, or claims the chosen bank
  through a TRANSLATE entry;
* only a TRANSLATE entry can hold a bank, so `else if (type == 1 && ourBank)`.

Nothing else differs from the pin.
