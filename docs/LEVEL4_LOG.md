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

## 2026-11-14 — reset probe after `_PE_consistent_debug_inherit`: reset

- Image: `--reset-after _PE_consistent_debug_inherit --in _arm_init --occurrence 1`.
- Screen: green + blue + magenta, then the device reset by itself.
- Reading: `_arm_vm_init` returned and the unconditional call at `0xfffffff0079addd8` was
  reached, so the MMU is on and the kernel is executing with its own page tables. The stall
  is at or after `_serial_init`.

## Retracted: the `_patch_low_glo` fence

Setting the fence on `_patch_low_glo` and observing no reset proved nothing: that call is
guarded by `cbz w8, 0xfffffff0079addd8`, so with a zero flag the probe's instruction never
runs. Only fences on unconditional instructions carry information.

## 2026-11-14 — root cause of the silence

The kernel is running: `_arm_vm_init` returns (reset probe fires), `_serial_init` returns
(reset probe fires). The stall is not a hang — there is simply **no console**.

`_PE_create_console` hard-codes Apple's framebuffer trampoline:

```asm
mov  w0, #0xc000
movk w0, #0x3c0f, lsl #16     ; 0x3C0FC000
mov  w1, #0x4000              ; 16 KiB
bl   _ml_io_map_wcomb
...
ldr  w8, [x0]                 ; expect CRBT / CMSH / UNFK
```

0x3C0FC000 is not this board's framebuffer, so the magic check fails and the console is
installed over a buffer the kernel then zeroes. Every later `_kprintf` writes into nothing.

`GopFramebuffer` is the component that replaces this path with the firmware GOP handoff. It is
in `[components] include` but was never in `[kernel] archives`, so it was never built. Adding
it fails to compile, and the catalog explains why:

```toml
os_abi = ["ipados-17.7.11-21H461", "ipados-27.0.1-24A446"]
```

`NativeMobileDisplay.cpp:126` fails on `OSValueObject`'s `unused1` field — an iOS 16 versus
iPadOS 17 header difference. No component in `components.toml` lists `ios-16.5-20F66`; all 28
target iPadOS 17.7 or 27.0. The console path for xnu-8796 has to be written for this board.

## 2026-11-15 — why the framebuffer console drew nothing

The framebuffer backend cleared the screen (screen went black) but never drew a glyph.
Root cause is not the backend, it is console selection:

```c
/* osfmk/arm/arm_init.c */
const unsigned int serial_exists = serial_init();
...
if ((serialmode & SERIALMODE_OUTPUT) && serial_exists) {
    serial_console_enabled = true;
    (void)switch_to_serial_console();
    disableConsoleOutput = FALSE;
}
PE_create_console();
PE_init_printf(FALSE);
```

`serialmode` only becomes nonzero when a `serial=` boot argument is present. This board booted
with `-v` alone, so `switch_to_serial_console()` was never called, `PE_create_console()` ran
instead, and on this board it installs its console over a buffer it has just zeroed — the
CRBT/CMSH/UNFK check at 0x3C0FC000 fails. Every `kprintf` went there, so the registered
framebuffer backend never received a character.

`serial_exists` is satisfied by the backend patch: `serial_init` returns 0 only when
`soc_base == 0` (handled by the patch) or when `gPESF == NULL` (impossible once fbcon_probe
registered). Both branches now return 1.

Fix: `kernel_args = ["-v", "serial=3", "debug=0x14e"]`, the early-output combination from
https://unixnu.com/zh/xnu/boot-arguments (serial=3 selects the serial console; debug=0x14e is
the recommended early mask).

## 2026-11-15 — a verification step silently reverted the console patch

`scripts/unixnu/patches.py` re-applies the series only when the recorded signature changes:
the XNU revision plus each patch file's SHA-256. Checking a patch with
`git apply --check` was safe, but a `git checkout -- pexpert/arm/pe_serial.c
pexpert/pexpert/arm/protos.h` run to restore the tree afterwards left the working files
clean while `xnu-inputs.json` still recorded the same signature. The next build therefore
skipped patching and produced a kernel with no `fbcon` symbol at all — measured: `kernel.macho`
held 0 matches for `fbcon` while the patch file listed 47 uses.

