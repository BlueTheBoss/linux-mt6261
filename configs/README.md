# Configuration inventory

This is the purpose map for the tracked files in `configs/`; it is not a
second requirement roadmap. Keep validation status and acceptance evidence in
the existing requirement/evidence ledgers. A defconfig is a build input, not a
release artifact or proof that the resulting kernel works on silicon.

There are **53 defconfigs** and one separate generated-artifact manifest.
No defconfig by itself is designated as the production release profile. The
current physically exercised firmware candidate is tracked by its artifact
manifest and evidence, not inferred from a kernel config name.

## Build and reference profiles

| Config | Class and consumer | Validation boundary |
|---|---|---|
| `at91x40_minimal_defconfig` | Linux 3.18.140 AT91X40 host reference; default `make build` config. | `HOST_VALIDATED` size/reference build only; not an MT6261 config. |
| `at91x40_reference_defconfig` | AT91X40 source/config reference required by `scripts/check-env.sh`. | `HOST_VALIDATED`; preserve for reproducibility and source compatibility checks. |
| `mt6261_minimal_defconfig` | Minimal MT6261 ARM7EJ-S/NOMMU development and bring-up profile; `make mt6261-image`. | Build/audit evidence is distinct from physical execution; use `docs/MT6261_BRINGUP.md`. |
| `mt6261_lavos_gui_dev_defconfig` | Current unified GUI development kernel and campaign base; `make gui-image`. | Current Image has host layout audit and LavEmu guest evidence. It is a development candidate, not a release designation. |
| `mt6261_gui_dev_defconfig` | Historical Stage 4 GUI development profile. | Superseded for current builds by `mt6261_lavos_gui_dev_defconfig`; retained while historical docs/evidence refer to it. |
| `mt6261_hardware_acceptance_defconfig` | Hardware acceptance base used by PE-13 reproducibility and LavTest guest work. | `HOST_VALIDATED` / `EMULATOR_VALIDATED` for the referenced runs; physical status is recorded per acceptance item. |
| `mt6261_hardware_acceptance_lcd_a_defconfig` | Isolated LCD A/B acceptance candidate. | Keep separate from the HWA baseline; see optimization LCD comparison evidence. |

## Emulator and optimization profiles

| Configs | Class and intended use | Validation boundary |
|---|---|---|
| `mt6261_emulator_defconfig`, `mt6261_emulator_keypad_defconfig`, `mt6261_emulator_lcd_defconfig`, `mt6261_emulator_lcd_serial_defconfig`, `mt6261_emulator_led_defconfig`, `mt6261_emulator_msdc_defconfig`, `mt6261_emulator_rtc_defconfig`, `mt6261_emulator_rtc_small_defconfig` | LavEmu guest fixtures for base boot, keypad, LCD, serial LCD diagnostics, LED, MSDC, and RTC probes. | `EMULATOR_VALIDATED` only for the named fixture/workload in its evidence record. These are not generic hardware candidates. |
| `mt6261_emulator_rtc_slab_no_pty_defconfig`, `mt6261_emulator_rtc_slob_defconfig`, `mt6261_emulator_rtc_slob_no_pty_defconfig`, `mt6261_emulator_rtc_slob_trace_defconfig` | Matched allocator/PTY experiments and one opt-in trace profile. | Experimental emulator matrix; no profile result alone selects a physical allocator. See `docs/MEMORY_PROFILE.md` and optimization evidence. |
| `mt6261_app_xip_defconfig` | Kernel profile for read-only application-XIP experiments. | `EMULATOR_VALIDATED` for the specifically recorded guest payloads; physical app-XIP acceptance remains separate. |
| `mt6261_virt_sd_rw_defconfig` | Virtual-only SD write acceptance. | Never use as a physical write profile. Writes require the explicit virtual fixture and do not authorize or validate physical media writes. |

## USB, display, storage, and core diagnostic profiles

All configs below are focused diagnostics or acceptance candidates. Their
names describe enabled probes; they do not imply that a driver or test passed.
Use the exact result and physical artifact references in
[`docs/PENDING_HARDWARE_TESTS.md`](../docs/PENDING_HARDWARE_TESTS.md),
[`docs/USB_CONSOLE_ROADMAP.md`](../docs/USB_CONSOLE_ROADMAP.md),
[`docs/MSDC_AUDIT.md`](../docs/MSDC_AUDIT.md), and the optimization evidence.

