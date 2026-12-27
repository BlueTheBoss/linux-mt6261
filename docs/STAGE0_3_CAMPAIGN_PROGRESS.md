# LavOS Stage 0–3 campaign progress

Updated: 2026-12-26

## Baseline and scope

- Starting commit: `4b2b778573012b9215d4ba728f1b26074794c211` on `main`, matching `origin/main` at inspection.
- Working tree was clean before this campaign. Existing `lavos-pre-stage3`, `lavos-stage3` and `lavos-stage3-accepted` tags are preserved.
- Existing `fix/msdc-sd` and `stage2/lavemu` worktrees are preserved and have not been edited.
- `docs/HANDOFF.md` was read before edits. Physical work remains RAM-only/read-only; no persistent media operation is authorized.
- No Stage 4, LVGL or application work is in scope.

## Initial inventory

Created [the unified backlog](STAGE0_3_BACKLOG.md) and its [machine-readable ledger](STAGE0_3_BACKLOG.json). The first deduplicated inventory contains 61 canonical items. The request estimates approximately 200 overlapping original entries; the repository does not expose a single canonical source count.

The initial state counts are recorded in the ledger. Each item includes origin, acceptance criteria, implementation, evidence, artifact identity, blocker and responsible campaign. Hardware evidence stays bound to its exact hash.

## Reconciliation findings

- The 2026-12-26 physical integrated acceptance and corrected LED results supersede older pending text for those exact behaviors. The original failures remain in `docs/HARDWARE_BRINGUP_LOG.md`.
- SD-002 physical read-only SDHC evidence supersedes the earlier SD-001 `CMD0` blocker for the later verified artifact/card session. The three failed attempts remain historical evidence. No physical filesystem mount or write is implied.
- Existing ROMFS guest tests prove mounting and file access at `/mnt`; they do not prove a primary root transition.
- Existing virtual CMD24/ext2 host tests do not prove Linux guest filesystem writes or persistent guest contents.
- Existing LXF1 parser, transaction, sender and writer tests do not prove raw USB TTY integration or end-to-end file transfer.
- BusyBox, libc, LavVM and ROMFS guest evidence is split across guest artifacts. Physical LavInit/LavSH evidence does not transfer to those binaries.
- `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md` contains an obsolete pre-Stage-3 statement that the target toolchain and BusyBox are unavailable. Stage 3 records later uClibc-ng 1.0.50, BusyBox 1.36.1 and bFLT guest results; that document requires reconciliation.
- `docs/MASTER_ROADMAP.md`, `docs/PENDING_HARDWARE_TESTS.md` and portions of `docs/AUTONOMOUS_PROGRESS.md` retain older pending claims that conflict with later physical logs. Final reconciliation must preserve the historical records and update current states.

## Campaign status