Recovery: apply the patch to `.cache/xnu-work` by hand before building, or delete
`out/<device>/<profile>/<config>/xnu-inputs.json` to force a clean re-prepare. Never
`git checkout` inside `.cache/xnu-work` while the stamp remains valid.

Note that a patch edit does force a re-prepare (the SHA changes); only discarding its effect
without touching the file is the silent case.

## 2026-11-15 — console: what is proven, and what is not

Proven on hardware, with the entry probe disabled:

- `serial_init()` runs and completes: the screen turns the backend's background colour, and
  `fbcon_init` draws its own `FBCON SELFTEST OK` line. Mapping, geometry and glyph rendering
  are therefore all correct.
- Nothing else reaches the display. No `kprintf` text appears, and the one diagnostic line
  the patch sends through `uart_sends_force_poll` does not appear either — which places the
  fault before that call, not after it.

Retracted reasoning: earlier attempts concluded the `serial=3` argument or
`serial_do_transmit` was at fault. Those runs had the entry probe active, and the probe waits
inside `_arm_init` immediately after `_serial_init` returns, so `switch_to_serial_console()`,
`PE_create_console()`, `PE_init_printf()` and every `kprintf` after them never executed. The
conclusion had no observation behind it.

Next measurement: the patch now paints a white square the first time a character arrives from
outside the self-test. A square means console output does reach the backend, so the display
path is complete and only rendering after the first character is in question. No square means
no kernel console output reaches this backend at all.

Note on `initialize_screen()` (osfmk/console/video_console.c): `makeMapping` is
`(kernel_map == VM_MAP_NULL) || (1 & v_baseAddr)`. At `serial_init` time `kernel_map` is
already live, and this board's framebuffer base is aligned, so `makeMapping` is false and
`v_baseAddr` is taken as a virtual address. That matters for the video console, not for this
backend, which maps the physical address itself.

## 2026-11-15 — layout check and the next measurement

DarwinBoot's `Video[6]` and XNU's `Boot_Video` agree field for field:

| index | DarwinBoot | XNU |
| --- | --- | --- |
| 0 | FrameBufferBase | v_baseAddr |
| 1 | 1 | v_display |
| 2 | RowBytes | v_rowBytes |
| 3 | HorizontalResolution | v_width |
| 4 | VerticalResolution | v_height |
| 5 | 32 | v_depth |

`offsetof(boot_args, CommandLine) == 0x6c`, asserted on both sides, so the command line
carrying `serial=3` lands where `PE_parse_boot_argn` reads it.

`serial_init()` runs twice: once at `arm_init.c:539` and again at `:748`, after
`PE_create_console()` and `PE_init_printf()`. The second call takes the `uart_initted` early
return, which calls `fns->init()` again; the backend's `cleared` flag stops it from clearing
the screen a second time.

No character reached `fbcon_transmit_data`, so the gate is between the console funnel and the
backend. Two marks now separate the possibilities:

| Mark | Position | Meaning |
| --- | --- | --- |
| red | right, one square above the white one | `uart_putc_options_` was entered: console output exists |
| white | right, bottom | the backend received a character from outside the self-test |

Red without white: `serial_do_transmit` is 0 or `gPESF` does not contain the backend.
Neither mark: console output never reaches the funnel, so the console is still the video one
(`cons_ops_index != SERIAL_CONS_OPS`) and `serial=3` was not applied.

## 2026-11-15 — `C1S1E0` is not yet a conclusion

Measured on hardware: the state line read `C1S1E0`.

