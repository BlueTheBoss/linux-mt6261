# LavOS Progress Calculation Policy

Date: 2026-12-27

## Core Principle
Every metric in `README.md` and `docs/assets/progress/*.svg` is derived **deterministically** from the canonical machine-readable ledgers:

- [`docs/STAGE0_3_BACKLOG.json`](../STAGE0_3_BACKLOG.json) (61 deduplicated Stage 0–3 requirements)
- [`docs/optimization/OPTIMIZATION_BACKLOG.json`](../optimization/OPTIMIZATION_BACKLOG.json) (7 optimization workstreams `OPT-01`–`OPT-07`)

Validation coverage is **never** conflated with strict completion. Host validation, emulator validation, and physical silicon verification are **not** interchangeable.

## Requirement-Specific Acceptance
- A **host-only** requirement is accepted when `state in {HOST_VALIDATED, EMULATOR_VALIDATED, HARDWARE_VERIFIED}`.
- An **emulator** requirement requires `EMULATOR_VALIDATED` or `HARDWARE_VERIFIED`.
- A **physical hardware** requirement requires `HARDWARE_VERIFIED`.
- `IMPLEMENTED`, `SOURCE_SUPPORTED`, `IN_PROGRESS`, `TODO`, `HARDWARE_PENDING`, `BLOCKED`, and `DEFERRED` do **not** count as accepted.
- `SUPERSEDED` and `NOT_APPLICABLE` are excluded only with documented justification.

## Reported Metrics (Strictly Separate)
1. **Strict acceptance progress:** accepted applicable mandatory requirements ÷ all applicable mandatory requirements.
2. **Host validation coverage:** items reaching `HOST_VALIDATED` or higher ÷ applicable items.
3. **Emulator validation coverage:** items reaching `EMULATOR_VALIDATED` or higher ÷ applicable items.
4. **Physical verification coverage:** items reaching `HARDWARE_VERIFIED` ÷ applicable items.
5. **Blocked / Deferred counts:** reported explicitly and never counted as complete.
6. **Future unscoped stages (Stage 4–7, Phases 10–13):** reported as *Not started / Unscoped* — never assigned a fabricated denominator or averaged into Stage 0–3 percentages.
