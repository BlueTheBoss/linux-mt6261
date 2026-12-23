# Battery-installed RAM probe runbook

This runbook lets the owner perform the timed device actions. It uses the
existing 20-byte standalone probe and the pinned legacy BootROM tool. It
does not write flash or rebuild Linux. The probe sets the documented keypad
LED output and loops in SYSRAM; it does not return to the DA.

## Preconditions

- Battery installed; no electrical changes or battery bypass.
- Use the documented legacy BROM entry method: power off, hold `0` or `*`,
  then connect USB.
- Wait until BootROM is enumerated as `0e8d:0003` and the host can establish
  a `mtk_dump connect` session.
- The user should be ready to observe and time the keypad LED before the
  jump command starts. USB enumeration is not an execution-state signal.
- Do not run any flash, erase, restore, or firmware-update command.

## Reuse the verified probe

Run from the repository root. The probe must be retransferred after reset:
SYSRAM contents were observed to differ after a previous idle interval.
Transfer and readback are combined so the jump is not issued unless `cmp`
passes:

```sh
references/re-mt6261/mediatek_flash/mtk_dump connect \
  send_da build/out/mt6261/standalone-probe/probe.bin 0x70008800 0 \
  read32 0x70008800 20 /tmp/mt6261-probe-check.bin
cmp build/out/mt6261/standalone-probe/probe.bin /tmp/mt6261-probe-check.bin
sha256sum /tmp/mt6261-probe-check.bin
```

Expected probe SHA-256:

```text
73593dc242a473d592b794ce5a38d34d59583c0d65be59d160f7af14c4dbaace
```

If the transfer command fails or `cmp` fails, stop. Do not issue the jump.

## Test A: host process exits after jump

Start timing when the command is launched, then run:

```sh
references/re-mt6261/mediatek_flash/mtk_dump connect jump_da 0x70008800
```

Observe the LED continuously for 30 seconds after the command exits. Record
whether it turns on, the approximate time it turns off, and whether the
phone visibly returns to BootROM/BareOS. Do not infer reset from USB ID or
enumeration alone.

## Test B: passive libusb handle remains open

After the documented BROM recovery/re-entry, repeat the transfer and exact
readback above. Prepare to observe the LED, then run:

```sh
build/out/mt6261/host-tools/mtk_dump_hold/mtk_dump_hold \
  --hold-after-jump 30 connect jump_da 0x70008800
```

The tool should print `holding libusb session for 30 seconds`. It sends no
protocol traffic during this interval. Record LED-on time, LED-off time,
whether it remains on through the 30-second hold, and any visible restart.
This compares passive handle retention with the process-exit run; it does
not test active USB traffic after the jump.

## Record the outcome

For each run capture:

- battery installed and USB connected;
- whether BootROM was responding immediately before transfer;
- transfer/readback result and hash;
- exact command and host exit/hold timing;
- LED onset and duration (use a stopwatch if available);
- visible display/boot behavior;
- whether another `mtk_dump connect bl_ver` succeeds after the observation.

The last query is a new host communication and may affect the observed
session; record it only after the timed LED observation. Keep its result
separate from the LED evidence. Do not restore the saved SYSRAM bytes while
the probe may still be running. Recovery by reset is the documented boundary
for ending the test.

## Interpretation limits

- LED on confirms the probe reached its MMIO store.
- LED staying on through a timed interval is evidence of sustained
  indication, not proof of CPU state by itself.
- LED going off does not identify watchdog, PMU, reset, or LED-controller
  behavior.
- A passive handle cannot provide a command response if the probe does not
  service USB. Legacy BareOS uses an actively polled USB console, but that
  behavior has not been established for this standalone probe.
- Do not proceed to Linux or persistent installation based only on this
  probe. See [persistent installation readiness](PERSISTENT_INSTALLATION_READINESS.md).

## One-command Linux RAM attempt

For the battery-assisted Linux test, the owner still performs the precisely
timed BootROM entry. After BootROM is visible, run from the repository root:

```sh
python3 tools/mt6261/lavos_boot.py status
python3 tools/mt6261/lavos_boot.py boot
```

`boot` validates the already audited Image/package/stage hashes and package
CRC, sets the previously used cache/remap controls, sends the package and
stage, reads back both complete RAM ranges plus the controls, then clears
the stage status, reapplies cache/remap in the same BootROM command session
as the stage jump, and makes one bounded checkpoint read attempt. It writes
host logs and any readbacks under ignored `build/out/mt6261/hardware/`.
Expect several minutes for transfer/readback. Keep the battery installed.
Do not interrupt the host command once it starts. No flash command exists in
this utility.

The status command only sees USB VID/PID and cannot confirm that BootROM
protocol commands will work. The boot command fails before handoff if an
artifact, transfer or RAM readback check fails. After a jump, unavailable
checkpoint readback is recorded as unavailable; it is not interpreted as a
boot failure or success. Only fresh stage status or valid kernel trace bytes
establish those checkpoints. Do not manually reset after a jump until the
tool finishes its one checkpoint collection attempt.