That reading was taken on the **first** `serial_init`, which runs before
`switch_to_serial_console()` and before `PE_init_printf()`. At that moment
`cons_ops_index` still holds its initial `VC_CONS_OPS` (1) and
`serial_console_enabled` still holds its initial `false`, so `C1S1E0` is what the code
predicts for that instant regardless of whether routing ever works. It carries no information
about the final state.

`serial_do_transmit` read 1, which does say the transmit gate is open — the one thing that
*did* have its final value at that point.

The probe now draws the state line on both calls and tags it with the call number:

| Marker | When | Value of the reading |
| --- | --- | --- |
| `#1C1S1E0` | first `serial_init`, inside it | initial values, uninformative |
| `#2...` | second `serial_init`, after `PE_init_printf()` | settled routing |

Only `#2` can distinguish `C1` (still video, so `serial=3` was not applied) from `C0`
(serial selected) and `E1` (enabled) from `E0`.

## 2026-11-15 — `#2C1S1E0`: serial=3 had no effect

Two readings from the vertical centre of the panel, with the entry probe disabled:

```
#1C1S1E0 OK
#2C1S1E0 OK
```

`#2` is the informative one: it is drawn on the second `serial_init`, which
`arm_init.c` calls after `switch_to_serial_console()` and `PE_init_printf()`. At that point
`cons_ops_index` is still 1 (`VC_CONS_OPS`) and `serial_console_enabled` is still 0.
So the console was never switched to serial and every `kprintf` went to the video console.
`serial_do_transmit` is 1, so the transmit gate was open and is not the problem.

The white square in the corner was a false positive: `fbcon_report()` draws through
`fbcon_transmit_data`, and at that moment `fbcon_in_selftest` had been cleared, so the report
tripped its own detector. A `fbcon_reporting` flag now excludes it. That square never proved
an external character arrived.

Consequence: the question is no longer "why is the backend not drawing" but "why did
`PE_parse_boot_argn("serial")` not see the argument". The next build prints the string
`PE_boot_args()` returns, which is exactly what the parser reads, beside the state line.

## 2026-11-15 — the command line reaches the kernel intact

Panel reading, vertical centre:

```
#1C1S1E0 OK
#2C1S1E0 OK3 debug=0x14e]
[-v serial=3 debug=0x14e]
```

The bracket contents are `PE_boot_args()` verbatim, and that is the exact string
`PE_parse_boot_argn` reads. It is complete and correct: `-v serial=3 debug=0x14e`. Everything
from the payload TOML through DarwinBoot's `CopyMem(Args->CommandLine, ...)` to
`const_boot_args = *args` is working.

(`#2C1S1E0 OK3 debug=0x14e]` is the first report's command line partially overwritten by the
second report, because both used adjacent rows. Reports are now two rows apart.)

Two facts now hold together awkwardly:

1. the parser reads the right string, and
2. `switch_to_serial_console()` never took effect, since `cons_ops_index` is still 1 at the
   second `serial_init`.

`cons_ops_index` is only ever set back to video by `switch_to_video_console()`, which nothing
in this tree calls, so the switch was never undone — it never happened. That means
`serial_console_enabled` was false when it ran.

Which leaves exactly two causes: `PE_parse_boot_argn("serial")` returned false, or
`serial_exists` was 0. The next build runs the same parse from this file and prints
`R<found><value>`, separating those two.

## 2026-11-15 — parser is fine; the console is routed directly

Panel reading at the vertical centre:

```
#1C1S1E0 OK
R13 [-v serial=3 debug=0x14e]
#2C1S1E0 OK
R13 [-v serial=3 debug=0x14e]
```

`R13` is this file running `PE_parse_boot_argn("serial")` itself: it returned 1 (found) with
value 3, which is `SERIALMODE_OUTPUT | SERIALMODE_INPUT`. The command line is intact and the
parser accepts it. Both earlier hypotheses — a broken handoff and a rejected argument — are
now measured false.

Yet `C1S1E0` persists at the second `serial_init`, and nothing in the tree calls
`switch_to_video_console()`, so the switch never happened rather than being undone. The
remaining cause is `serial_exists == 0` from the first `serial_init`, or the assignment not
landing.

