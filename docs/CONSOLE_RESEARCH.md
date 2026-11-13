# Console on xnu-8796: prior art

## The problem

`_PE_create_console` (measured, this board) hard-codes Apple's trampoline:

```asm
mov  w0, #0xc000
movk w0, #0x3c0f, lsl #16     ; 0x3C0FC000
bl   _ml_io_map_wcomb
ldr  w8, [x0]                 ; CRBT / CMSH / UNFK
```

0x3C0FC000 is not bitra's framebuffer, so the magic check fails and the console is installed
over a buffer the kernel then zeroes. Since `GopFramebuffer` targets iPadOS 17.7/27.0 only and
fails to compile against iOS 16 headers, nothing replaced this path.

## Reference: sing0626/UniXNU-marble

POCO F5 (marble, SM7475), **iPhone iOS 16.7.16 / 20H392, XNU 8796** — the same kernel version
this port uses. Its F5 reached the real iOS Hello screen, so this is working prior art, not a
sketch.

It does **not** patch `_PE_create_console`. It installs a framebuffer backend for the serial
console in `pexpert/arm/pe_serial.c`, so `kprintf` output is drawn as pixels:

```c
static uint32_t fbcon_width, fbcon_height, fbcon_stride, fbcon_cols, fbcon_rows, fbcon_col, fbcon_row;
static volatile uint32_t *fbcon_base;

static void fbcon_transmit_data(uint8_t c) {
    if (c == '\r') { fbcon_col = 0; return; }
    if (c == '\n') { fbcon_newline(); return; }
    const unsigned char *glyph = iso_font + c * 16;
    /* 8x16 glyph expanded to fbcon_base at FBCON_SCALE */
}
```

Where the buffer comes from:

```c
/* Phone ADT has no marble-fbcon node. DarwinBoot copied the GOP
 * framebuffer into boot_args, and PE_init_platform saved it here. */
if (PE_state.video.v_baseAddr == 0 || PE_state.video.v_depth < 32) return;
fbcon_width  = (uint32_t)PE_state.video.v_width;
fbcon_height = (uint32_t)PE_state.video.v_height;
fbcon_stride = (uint32_t)PE_state.video.v_rowBytes;
fbcon_map_and_register(PE_state.video.v_baseAddr, stride * height);
```

It is hooked from `serial_init()` and falls back to the existing path when `gPESF` is set.

## Why this transfers to bitra

| Item | marble | bitra |
| --- | --- | --- |
| Kernel | xnu-8796 | xnu-8796 (identical) |
| Framebuffer source | GOP via boot_args | same; DarwinBoot prints `DARWINBOOT: video base=...` |
| UART | none | none |
| Font | XNU's own `iso_font` | present: `_iso_font` at `0xfffffff0079cbdd8` |
| PE state | `PE_state.video` | present: `_PE_state` at `0xfffffff0071f4078` |

Both symbols already exist in this kernel, so the backend needs no new data sources.

## Difference to keep in mind

marble keeps the console drawing over the GUI and offers `marblefb_noconsole=1` to stop it.
For bring-up the console must stay on, and the panel is scanning the boot framebuffer out
already (the same buffer DarwinBoot paints the colour bars into), so nothing extra has to be
enabled to see it.