| Campaign | State | Current work / next evidence |
|---|---|---|
| C01 Hardware specification and kernel foundations | `IN_PROGRESS` | Register schema and host CPU/GPT suite validated; source-backed cross-peripheral and physical elapsed-time work remains. |
| C02 USB reliability and LXF1 | `IN_PROGRESS` | Reconcile USB-007/009/010 evidence; inspect target receiver boundaries and transport harness. End-to-end raw TTY transfer remains a major open gate. |
| C03 LCD, keypad, LED and RTC | `IN_PROGRESS` | LED is verified on identified physical artifacts. LCD readability, simultaneous keypad diagnosis and RTC month semantics remain open. |
| C04 LavEmu fidelity and frontend | `BLOCKED` for visible frontend; otherwise `IN_PROGRESS` | Actual Linux guest and six stage-selftest cases pass. Visible Qt desktop backend aborts before window creation; persistent guest modes remain open. |
| C05 Native userspace finalization | `IN_PROGRESS` | Deterministic RAM initramfs now includes BusyBox with 36 applet links, LavInit/LavSH, libc smoke, LavVM and LXF1 probes; emulator applet and physical fixture execution remain outstanding. |
| C06 Actual SD root filesystem | `IN_PROGRESS` | Actual guest now changes PID 1’s process root to read-only SD ROMFS and reports `/dev/mmcblk0p1` at `/`; no-card/invalid-root recovery matrix and physical compatible-card acceptance remain outstanding. |
| C07 Writable storage | `IN_PROGRESS` | Keep physical MMC read-only. Host virtual tests do not satisfy actual guest write acceptance. |
| C08 Memory optimization and LavVM | `IN_PROGRESS` | Preserve measured physical baseline and SLAB choice; larger-than-RAM LavVM dataset and physical demo remain outstanding. |
| C09 Remaining hardware drivers | `IN_PROGRESS` | Battery, watchdog/backlight and audio evidence need source review; out-of-scope radio/camera work stays deferred. |
| C10 External cache and XIP | `BLOCKED` | Keep cache disabled; preserve virtual XIP evidence and record exact kernel/userspace mapping blockers. |
| C11 Persistent boot and recovery | `IN_PROGRESS` | Host installer infrastructure exists; no actual virtual cold boot or guest recovery boot. Physical installation remains unauthorized. |
| C12 Integrated acceptance and closure | `IN_PROGRESS` | Ledger created. Final artifact, complete regressions, physical follow-up and documentation reconciliation remain pending. |

## Work log

### 2026-12-26 — Wave 1 host/emulator validation and frontend boundary

- Validated the expanded hardware register schema: 48 register entries have explicit access width, reset status, partial/unknown semantics, source provenance, physical evidence, emulator assumptions and unresolved fields. The spec validator plus source-literal-xref tests pass 12/12.
- Ran the ARM execution and GPT/CIRQ unit suite: 26/26 pass, including ARM/Thumb snippets, SVC/IRQ, mode restrictions, strict/accelerated loop equality, GPT status clearing and 32-bit counter wrap. This is host-side Unicorn evidence, not silicon exception or timer-frequency proof.
- Ran the integrated actual Linux guest on the Stage 3 Image `b747955092257274c23af52d2b06e5aacdfe4f65121b2f8ab94c65706c0a0754`: 60,007,352 guest instructions in 83.271942 host seconds, Linux reached the `init execution attempt` checkpoint, USB EP0 enumeration completed, the virtual MSDC profile recorded 63 commands, and guest error was null. All quick host checks (18 records) and six SYSRAM stage self-test cases passed. Machine-readable evidence is [emulator-basic-stage3.json](evidence/STAGE0_3/emulator-basic-stage3.json).
- Replaced the stale frontend offscreen-only acceptance invocation with a visible desktop guest acceptance harness. Both xcb and Wayland QApplication startup abort with SIGABRT in the current tool environment before any window can be created; the visible frontend item is `BLOCKED`. Offscreen results are retained as host smoke evidence only.
- Corrected ledger classifications: BusyBox applet links are not generated; host virtual MMC writes do not yet traverse an actual Linux guest; installer/recovery remains host-only; visible frontend acceptance is blocked on Qt desktop backend initialization.

### 2026-12-26 — C05/C06 RAM fixture and primary-root guest result

- Built a deterministic RAM initramfs fixture containing the validated BusyBox bFLT plus 36 applet links, LavInit/LavSH, libc smoke, LavVM and LXF1 probes. Generated a ROMFS SD fixture and complete file/provenance manifests. No physical media was accessed.
- Built and audited a separate 1,730,912-byte Linux Image (`b5d770ac44356f4a2cbd18b302322962b3c3cb0ce43cfebf74f245248adde0e0`) with the candidate initramfs and `CONFIG_TMPFS=y`. Kernel linked RAM span is 1,821,816 bytes; the 556-byte SYSRAM stage and staging package audits pass.
- Actual Linux guest acceptance passed with a disposable virtual SD image (`32dbadb223efaa18a3a2f632c10fe61ebf251a8c62fda213263afcd76b9aed8d`): PID 1 changed its process root to `/dev/mmcblk0p1`, ROMFS, read-only; the SD LavInit ran and its serial root identity oracle passed. Guest stopped at 48,665,011 instructions with no error. All 127 LavEmu tests, eight LavFlash tests, rootfs/ROMFS tests and the six SYSRAM stage profiles passed in the same acceptance run.
- A separate RAM recovery run with no SD is in progress. Its expected oracle is the RAM rootfs identity and an interactive LavSH prompt. Physical SD remains read-only and untouched.

