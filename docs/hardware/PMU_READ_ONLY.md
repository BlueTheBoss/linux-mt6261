# MT6261 PMU & Battery Read-Only Register Reference (`CL-08` / `S1-12`)

Date: 2026-12-27  
Status: **`HOST_VALIDATED`** (source-backed read-only audit; no physical PMU writes or charging modifications authorized).

Provenance: pinned `references/re-mt6261` (`630d5e3652751ba615e855f7d25c2177e86890c7`), `firmware/hal/mt6261.h` and `firmware/hal/pmu.c`.

## Read-Only Status Registers (`PMU_BASE = 0xA0700000`)

All accesses must be **16-bit (`readw`)**. Do **not** perform 32-bit reads/writes on PMU registers (adjacent offsets are separate control words; `mt6261.h` explicitly documents the 16-bit width).

| Register | Address | Bit(s) | Name | Read-only Meaning |
|---|---|---:|---|---|
| `PMU_CHR_CON0` | `0xA0700A00` | `4` | `CHR_CON0_CHR_EN` | Hardware charger enabled flag |
| `PMU_CHR_CON0` | `0xA0700A00` | `5` | `CHR_CON0_CHRDET` | VBUS / charger presence (`1` = present) |
| `PMU_CHR_CON0` | `0xA0700A00` | `6` | `CHR_CON0_VCDT_LV_DET` | `1` = VBUS >= LV threshold (valid); `0` = under-voltage |
| `PMU_CHR_CON0` | `0xA0700A00` | `7` | `CHR_CON0_VCDT_HV_DET` | `1` = VBUS over-voltage detected |
| `PMU_CHR_CON1` | `0xA0700A04` | `2` | `CHR_CON1_CV_DET` | Constant-voltage regulation detected |
| `PMU_CHR_CON5` | `0xA0700A14` | `3` | `CHR_CON5_OV_DET` | Battery over-voltage detected |
| `PMU_STRUP_CON0` | `0xA0700A80` | `11` | `STRUP_CON0_THR_PWROFF` | Thermal power-off fault flag |

## Explicitly Unknown / Not Directly Readable

- **Battery voltage (`vbat_mv`) and charge current (`isense_mv`):** require AUXADC sampling (`PMU_AUXADC_CON` at `0xA0700094`). Not directly available from static PMU register reads without an explicit, verified AUXADC conversion sequence.
- **Battery percentage (SoC):** no validated OCV/fuel-gauge curve exists for the Lava A3 pack; do **not** invent a percentage mapping.
- **Backlight / watchdog:** `PMU_ISINK_CON0(0..3)` (`0xA0700C00 + n*0x10`) are already used read-write by the physically verified LavBoot LCD backlight path (`value = 67`); `PMU_CHR_CON9` (`0xA0700A24`) controls the charger watchdog and must **not** be modified by read-only reporting.

## Safety Boundary

- No charger enable/disable writes.
- No threshold, current-limit, thermal, or voltage-regulation modifications.
- A future Linux `power_supply` read-only driver (`S3-18`) may expose `ONLINE` (`CHRDET`), `STATUS` (charger enable/fault bits only), and `HEALTH` (HV/LV/OV/thermal flags) without reporting fabricated voltage or capacity.
