# Level 4 bring-up log

Each entry records what the device did, not what was expected.

## 2026-11-14 — entry probe, no reset

- Image: prelinked kernel.macho 55,603,200 bytes, probe with `--panic-screen --no-reset`.
- Screen: **green + blue + magenta**, nothing else, no panic text.
- Reading: green = DarwinBoot exited boot services and branched; blue = kernel entry code
  ran with the MMU off; magenta = reached the point just before the MMU is enabled.
- Fault is after the MMU enable, or in the enable itself.

## 2026-11-14 — reset probe, 6 s

- Image: same kernel, `--reset-delay 6`, panic screen dropped (needs 0xa2f bytes of
  `__TEXT` padding, only 0xa00 remain).
- Screen: green + blue + magenta, then **the device reset by itself after ~6 s**.
- Reading: the PSCI `SYSTEM_RESET` after the delay executed, so `_arm_vm_init` got past the
  MMU enable. The fault is later in the kernel's early boot, not in the page-table switch.

## 2026-11-14 — reset probe after `_patch_low_glo`: no reset

- Image: probe with `--reset-after _patch_low_glo --in _arm_init --occurrence 1`.
- Screen: green + blue + magenta, and the device did **not** reset.
- Reading: the reset after `_patch_low_glo` never executed, so the stall is between the
  return of `_arm_vm_init` and the return of `_patch_low_glo` — i.e. inside
  `_patch_low_glo`, which is the first call `_arm_init` makes after the MMU is on.