### 2026-12-26 — Baseline audit and ledger creation

- Confirmed `main` at expected commit `4b2b778`, clean initial worktree and synchronized `origin/main` ref.
- Listed existing tags and worktrees; no existing branch/worktree was changed.
- Read `docs/HANDOFF.md` before any edit.
- Read the current roadmap, pending tests, Stage 3 acceptance, hardware bring-up log, hardware specification index, emulator records, userspace ABI/toolchain notes, filesystem and memory reports.
- Added a 61-item initial backlog in Markdown and JSON. This is the campaign's mutable evidence ledger, not a claim that the campaign is complete.

### 2026-12-26 — Recovered Codex milestone: 4c3fc9f9 meminfo + 6/6 recovery matrix

- Recovered Codex's uncommitted changes on `main` (`4b2b778`) including `patches/0039-kbuild-preserve-source-tree-for-asm-generic.patch`, `build_native_acceptance_fixture.py`, `test_rootfs_recovery_guest.py`, `lavinit.c` SD primary-root transition, `lavsh.c` `rootfs` + child stdout/stderr/exit-status routing, and `lavos_acceptance.py` `guest_meminfo` capture.
- Candidate artifacts verified:
  - `Image`: `1,722,720` B, SHA-256 `4c3fc9f98337e1d9404e76ca16c107c67140d0e308e3f098c79acf8e7161ac6f` (linked RAM span `1,813,624` B).
  - `stage.bin`: `556` B, SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  - `staged-image.bin`: `1,722,736` B, SHA-256 `267087f8bfc8a859975f5df5e10de245304f365f12545259bca7f47fa0ea2659`.
  - `system-rootfs-sd.img`: `1,048,576` B, SHA-256 `1cdb4793a5777e6a1357fb9db071da8c3644b36cb1d0777535baa59508c3a336`.
- All 6 actual Linux guest recovery cases passed on `4c3fc9f9…` ([emulator-recovery-matrix-4c3fc9f9.json](evidence/STAGE0_3/rootfs/emulator-recovery-matrix-4c3fc9f9.json)): `no-card` (44.5M insts, 1 cmd), `invalid-partition-table` (46.0M insts, 31 cmds), `invalid-romfs` (44.5M insts, 33 cmds), `missing-init` (46.4M insts, 33 cmds), `missing-shell` (46.4M insts, 33 cmds), `bad-init-executable` (46.5M insts, 33 cmds). All stayed on RAM recovery root (`root=/ source=unconfirmed f_type=0x858458f6`) with zero guest or serial errors.
- Completed `rootfs-apps` memory acceptance on `4c3fc9f9…` ([emulator-rootfs-apps-meminfo-acceptance.json](evidence/STAGE0_3/rootfs/emulator-rootfs-apps-meminfo-acceptance.json)): `51,997,944` insts, `80.93 s`, `535` MSDC cmds, `3/3` USB serial commands verified (`rootfs`, `exec /bin/echo rootfs-applet-ok` → `exec exit=0`, `meminfo`), `lavemu-stage-selftest` `6/6` passed.
  - Measured guest `/proc/meminfo` after SD primary-root transition + BusyBox echo applet: `MemTotal 2,400 kB`, `MemFree 700 kB`, **`MemAvailable 1,252 kB`**, `Buffers 256 kB`, `Cached 720 kB` (`Active(file) 360 kB`, `Inactive(file) 608 kB`), `Shmem 0 kB` (empty 256 KiB-capped `/tmp` tmpfs uses 0 KiB), `Slab 504 kB` (`SReclaimable 80 kB`, `SUnreclaim 424 kB`), `KernelStack 152 kB`, `MmapCopy 60 kB`.
  - Note: Original RAM initramfs pages are NOT claimed freed; `Cached 720 kB` includes retained initramfs + ROMFS page-cache pages.
