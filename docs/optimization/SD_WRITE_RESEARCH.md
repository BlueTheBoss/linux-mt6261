# OPT-01 — Physical SD Write (`CMD24`) Research (`S3-13`)

Date: 2026-12-27  
Status: **`EMULATOR_VALIDATED`** (virtual-only `patches/0040`); physical write **`DEFERRED`** awaiting approved disposable test card.

## Comparison: Virtual `patches/0040` vs Physically Verified BareOS (`sd.c`)

Provenance: pinned `references/re-mt6261/firmware/hal/sd.c:67–115`.

| Aspect | Virtual `patches/0040` (`CONFIG_MMC_MT6261_VIRT_RW`) | Physically Verified `sd.c` | Action for Physical Candidate |
|---|---|---|---|
| `CMD24` word | `0x2898` (`opcode=24 \| resp=1<<7 \| DTYP=1<<11 \| RW=1<<13`) | Identical formula (`sd.c:90–95`) | Verified |
| Entry `SDCBUSY` wait | Checks `SDC_STA & 1` | **`250 ms`** GPT4-timeboxed (`sd.c:71–77`) — physical card holds `SDCBUSY` up to `~200 ms` after `CMD24` | Enforce `>= 250 ms` busy wait |
| `CMD24` response timeout | Uses shared helper timeout | **`100 ms`** (`sd.c:100–108`) — back-to-back writes answer late | Enforce `>= 100 ms` cmd wait |
| FIFO transmit | Polls `MSDC_STA & BIT(0)` per word, writes `MSDC_DAT` | PIO word loop + `msdc_clear_fifo()` on error | Add FIFO clear on error |
| Data completion | Polls `SDC_DATSTA` (`BIT(0)` done, `BIT(1)` TO, `0x3fc` CRC) & `!(SDC_STA & 1)`, `500 ms` budget | Same registers | Verified structurally |
| Default policy | `default n` (`CONFIG_MMC_MT6261_VIRT_RW`) | Opt-in only | Keep default **read-only** |

## Safety Gate Before Physical Testing
- Never modify or format the user's primary 32 GB SD card.
- Physical `CMD24` testing requires a **separately approved disposable test card**.
