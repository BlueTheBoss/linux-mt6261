"""Initial headless LavEmu utility."""

import argparse

from .memory import AddressSpace


def main():
    parser = argparse.ArgumentParser(prog="lavemu")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("map", help="show the strict target physical memory map")
    sub.add_parser("selftest", help="run focused ARM backend and memory checks")
    probe = sub.add_parser("direct-image", help="run bounded real guest Image instructions")
    probe.add_argument("image")
    probe.add_argument("--instructions", type=int, default=100000)
    probe.add_argument("--instructions-per-tick", type=int, default=10000)
    probe.add_argument("--gpt4-instructions-per-step", type=int,
                       help="accelerated virtual GPT4 counter step; does not change GPT1 IRQ cadence")
    probe.add_argument("--execution-profile", choices=("strict", "accelerated"),
                       default="strict",
                       help="strict checks every instruction; accelerated batches basic blocks with coherent GPT1/GPT4 timing")
    probe.add_argument("--allow-upll-word-access", action="store_true",
                       help="allow 32-bit UPLL_CON0 readl/writel used by physically verified mt6261_usb_dev_* kernels")
    probe.add_argument("--usb-host-reset", action="store_true",
                       help="script one virtual USB bus reset after pull-up")
    probe.add_argument("--usb-host-enumerate", action="store_true",
                       help="script one virtual host reset and EP0 enumeration")
    probe.add_argument("--usb-host-serial", action="store_true",
                       help="enumerate and exchange one command through guest EP1/gadget TTY")
    probe.add_argument("--usb-host-serial-race", action="store_true",
                       help="delay each EP1 completion IRQ after host ACK (default 512 instructions)")
    probe.add_argument("--usb-ep1-completion-delay", type=int, default=512,
                       help="guest-instruction IRQ delay for --usb-host-serial-race (0..10000000)")
    probe.add_argument("--usb-host-keypad", action="store_true",
                       help="run serial commands, then test the scripted keypad matrix through guest input")
    probe.add_argument("--usb-host-led", action="store_true",
                       help="run serial commands that request keypad LED on/off")
    probe.add_argument("--usb-host-rtc", action="store_true",
                       help="read the fixed synthetic RTC fixture through the guest")
    probe.add_argument("--usb-host-memory", action="store_true",
                       help="query actual guest meminfo and uptime through serial")
    probe.add_argument("--usb-host-rootfs", action="store_true",
                       help="query the actual guest PID 1 root filesystem through serial")
    probe.add_argument("--usb-host-rootfs-apps", action="store_true",
                       help="verify the SD root and run a BusyBox applet symlink")
    probe.add_argument("--usb-host-hush", action="store_true",
                       help="launch interactive BusyBox hush through LavSH and run shell/pipe/script checks")
    probe.add_argument("--usb-host-recovery", action="store_true",
                       help="query the RAM recovery shell with no virtual SD root")
    probe.add_argument("--msdc-profile", choices=("none", "no-card", "unknown-r2",
                       "synthetic-wire-r2", "verified-a3-r2"), default="none",
                       help="enable the explicit SD command fixture (verified-a3-r2 uses SD-001C RESP3..0 MSB-first)")
    probe.add_argument("--sd-image",
                       help="disposable synthetic SD disk image for guest CMD17 (and opt-in virtual CMD24)")
    probe.add_argument("--msdc-allow-cmd24-write", action="store_true",
                       help="VIRTUAL-ONLY opt-in: allow MSDC0 CMD24 single-block writes to --sd-image")
    probe.add_argument("--lcd-panel", choices=("st7735s", "gc9106", "lcd-002"),
                       help="synthetic panel, or replay the LCD-002 ID and low strap")
    probe.add_argument("--lcd-require-full-frame", action="store_true",
                       help="require the final LCD write window to cover all 128x160 pixels")
    probe.add_argument("--lcd-ppm", help="write the captured guest RGB565 framebuffer as a P6 image")
    probe.add_argument("--keypad-script",
                       help="inject verified MT6261 matrix key transitions: KEY@INSN[:HOLD],...")
    probe.add_argument("--nor-image", help="read-only exact-size 4 MiB virtual NOR image")
    probe.add_argument("--nor-overlay", help="optional host COW sidecar snapshot")
    probe.add_argument("--nor-erase-size", type=lambda value: int(value, 0))
    probe.add_argument("--nor-page-size", type=lambda value: int(value, 0))
    stage = sub.add_parser("stage-boot", help="execute the built SYSRAM stage and package")
    stage.add_argument("build_dir")
    stage.add_argument("--stage-budget", type=int, default=200_000_000)
    stage.add_argument("--kernel-instructions", type=int, default=2_000_000)
    stage.add_argument("--instructions-per-tick", type=int, default=10000)
    stage.add_argument("--fault-profile", choices=("none", "bad-remap",
                       "bad-cache", "bad-header", "bad-source-crc",
                       "bad-destination-crc"), default="none")
    stage.add_argument("--selftest", action="store_true",
                       help="run valid and five expected stage rejection profiles")
    regression = sub.add_parser("regression", help="run headless unit and guest checks")
    regression.add_argument("--image", help="raw target Linux Image for real guest execution")
    regression.add_argument("--profile", choices=("basic", "enumerate", "serial", "keypad", "led", "rtc", "memory", "rootfs", "recovery", "msdc"),
                            default="basic")
    regression.add_argument("--instructions", type=int, default=1_000_000)
    regression.add_argument("--stage-build-dir", help="also run SYSRAM stage acceptance profiles")
    regression.add_argument("--stage-budget", type=int, default=200_000_000)
    regression.add_argument("--result", help="write the concise machine-readable result here")
    args = parser.parse_args()
    if args.command == "map":
        for name, base, size, writable, executable in AddressSpace.mt6261().describe():
            perms = ("r" + ("w" if writable else "-") +
                     ("x" if executable else "-"))
            print("%-8s 0x%08x-0x%08x %s" %
                  (name, base, base + size - 1, perms))
    elif args.command == "selftest":
        import pathlib
        import subprocess
        import sys
        tests = pathlib.Path(__file__).resolve().parents[1] / "tests"
        result = subprocess.run([sys.executable, "-m", "unittest", "discover",
                                 "-s", str(tests), "-v"], check=False)
        raise SystemExit(result.returncode)
    elif args.command == "direct-image":
        from .kernel_probe import direct_image_probe
        import json
        if (args.instructions <= 0 or args.instructions_per_tick <= 0 or
                (args.gpt4_instructions_per_step is not None and
                 args.gpt4_instructions_per_step <= 0)):
            parser.error("instruction counts must be positive")
        if not 0 <= args.usb_ep1_completion_delay <= 10_000_000:
            parser.error("USB EP1 completion delay must be between 0 and 10000000")
        if args.usb_ep1_completion_delay != 512 and not args.usb_host_serial_race:
            parser.error("--usb-ep1-completion-delay requires --usb-host-serial-race")
        if args.msdc_allow_cmd24_write and (args.msdc_profile != "verified-a3-r2" or not args.sd_image):
            parser.error("--msdc-allow-cmd24-write requires --msdc-profile verified-a3-r2 and --sd-image")
        if args.nor_overlay and not args.nor_image:
            parser.error("--nor-overlay requires --nor-image")
        if args.lcd_ppm and not args.lcd_panel:
            parser.error("--lcd-ppm requires --lcd-panel")
        if bool(args.nor_erase_size) != bool(args.nor_page_size):
            parser.error("--nor-erase-size and --nor-page-size must be supplied together")
        if args.nor_overlay and not args.nor_erase_size:
            parser.error("--nor-overlay requires explicit --nor-erase-size and --nor-page-size")
        result = direct_image_probe(args.image, args.instructions,
                                    args.instructions_per_tick,
                                    usb_host_reset=args.usb_host_reset,
                                    usb_host_enumerate=args.usb_host_enumerate,
                                    usb_host_serial=args.usb_host_serial,
                                    usb_host_serial_race=args.usb_host_serial_race,
                                    usb_ep1_irq_delay=args.usb_ep1_completion_delay,
                                    usb_host_keypad=args.usb_host_keypad,
                                    usb_host_led=args.usb_host_led,
                                    usb_host_rtc=args.usb_host_rtc,
                                    usb_host_memory=args.usb_host_memory,
                                    usb_host_rootfs=args.usb_host_rootfs,
                                    usb_host_rootfs_apps=args.usb_host_rootfs_apps,
                                    usb_host_hush=args.usb_host_hush,
                                    usb_host_recovery=args.usb_host_recovery,
                                    gpt4_instructions_per_step=args.gpt4_instructions_per_step,
                                    execution_profile=args.execution_profile,
                                    allow_upll_word_access=args.allow_upll_word_access,
                                    msdc_profile=args.msdc_profile,
                                    sd_image_path=args.sd_image,
                                    msdc_allow_cmd24_write=args.msdc_allow_cmd24_write,
                                    lcd_panel=args.lcd_panel,
                                    lcd_ppm_path=args.lcd_ppm,
                                    keypad_script=args.keypad_script,
                                    nor_image_path=args.nor_image,
                                    nor_overlay_path=args.nor_overlay,
                                    nor_erase_size=args.nor_erase_size,
                                    nor_page_size=args.nor_page_size)
        print(json.dumps(result, indent=2))
        passed = (result["start_kernel_checkpoint_reached"] and
                  result["error"] is None)
        if (args.usb_host_enumerate or args.usb_host_serial or
                args.usb_host_serial_race or
                args.usb_host_keypad or args.usb_host_led or args.usb_host_rtc or
                args.usb_host_memory or args.usb_host_rootfs or
                args.usb_host_rootfs_apps or args.usb_host_hush or
                args.usb_host_recovery):
            passed = passed and result["virtual_usb_enumeration_complete"]
        if (args.usb_host_serial or args.usb_host_serial_race or
                args.usb_host_keypad or args.usb_host_led or
                args.usb_host_rtc or args.usb_host_memory or args.usb_host_rootfs or
                args.usb_host_rootfs_apps or args.usb_host_hush or
                args.usb_host_recovery):
            passed = (passed and result["virtual_usb_serial_complete"] and
                      not result["virtual_usb_serial_integrity_errors"])
        if args.lcd_panel:
            lcd = result["virtual_lcd"]
            expected_fb = 128 * 160 * 2
            window_ok = (lcd["pixel_count_last_window"] == 128 * 160
                         if args.lcd_require_full_frame
                         else lcd["pixel_count_last_window"] > 0)
            passed = (passed and lcd is not None and lcd["display_on"] and
                      window_ok and
                      lcd["data_byte_count"] > 0 and
                      lcd["framebuffer_bytes"] == expected_fb and
                      lcd["pixel_overflow"] == 0)
        raise SystemExit(0 if passed else 1)
    elif args.command == "stage-boot":
        from .stage_probe import stage_boot_probe, stage_boot_selftest
        import json
        if (args.stage_budget <= 0 or (not args.selftest and args.kernel_instructions <= 0) or
                args.instructions_per_tick <= 0):
            parser.error("instruction counts must be positive")
        if args.selftest:
            result = stage_boot_selftest(args.build_dir, args.stage_budget)
            print(json.dumps(result, indent=2))
            raise SystemExit(0 if result["passed"] else 1)
        result = stage_boot_probe(args.build_dir, args.stage_budget,
                                  args.kernel_instructions,
                                  args.instructions_per_tick, args.fault_profile)
        print(json.dumps(result, indent=2))
        expected = {"none": "0x00000009", "bad-remap": "0x00000101",
                    "bad-cache": "0x00000102", "bad-header": "0x00000103",
                "bad-source-crc": "0x00000104",
                "bad-destination-crc": "0x00000105"}[args.fault_profile]
        passed = (result["stage_status"] == expected and
                  (args.fault_profile != "none" or
                   (result["raw_kernel_entry_reached"] and
                    result["kernel_copy_matches_Image"] and
                    result["start_kernel_checkpoint_reached"])))
        raise SystemExit(0 if passed else 1)
    elif args.command == "regression":
        import json
        from .regression import run_regression, write_result
        if args.instructions <= 0 or args.stage_budget <= 0:
            parser.error("instruction budgets must be positive")
        if args.profile != "basic" and not args.image:
            parser.error("--image is required for non-basic guest profiles")
        if args.profile == "msdc" and args.instructions < 18_000_000:
            parser.error("--profile msdc requires --instructions >= 18000000")
        result = run_regression(args.image, args.profile, args.instructions,
                                args.stage_build_dir, args.stage_budget)
        if args.result:
            write_result(args.result, result)
        print(json.dumps(result, indent=2))
        raise SystemExit(0 if result["passed"] else 1)


if __name__ == "__main__":
    main()