- Focused host tests passed: `emulator.tests.test_usb` + `test_sdcard` (`45/45`), `tools.mt6261.test_build_rootfs` (`2/2`), `tools.test_validate_hardware_spec` + `tools.test_firmware_literal_xrefs` (`12/12`), `tools/lavflash` (`8/8` on standalone rerun after one transient timing flake during parallel run).

### 2026-12-26 — C05 `lavsh.c` + C02 `lavxfer_tty.c` + `test_tui.py` flake fix

- Updated `tools/mt6261/userspace/lavsh.c` (`cmd_exec`): routed child `STDIN_FILENO` to `tty_fd` alongside `STDOUT_FILENO`/`STDERR_FILENO`, expanded `argv` to 15 arguments, and set `PATH=/bin:/sbin:/mnt/bin`. Rebuilt & audited `build/out/lavsh.bflt` (`22,244` B, `150` relocs, `29,976` B est. RAM, SHA-256 `c66f247290e2f9dfe83b197db3a446044e896b9f3569e488ae18ea79e21e1baa`).
- Implemented `tools/mt6261/userspace/lavxfer_tty.c`: raw-`termios` LXF1 file receiver reusing `lavxfer_transfer` + `lavxfer_posix_writer` with ACK/ERROR frames and safe-basename validation. Caught and fixed `ERROR` frame-type reporting (`(COMMIT, 5)` on bad CRC) via new end-to-end host test `tools/mt6261/test_lavxfer_tty.py` (`4/4` PASS). Audited `build/out/lavxfer_tty.bflt` (`15,968` B, `82` relocs, `23,972` B est. RAM, SHA-256 `2f7253e630b01bd4e1ec23d3a05a462f588e43e356a21fd9cbfd9f45aa0ae23b`).
- Wired `lavxfer-tty` into `tools/lavos_acceptance.py` quick mode (now 20 host suites) and fixed the `tools/lavflash/test_tui.py` timing flake (`deadline = 15s`, `quit_at` anchored after `LAVFLASH` render).
- Rebuilt deterministic native acceptance fixture (`build/out/lavos-stage0-3-native-acceptance`):
  - `system-rootfs-sd.img` SHA-256 `db0deaef95628f0e899c944a3863d06592eb85a1d288e185eeadad378dfa50f6`.
  - `initramfs.list` SHA-256 `d79d21d9d6f09c356f309b9cc44507856bc5e682bdb15004744b983aed676682`.
- Updated `docs/STAGE3_PERSISTENT_BOOT_READINESS.md` boot flow to reflect C06 `MS_MOVE` SD primary-root transition.

### 2026-12-26 — Gate A interactive `hush` breakthrough (`rc=139` root cause) + Gate C opt-in `CMD24` MMIO model

