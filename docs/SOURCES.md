# Source registry

All revisions read on 2026-11-13.

## Primary

| Name | URL | Revision | Note |
|---|---|---|---|
| UniXNU | https://github.com/UniXNU/UniXNU | `7d85ede80092050f4d87f72ac7229bb605ce07fb` (main) | official tree, cloned fresh |
| realme kernel AndroidR | https://github.com/realme-kernel-opensource/realmeGT-Neo2_AndroidR-kernel-source | `076f8d81d2cb7b9a1ebc444b4b9b27c877defb5e` | official, 2021-11-02 |
| realme kernel AndroidT | https://github.com/realme-kernel-opensource/realme_GTneo2-Q5pro-GTMasterExploratory-AndroidT-kernel-source | `bcb4c2dc361921c06ded49154d595ad428ee2ced` | official, 2023-04-25 |
| Mu-Silicium v3.7 | https://github.com/Project-Silicium/Mu-Silicium | tag `v3.7` = `1a25cfd678d0061483b4cebd1b4339a01ce5cfe5` | bitra package + DTB |

## Reference device repositories

| Name | URL | Revision |
|---|---|---|
| UniXNU-alioth | https://github.com/FFT-infra/UniXNU-alioth | shallow, `board.toml` read |
| UniXNU-apollo | https://github.com/Pistachio-Project/UniXNU-apollo | shallow, `board.toml` + `os-profiles/ios-16.5-20F66` read |
| device_realme_bitra (SathamHussainM) | https://github.com/SathamHussainM/device_realme_bitra | `847ca40f6f86b41e7acfe1e5ecba6e6945f2e2b0` |
| device_realme_bitra (Palyrim) | https://github.com/PalyrimOS-Devices/device_realme_bitra | `ff2eefa60baa963eff70cc8a8d10c0b9b2b08e2e` |

## Feeds selected from the alioth record

| Feed | URL | Commit |
|---|---|---|
| sm8250 common | https://github.com/FFT-infra/UniXNU-sm8250-common | `a67a9bf33e44b29c275d13225633ec3475c38461` |
| ShengUfs (SM8250 stream) | https://github.com/FFT-infra/NativeUfs-alioth | `d6bd207347cb9c870452ff7d2e6ae488b9b13feb` |

Alternative SM8250 common repositories exist (`ht94911/UniXNU-sm8250-common` @ `31af31c6…`,
`Pistachio-Project/UniXNU-sm8250-common` @ `13f1d873…`). They are not interchangeable: each carries a
different `soc.toml`, `dts/sm8250.dtsi` and patch series. Pick one after diffing them against bitra's needs.