| Configs | Class and limits |
|---|---|
| `mt6261_usb_attach_probe_defconfig`, `mt6261_usb_ep0_defconfig`, `mt6261_usb_serial_defconfig` | USB PHY attach, EP0, and basic serial diagnostics. EP0/EP1 completeness and physical status vary by patch and identified image. |
| `mt6261_usb_dev_integrated_defconfig`, `mt6261_usb_dev_led_defconfig`, `mt6261_usb_lavboot_defconfig` | Integrated USB/LavBoot and LED acceptance candidates. Refer to exact hardware log entries before treating any behavior as verified. |
| `mt6261_usb_lcd_diag_defconfig`, `mt6261_usb_lcd_pattern_defconfig` | LCD identification and bounded visible-pattern diagnostics; exact panel fidelity/performance remain independent requirements. |
| `mt6261_usb_dev_sd_clock_defconfig`, `mt6261_usb_dev_sd_defconfig`, `mt6261_usb_dev_sd_ext2_defconfig`, `mt6261_usb_dev_sd_identify_defconfig`, `mt6261_usb_dev_sd_inherit_defconfig`, `mt6261_usb_dev_sd_native_defconfig`, `mt6261_usb_dev_sd_romfs_defconfig`, `mt6261_usb_dev_sd_squashfs_defconfig`, `mt6261_usb_dev_sd_vfat_defconfig`, `mt6261_usb_dev_stage3_defconfig` | Staged SD clock, identification, read, filesystem, and integrated probes. The historical attempts are not interchangeable: physical SDHC read evidence does not establish writes or all filesystem profiles. |
| `mt6261_usb_serial_kpd_defconfig`, `mt6261_usb_serial_led_defconfig`, `mt6261_usb_serial_q1_defconfig`, `mt6261_usb_serial_rtc_defconfig`, `mt6261_usb_serial_small_defconfig` | Serial-connected keypad, LED, queue, RTC, and reduced-footprint candidates. Physical evidence is image-specific. |
| `mt6261_usb_serial_msdc_r2_defconfig`, `mt6261_usb_serial_msdc_r2_clock_defconfig`, `mt6261_usb_serial_msdc_r2_clock_fast_defconfig` | Isolated MSDC response-order and inherited-clock experiments. Related-chip response conventions are not proof of MT6261 ordering. |
| `mt6261_usb_serial_slab_no_pty_defconfig`, `mt6261_usb_serial_slob_no_pty_defconfig` | Matched no-PTY allocator diagnostics. Their memory snapshots do not establish PTY-enabled behavior. |

## Toolchain configs (not kernel defconfigs)

| Config | Consumer | Validation boundary |
|---|---|---|
| `uclibc_mt6261_nommu_defconfig` | `tools/mt6261/toolchain/build_nommu_toolchain.sh`; native ARMv5TE NOMMU bFLT sysroot. | Validated native-toolchain path; preserve the Linux 3.18 32-bit time ABI. |
| `uclibc_mt6261_nommu_pic_defconfig` | `tools/mt6261/toolchain/build_pic_uclibc_profile.py`; isolated PIC/GOTPIC sysroot. | Host build/profile evidence; does not prove every application XIP workload on hardware. |
| `busybox_mt6261_nommu_defconfig` | BusyBox NOMMU build. | Track with the exact BusyBox artifact and guest command tests. |
| `buildroot_mt6261_nommu_defconfig` | Optional Buildroot route. | Experimental/unsupported as the active ARM7EJ-S artifact provenance; see `docs/userspace/NOMMU_TOOLCHAIN_READINESS.md`. |

## Separate persistent artifact manifest

[`artifacts/persistent-manifest.json`](artifacts/persistent-manifest.json) is
not a defconfig. It classifies deployable images and their hashes. Deployment
must use the manifest and guarded LavFlash workflow; modification time or a
kernel config name must never choose firmware. Keep known-good recovery
artifacts and the F-next candidate distinct from experimental builds.

## Updating this inventory

When adding or changing a profile, update its class, consumer, and validation
boundary here and link the exact evidence. Preserve historical configs while
tracked scripts or docs still consume them. Before removing or merging a
profile, search the repository for every reference. Shared Kconfig fragments
should be introduced only when they preserve the exact behavior of named
acceptance profiles and can be regenerated deterministically.