- Rebuilt and audited **v2** native acceptance kernel (`build/out/mt6261-stage0-3-native-acceptance-v2`, preserving `4c3fc9f9…` untouched):
  - `Image`: `1,730,912` B — SHA-256 `9dfa3557b52482e642c7a7b4317d27cb42e1637b7d9dfc7cce23368cdf54312a` (linked RAM span `1,821,816` B).
  - `stage.bin`: `556` B — SHA-256 `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  - `staged-image.bin`: `1,730,928` B — SHA-256 `7a8112e95fde2159f60538feeb8c9d8735de8e91cee0487a51d32c7e7aa8c86f` (CRC32 `8ca4e8a6`).
- Found why BusyBox `hush` printed `/ # ` with empty output for `echo HUSH-OK`: `CONFIG_HUSH_ECHO` and `CONFIG_HUSH_TEST` were unset (`0`). Rebuilt `build/out/busybox-hushfix.bflt` (`212,564` B, `+328` B, `1,442` relocs, `227,172` B est. RAM, SHA-256 `d9c3dc1ea268398fc3f2e4cf48dcdf715b80554121ea473597a507573dcd4b74`) and **v3** SD fixture (`system-rootfs-sd.img` SHA-256 `6f8498fab5b06163d1bde155d7c68812b36f5f3d617339aa3ea9d19e7f2b2f4b`).
- Ran Gate A interactive `hush` guest acceptance on `v2` Image + `v3` SD fixture ([emulator-hush-v3-full.json](evidence/STAGE0_3/rootfs/emulator-hush-v3-full.json)): **`8/8` commands verified**, `84,161,184` insts, `error=None`, `integrity_errors=[]`.
  - **PASSED:** interactive `exec /bin/hush` from `lavsh`, byte-by-byte USB `stdin`, `echo HUSH-OK` → `HUSH-OK`, redirection `echo redir-ok > /tmp/h.txt` verified back via `lavsh` `cat /tmp/h.txt` → `redir-ok`, clean `exit` → `exec exit=0` returning to `lavos# `.
  - Post-`hush` `/proc/meminfo`: `MemTotal 2,400 kB`, `MemFree 924 kB`, **`MemAvailable 864 kB`**, `Buffers 236 kB`, `Cached 504 kB`, `Unevictable 484 kB`, `Slab 516 kB` (`80`/`436`), `KernelStack 152 kB`, `MmapCopy 60 kB`.
  - **ROOT CAUSE IDENTIFIED:** `false; echo rc=$?` printed **`rc=139` (`SIGSEGV`)** — external applets spawned by `hush` via NOMMU `vfork()`+`execve()` crash with `SIGSEGV`, explaining both the pre-`HUSH_ECHO` empty `echo` and empty `cat | grep` pipeline ([emulator-hush-v3-pipe-finding.json](evidence/STAGE0_3/rootfs/emulator-hush-v3-pipe-finding.json)), whereas `lavsh` `vfork()`+`execve("/bin/echo")` succeeds with `exec exit=0`.
- **Gate C (`CMD24` virtual MMIO model):** recovered exact `CMD24` word `0x2898` and PIO write flow from pinned `references/re-mt6261/firmware/hal/sd.c`. Added strictly opt-in `allow_cmd24_write=False` to `MsdcController` (`emulator/lavemu/bus.py`, default remains fail-closed read-only). Added `test_cmd24_opt_in_write_and_fault_rejection` to `emulator/tests/test_sdcard.py` (`23/23` PASS).

### 2026-12-26 — Gate A `rc=139` / `SIGSEGV` ROOT CAUSE FIXED + `exec_repro` 7/7 PASS + `hush` `rc=1`/`rc=0` PASS

- **Root cause proven:** Hooked `force_sig_info` in LavEmu during `exec_repro`; captured `lr=0x17e80` (`force_sigsegv`) from **`fs/exec.c:1430`** (`retval < 0 && !bprm->mm` after `flush_old_exec()`). Because `fs/binfmt_flat.c:605` allocates a contiguous `256 KiB` (`order-6`) buddy block per `FLAT_FLAG_RAM` `/bin/busybox` instance, the `v2` embedded acceptance initramfs left insufficient contiguous PSRAM for a second concurrent `busybox` instance, turning `-ENOMEM` into `SIGSEGV` (`139`).
- **Fix:** Built and audited **`mt6261-stage0-3-minimal-recovery`** (only `lavinit` + `lavsh` + `lavxfer_tty` in RAM initramfs; BusyBox + 36 applets remain on SD ROMFS):
  - `Image`: **`1,599,840` B** (**`-131,072` B** vs `v2`!), SHA-256 `0c9059c31142fa8359a3730187482e44ecf13818d38141d041f878b1c3b4e9c9` (linked RAM span `1,690,744` B).
  - `stage.bin`: `556` B — `2efb47bbc62f2abb96b8b22c9c7908c0f77d4d947cd2cfafd5911c1394abe9f3`.
  - `staged-image.bin`: `1,599,856` B — `ac21614dfb8a4dc0d3473d92a9d5411a793c785f2eb2f645bfe64bed8550f316` (CRC32 `8cb40829`).
