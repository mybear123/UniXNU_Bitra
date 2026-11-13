# Phase 0 — Environment, IPSW and reference inventory

Date: 2026-11-13. Host: WSL2, x64, `/dev/sdd`.

## Disk

| Path | Size | Decision |
|---|---|---|
| `~/t870` | 77G | Deleted on user instruction (2026-11-13). No backup retained (user rejected the 360M archive). |
| `~/bitra` | 48G | **Retained pending approval.** Breakdown below. |
| `~/hackios-bitra` | 6.6G | **Retained pending approval.** |
| `~/unixnu-work` | 8.2G | New project root. |

`df -h /` before cleanup: 147G used / 810G avail. After `t870` and `ipsw/members` removal: **73G used / 884G avail**.

### ~/bitra breakdown (measured)

| Subtree | Size | Classification |
|---|---|---|
| `unixnu/` | 37G | Old port attempt + build tree. `unixnu/out/` is 37G alone. |
| `Mu-Silicium/` | 5.5G | Reference clone (re-fetchable). |
| `ipsw-extracted/` | 4.8G | Repackable from the IPSW. |
| `diag/` | 215M | Diagnostic captures. |
| `testpayload/` | 150M | Build artifact. |
| `rel/` | 123M | Build artifact. |
| `venv/` | 117M | Python env (re-creatable). |
| `predl/`, `xbl_extract/`, `abl_extract/`, `lzfse/`, `sysroot/`, `debs/` | < 60M each | Mixed. |

Large files (>500M): `out/bitra/ipados-17.7.11-21H461/.../userdata-root.img` 9.4G, `out/bitra/ios-16.5-20F66/.../userdata-root.img` 8.4G, `out/ipsw/21H461/044-76040-038.dmg` 5.2G, `out/ipsw/20F66/096-04088-077.dmg` 4.7G, `ipsw-extracted/096-04088-077.dmg` 4.7G, plus two more dmg above 2.7G.

Nothing in `~/bitra` is a source of record: its `unixnu` checkout tracks `FFT-infra/UniXNU` at a local merge, which is explicitly not to be inherited.

## IPSW

| Field | Value |
|---|---|
| Path | `~/unixnu-work/ipsw/iPhone10,3_16.5_20F66_Restore.ipsw` (moved out of `~/bitra`) |
| Size | 6,165,698,198 bytes |
| SHA-256 | `c1091c401f67e3aa7cdfeb2cc19e6c79be3c957aae4e097a019e9ccea07d52f2` |
| Hash re-verified after move | yes — identical |
| `unzip -t` | no errors (47s) |
| `BuildManifest.plist` | `ProductVersion 16.5`, `ProductBuildVersion 20F66`, `SupportedProductTypes [iPhone10,6, iPhone10,3]` |
| Erase identity | `d22ap`, `ApChipID 0x8015`, `ApBoardID 0x06` (Update identity identical) |

Members pinned for the board profile (hashed directly out of the archive):

| Member | SHA-256 |
|---|---|
| `096-04088-077.dmg` | `64354ba3475d3c34d6fc531f75585a7b24af0fdb7a3a8a2bdf95c7f351a3f290` |
| `096-04666-078.dmg` | `2279bf443856fcb6a3f00b1fa06a32ba02a66fdf6ab6b12019462c7498aafdd3` |
| `Firmware/all_flash/DeviceTree.d22ap.im4p` | `51e7e42b74fb5e4cf5c7c1eed30b3d79ec829edfe8c0884c2e7839ddf62a4853` |

The two dmg hashes equal the `[ipsw.sha256]` pins of `Pistachio-Project/UniXNU-apollo`'s
`os-profiles/ios-16.5-20F66/profile.toml`, so this archive is the exact image that profile was
built against.

## Cleanup plan (not executed, awaiting approval)

| Action | Reclaims | Risk |
|---|---|---|
| `rm -rf ~/bitra/unixnu/out` | 37G | Loses two built userdata images and the extracted-IPSW cache; both regenerable. |
| `rm -rf ~/bitra/ipsw-extracted` | 4.8G | Regenerable from the IPSW (verified present in `unixnu-work/ipsw`). |
| `rm -rf ~/bitra/Mu-Silicium` | 5.5G | Re-fetchable from GitHub; v3.7 bitra files already preserved under `source/reference/mu-silicium-v3.7-bitra`. |
| `rm -rf ~/bitra/venv ~/bitra/predl` | ~160M | Re-creatable. |
| keep `~/bitra/diag`, `~/bitra/xbl_extract`, `~/bitra/abl_extract` | — | Small, may hold unique device captures. |
| `rm -rf ~/hackios-bitra` | 6.6G | Old HakiOS attempt; no source of record. |

Total reclaimable without touching the IPSW: ~54G.
