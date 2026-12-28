# Product engineering evidence

## PE-01 integrated LavEmu candidate

- Report: [`pe01-integrated-lavemu.json`](pe01-integrated-lavemu.json)
- Native LCD capture: [`pe01-integrated-lavemu-home.png`](pe01-integrated-lavemu-home.png)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: exact fresh unified GUI-profile Image, retained v6 LavShell, direct-image
  mode, synthetic progressing RTC. It does not validate persistent boot,
  physical timing, or the full recovery matrix.

## PE-02 time ABI and native diagnostic

- Report: [`pe02-time-abi-lavemu.json`](pe02-time-abi-lavemu.json)
- Level: `EMULATOR_VALIDATED`; `hardware_verified` is `false`.
- Scope: fresh 53-patch development Image, retained v6 shell, a one-sample
  `lavtime` run through virtual USB serial, synthetic RTC, and accelerated
  LavEmu timers. It confirms the corrected 32-bit libc/kernel time ABI and
  diagnostic command path. It does not establish physical timer rate or
  explain the earlier hardware calendar symptom.