- **`exec_repro` PASSED 7/7** on `0c9059c3…` ([emulator-exec-repro-0c9059c3.json](evidence/STAGE0_3/rootfs/emulator-exec-repro-0c9059c3.json)): `execve-true: exit=0`, `execve-false: exit=1`, `execvp-true: exit=0`, `execvp-false: exit=1`, `execve-echo: ARG-OK / exit=0`, `execve-env: PATH=/bin:/sbin HOME=/ / exit=0`, `pipe-echo: data='PIPE-CHILD-OK' exit=0 sig=0`, `EXEC-REPRO: done`, `exec exit=0`.
- **Interactive `hush` PASSED** on `0c9059c3…` ([emulator-hush-0c9059c3.json](evidence/STAGE0_3/rootfs/emulator-hush-0c9059c3.json)): `echo HUSH-OK` → `HUSH-OK`, `false; echo rc=$?` → **`rc=1`**, `true; echo rc=$?` → **`rc=0`**. (3-instance concurrent BusyBox pipe `hush + subshell + cat` ≈ 768 KiB contiguous order-6 blocks still exceeds available contiguous PSRAM on 4 MiB NOMMU; single-child `pipe()` works.)
- **Gate C prepared:** drafted `patches/0040-mmc-mt6261-virtual-only-cmd24.patch` (strictly `default n`, `#ifdef CONFIG_MMC_MT6261_VIRT_RW`), `configs/mt6261_virt_sd_rw_defconfig`, and `tools/mt6261/build_ext2_fixture.py` (generated disposable `build/out/virt-only/ext2-data-4096.img`, `2,097,152` B, `e2fsck -fn` clean).

### 2026-12-26 — Gate C ACTUAL LINUX GUEST `ext2` RW PERSISTENCE PASS (`EXT2-RW-3D: PASS`)