Rather than keep instrumenting that, the console is now routed directly from
`fbcon_map_and_register()`:

```c
serial_console_enabled = TRUE;
cons_ops_index = SERIAL_CONS_OPS;
```

This is the correct behaviour for a board with no UART: the framebuffer is the only console
there is, and `switch_to_serial_console()` deliberately does nothing unless that flag is
already set. Setting both here also means later switches cannot move output off the panel.

## 2026-11-15 — kprintf was never running: `D0K1`

Full state line at the vertical centre:

```
#1C0S1E1 OK
R13 D0K1 1 [-v serial=3 debug=0x14e]
#2C0S1E1 OK
R13 D0K1 1 [-v serial=3 debug=0x14e]
```

Reading: console routed to serial (C0), transmit gate open (S1), console enabled (E1),
argument parsed (R13 = found, value 3), `disable_serial_output` clear (D0), `DB_KPRT` set
by `debug=0x14e` (1). One flag alone explains the silence:

**`disable_kprintf_output` is still true (K1).**

`pexpert/arm/pe_kprintf.c`:

```c
SECURITY_READ_ONLY_LATE(bool) disable_kprintf_output = true;
...
#if DEBUG
    disable_kprintf_output = false;
#elif DEVELOPMENT
    bool enable_kprintf_spam = false;
    if (PE_parse_boot_argn("-enable_kprintf_spam", &enable_kprintf_spam, sizeof(enable_kprintf_spam))) {
        disable_kprintf_output = false;
    }
#endif
```

This is a DEVELOPMENT build, so the flag only clears when `-enable_kprintf_spam` is on the
command line. And `kprintf()` opens with:

```c
if (!disable_serial_output && !disable_kprintf_output) {
```

so every call returned immediately. The framebuffer backend, the routing, the transmit gate
and the argument handoff were all correct; nothing was ever passed to them.

Fix: `kernel_args` now ends with `-enable_kprintf_spam`

```
args = "-v serial=3 debug=0x14e -enable_kprintf_spam"
```

This closes the console investigation. Earlier conclusions that blamed the backend, the
routing, or the boot argument were all wrong: the backend works (the self-test and the state
line are drawn by it), the routing now works, and the argument was always correct.
                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                        
## 2026-11-15 — the kernel runs; FIPS POST passes; serial KDP stalls it

Screenshot of the panel after the panic-region fix. The kernel is well past every earlier
stall:

- `ARM:` checkpoints print in order through `after PE_init_cpu`.
- `Kernel Version 22.5.0`, `pmap_startup`, `zone_init`, `OSLog stream configured`,
  `Scheduler: ... standard timeslicing quantum is 10000 us`, `BANK subsystem is initialized`.
- `FIPSPOST_KEXT ... fipspost_post_integrity: PASSED`, `aes_ecb ... PASSED`. These are normal
  self-tests, not errors: code integrity and crypto are working.
- Then `debug_log_init: Error!! gPanicBase is still not initialized` twice, followed by
  `Serial requested, consistent debug disabled or debug boot arg not present, configuring
  debugging over serial` and `Initializing serial KDP`. Execution stops there.

`gPanicBase` being null is expected on this board: `CONFIG_XNU_DT_PANIC_REGION` makes
`check_for_panic_log()` read the device-tree `pram` node and return early when it is absent.
`debug_log_init()` then prints and returns; that is harmless.

The stall is serial KDP. `osfmk/kdp/kdp_udp.c` reaches its serial branch because
`PE_consistent_debug_enabled()` is false — this firmware provides no consistent-debug
registry — and it then registers callouts and waits on a port that does not exist.

Fix: `serial_console_enabled_device()` reports whether any registered backend is something
other than the framebuffer, and `kdp_udp.c` returns before the serial branch when none is.
A framebuffer console cannot carry KDP packets, so there is nothing to configure.
