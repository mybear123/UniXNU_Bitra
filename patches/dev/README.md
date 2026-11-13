# Development patches

Not applied by the build. These are diagnostics kept for reproduction.

| File | Target | Purpose |
|---|---|---|
| `0001-darwinboot-trace.patch` | `UniXNU/drivers/DarwinBoot` (submodule) | Nine `Print()` calls covering every step of `Boot()`: entry, input check, filesystem, open volume, reading the kernel, kernel status and size, parsing, parse status with base/end, reading the ADT, ADT status and size. Needed because the original code prints only on failure and returns silently from `HandleProtocol`/`OpenVolume`, which makes a stall indistinguishable from a rejected boot. |

`drivers/DarwinBoot` points at `UniXNU/DarwinBoot` upstream, so the change lives on the
local branch `bitra-trace` (commit `2922cee`) until a fork repository exists to push it to.