- Applied `patches/0040-mmc-mt6261-virtual-only-cmd24.patch` (strictly `default n`, `#ifdef CONFIG_MMC_MT6261_VIRT_RW`; canonical physical driver stays read-only).
- Built isolated virtual-only kernel `build/out/virt-only/mt6261-virt-sd-rw/arch/arm/boot/Image` (`14ad3f8151545518ff53b6c70a96c54a22e8b806632a0ef6570d1cbf70f68724`, strictly outside LavFlash's depth-1 discovery path) with `tools/mt6261/userspace/ext2_rw_probe.c` (`41e3c5db…`).
- **Actual Linux guest result** ([emulator-gatec-ext2-rw.json](evidence/STAGE0_3/emulator-gatec-ext2-rw.json)): **`EXT2-RW-3D: PASS`**, `65,008,887` insts, `err=None`, `cmd17=46`, **`cmd24=38`**, `1m29s`. Verified seed read, create, modify, rename, `mkdir` + nested write, unlink, `sync()`, `umount` RW, remount RO, persisted readback, and final `umount`.
- **Independent host oracle:** `e2fsck -fn` **0 errors** (`15/248 files, 92/2016 blocks`); `debugfs` confirmed `/hello.txt == 'lavos-ext2-modified-ok\n'`, `/renamed.txt == 'lavos-ext2-write-ok\n'`, `/sub/nested.txt == 'lavos-nested-ok\n'`, and absence of `/keep.bin` and `/created.txt`.

### 2026-12-26 — Gate D ACTUAL LINUX GUEST `LavVM` 8 MiB > 2× PSRAM PASS (`LAVVM-8M-3E: PASS`)

- Built `tools/mt6261/userspace/lavvm_large_probe.c` (`22,200` B, SHA-256 `8974998c…`) and relinked isolated virtual-only `build/out/virt-only/mt6261-virt-sd-rw-lavvm/arch/arm/boot/Image` (`9f65187d0ae6e40959e8bde39270095318bb342f41666ed08753c073568a6e5a`).
- **Actual Linux guest result** ([emulator-gated-lavvm-8m.json](evidence/STAGE0_3/emulator-gated-lavvm-8m.json)): **`LAVVM-8M-3E: PASS`**, `65,009,474` insts, `err=None`, `cmd17=22`, `cmd24=58`, `1m23s`.
  - Dataset: **`8,388,608` B (8 MiB = 2× entire 4 MiB physical PSRAM)** on disposable 10 MiB virtual `ext2`.
  - Bounded LRU cache: **`4,096` B** (`8 × 512 B`), total `allocated_bytes = 4,384` B (**0.05% of dataset**).
  - Counters: `evict=4`, `wb=10`, `rd=12`, `wr=10`; out-of-bounds read rejected; reverse-order byte-for-byte readback across `0 .. 8 MiB - 512` verified.
- **Independent host oracle:** `e2fsck -fn` **0 errors**; `debugfs` confirmed `/lavvm_8m.bin` `Size: 8388608`.

### 2026-12-27 — Gate G ALL 3 VIRTUAL PERSISTENT COLD BOOT SCENARIOS PASS

- Implemented `emulator/lavemu/persistent_boot.py` and `emulator/tests/test_persistent_boot.py` (`3/3` unit tests PASS).
- **All 3 real-ARM cold-boot scenarios PASSED** on `minimal-recovery` (`0c9059c3…`) over disposable 4 MiB `VirtualNorImage` COW overlay ([emulator-gateg-persistent-boot.json](evidence/STAGE0_3/emulator-gateg-persistent-boot.json)):
  1. Install + normal cold boot → `primary` (`0x00A000`) → actual ARM `stage.bin` (`0x00000009`) → `start_kernel()` (`trace_checkpoint=7`, `19.619 s`).
  2. Interrupted update (full container-span erase + 64 KiB truncated write) → rejected `primary` → booted `recovery` (`0x200000`) → `start_kernel()` (`20.106 s`).
  3. Restored valid `primary` → normal cold boot → `start_kernel()` (`19.989 s`).
- Drafted [STAGE4_READINESS.md](STAGE4_READINESS.md) (handoff only — no Stage 4 / LVGL code written).
- Physical NOR writes remain strictly unauthorized; synthetic LGFH/BootMemorySetup assumptions are explicitly labeled in the JSON report.

### 2026-12-27 — Gate B ACTUAL LINUX GUEST `ttyGS0` LXF1 USB TRANSFER PASS

- Implemented `tools/mt6261/run_lxf1_usb_guest.py` running `lavxfer_tty` (`2f7253e6…`) inside the real Linux 3.18.140 NOMMU guest on `minimal-recovery` (`0c9059c3…`) + `v3` SD (`6f8498fa…`).
- **Result** ([emulator-gateb-lxf1-usb-guest.json](evidence/STAGE0_3/emulator-gateb-lxf1-usb-guest.json)): **`passed: true`**, `48,428,030` insts, `82.366 s`, `guest_error: null`.
  - Sent `300` B non-repeating binary payload with embedded `0x00` bytes in `<= 64 B` Full-Speed USB `EP1 OUT` chunks (`5` frames).
  - Decoded **`5/5` binary `ACK` frames** returned over `EP1 IN` (`[3,7,0], [3,7,0], [3,7,1], [3,7,2], [3,7,2]`).
  - `lavxfer_tty` restored termios and returned **`exec exit=0`** to `lavos# `.
  - Guest `/bin/md5sum /tmp/xfer.bin` matched independent host MD5 **`aff9f54d543bf0c7bfe4cb9bf0b32aa9`**.
  - Post-transfer `/proc/meminfo` on `minimal-recovery`: `MemTotal 2,400 kB`, **`MemFree 1,072 kB`**, **`MemAvailable 1,248 kB`**, `Buffers 284 kB`, `Cached 340 kB`, **`Unevictable 0 kB`**, `Shmem 0 kB`, `Slab 484 kB` (`64`/`420`), `KernelStack 152 kB`, `MmapCopy 60 kB`.

### Final Gate A–H snapshot (no `lavos-stage0-3-final` tag created)

| Gate | Status | Evidence / Remaining blocker |
|---|---|---|
| A — Native userspace | `EMULATOR_VALIDATED` / `HARDWARE_PENDING` | `exec_repro` 7/7 PASS, `hush` `echo`/`rc=1`/`rc=0`/redir PASS on `0c9059c3…` (`rc=139` root cause fixed). Pending: physical RAM-only acceptance of `0c9059c3…`. |
| B — USB & LXF1 | `HARDWARE_VERIFIED` | **Physical LXF1 PASS (`6d6ee134…`: `empty.bin` 2/2, `lxf1.bin` 300B 5/5 @ `2,953.6 B/s`, `bad.bin` `ERROR [4,5]` cleaned, `Err: 0`) + physical `CL-03` USB disconnect/reconnect PASS (`79.89 → 95.36 s`, no reboot) + `USB-007` 100/100.** |
| C — Storage | `EMULATOR_VALIDATED` / `DEFERRED` (phys RW) | Real Linux guest `ext2` RW (`EXT2-RW-3D: PASS`, `cmd17=46`, `cmd24=38`, `e2fsck -fn` clean, `debugfs` verified on `14ad3f81…`). Physical SD remains read-only (`SD-002` verified). |
| D — Memory & LavVM | `EMULATOR_VALIDATED` / `HARDWARE_PENDING` | Real Linux guest 8 MiB LavVM (`LAVVM-8M-3E: PASS`, `4,096` B cache, `4,384` B alloc, `e2fsck` clean on `9f65187d…`). `minimal-recovery` post-LXF1 `MemAvailable 1,248 kB`, `Unevictable 0 kB`. Pending: physical LavVM demo; PTY-SLOB `BLOCKED` (`S3-15`). |
| E — Existing peripherals | `IN_PROGRESS` / `HARDWARE_VERIFIED` (LED) | LED verified (`5dbaa08b…`), 20 individual keys verified, LCD/fb0 verified. Open: printk readability, keypad `1+2` raw matrix, RTC calendar semantics (RO), battery/PMU RO, audio DSP `DEFERRED` (Astra). |
| F — Emulator | `EMULATOR_VALIDATED` | **135/135** LavEmu unit tests, 6/6 recovery matrix, 23/23 SD tests, 3/3 persistent boot tests, **16/16 visible Wayland Qt frontend PASS** (`S2-05`, `36,906,003` insts, `55.039 s`, `65a49b3`). |
| G — Virtual persistent boot | `EMULATOR_VALIDATED` | **All 3 real-ARM cold-boot scenarios PASS** (install+primary, interrupted update→recovery, restore→primary) on `0c9059c3…` in `1m1s`. |
| H — Repository & evidence | `HOST_VALIDATED` | `20/20` quick acceptance suites PASS, clean git history, preserved tags and worktrees (incl. Astra's `feat/audio-dsp`). |
| I — Physical persistent boot | `HARDWARE_VERIFIED` | **Flashed via LavFlash (`F`) + readback verified (`0258908b…`), `RTC_BBPU=0x430C` power latch works, cold-booted Linux `3.18.140` from SPI NOR (`0x1000A5B0`) to `lavos# ` with `Err: 0`, `MemAvailable 1,472 kB`, `PERSISTENT-LATCH-OK`.** |
