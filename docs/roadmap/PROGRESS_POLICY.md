# LavOS Progress Calculation Policy

Date: 2026-12-27

## Core Principle
Progress metrics in `README.md` and `docs/assets/progress/*.svg` are generated **deterministically** from the canonical machine-readable ledgers:

- [`docs/STAGE0_3_BACKLOG.json`](../STAGE0_3_BACKLOG.json) (61 deduplicated Stage 0–3 requirements)
- [`docs/optimization/OPTIMIZATION_BACKLOG.json`](../optimization/OPTIMIZATION_BACKLOG.json) (7 optimization workstreams `OPT-01`–`OPT-07`)

No external badge services are used. No hand-edited percentages are allowed inside generated markers.

## Accepted vs Non-Accepted States
- **Validated (host/emulator/hardware):** `HARDWARE_VERIFIED`, `EMULATOR_VALIDATED`, `HOST_VALIDATED`.
  - Shown separately from **Physical-Verified** (`HARDWARE_VERIFIED`) so host/emulator success is never misrepresented as silicon acceptance.
- **Not yet accepted:** `TODO`, `IN_PROGRESS`, `SOURCE_SUPPORTED`, `IMPLEMENTED`, `HARDWARE_PENDING`, `BLOCKED`, `DEFERRED`.
- **Excluded (only with documented reason):** `SUPERSEDED`, `NOT_APPLICABLE`.

## Formula
For any scoped ledger set `S`:

```text
validated_ratio = count(state in {HARDWARE_VERIFIED, EMULATOR_VALIDATED, HOST_VALIDATED}) / count(applicable)
hardware_ratio  = count(state == HARDWARE_VERIFIED) / count(applicable)
```

- `IMPLEMENTED` and `SOURCE_SUPPORTED` do **not** count as validated.
- `BLOCKED` and `DEFERRED` do **not** count as completed.
- Unscoped future stages (**Stage 4–7**, **Phases 10–13**) are displayed as **Not Started / Unscoped** — never assigned a fabricated denominator or averaged into Stage 0–3 percentages.
