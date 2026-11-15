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

## `SmmuTakeover.h`: adopt the bootloader's bypass bank

`planUfsSmmuBank` insists the stream's existing stream-match entry point at the bank it just
chose (the top free one). SM8250 hands the UFS host over with that entry already active,
`SMR` valid and `S2CR` pointing at a **bypass** context, usually bank 0 — not the top bank —
so the planner reported its own mapping as a conflict:

```
NATIVE_UFS smmu: conflicting UFS stream mapping slot=3 smr=800000e0 s2cr=0
```

`docs/devices/alioth.md:240` states the rule for this SoC: "The UFS bypass is adopted, not
built ... there is no stream-match entry for the UFS host ... NativeUfs therefore reuses an
existing bypass context". The change keeps every other assertion (the bank must still be
bypass, `sctlr` must be clean, VA64 must already be set) and only lets the first
non-masked match with a bypass target move `p.bank` onto that target before `ourBank` is
evaluated. More than one match, a masked match, or a translating target are still conflicts.

### Follow-up: a FAULT entry cannot claim a bank

Adopting the bootloader's bank exposed a second wrong assumption. `ourBank` treated any
entry whose S2CR bank byte matched as holding that bank, so with `p.bank = 0` every unused
slot — FAULT, bank byte 0 — looked reserved:

```
NATIVE_UFS smmu: reserved context bank already used slot=6 smr=84020820 s2cr=0
```

That slot's SID is 0x0820 with mask 0x0402, so it is not the UFS stream at all. UniXNU records
why the byte is meaningless on FAULT (`docs/devices/alioth.md:239`): unused slots read
`0x000203ff`, "which is FAULT with CBNDX 0xff left in the low byte", and a real BYPASS "reads
back as FAULT". Ownership is therefore only assertable for a translating context, so the test
is now `type == 1 && mappedBank == p.bank`. The stream's own match path is unchanged: it still
requires the target to be bypass and VA64.

### Final shape: keep the slot, choose the bank

Adopting the bank the existing S2CR reported landed on a translating context:

```
NATIVE_UFS smmu: reserved context bank not bypass slot=3 smr=0 s2cr=0
```

That follows from the same documented fact. The entry's SMR is ours (`0x800000e0`, SID 0xe0,
mask 0) but its S2CR reads as FAULT, and on this part that is also what a real BYPASS reads
back, so its CBNDX byte is not the bank the firmware used. `alioth.md:240` describes the
sequence the driver should follow — "reuses an existing bypass context and writes VA64 before
exposing a new stream" — which means: keep the stream-match slot that already routes our SID,
and program the S2CR and VA64 for the bank the planner chose.

The planner now:

* keeps a single matching SMR as `ownSlot` and marks the plan reusable, without adopting its
  CBNDX;
* treats only a TRANSLATE entry as holding a bank (a FAULT entry carries no ownership);
* refuses when the chosen bank's sctlr has M set, or when a second masked SMR also matches.

### Fifth panic: `reuse` skipped the bank's own initialisation

```
NATIVE_UFS smmu: SMMU bypass disable readback idx=3 bank=73 cba2r=0
```

`reuse` was overloaded. It means the stream-match slot already routes our SID; it was being
read as "the context bank is prepared too", so `configureUfsSmmu` skipped `write(cb, 0)` and
`write(CBAR, 0x10000)` and then asserted `read(cb) == 0` against an uninitialised bank.

Separated now:

* the bank is cleared, marked VA64 and given CBAR unconditionally, because the planner chose it
  and nothing else has touched it;
* the S2CR is written unconditionally with our bank, since a reused slot's S2CR reads as FAULT
  and does not name the firmware's bank;
* the SMR is written only on a fresh slot, because a reused one already routes our SID.
