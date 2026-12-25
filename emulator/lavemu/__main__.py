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
    probe.add_argument("--usb-host-reset", action="store_true",
                       help="script one virtual USB bus reset after pull-up")
    probe.add_argument("--usb-host-enumerate", action="store_true",
                       help="script one virtual host reset and EP0 enumeration")
    probe.add_argument("--usb-host-serial", action="store_true",
                       help="enumerate and exchange one command through guest EP1/gadget TTY")
    stage = sub.add_parser("stage-boot", help="execute the built SYSRAM stage and package")
    stage.add_argument("build_dir")
    stage.add_argument("--stage-budget", type=int, default=200_000_000)
    stage.add_argument("--kernel-instructions", type=int, default=2_000_000)
    stage.add_argument("--instructions-per-tick", type=int, default=10000)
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
        if args.instructions <= 0 or args.instructions_per_tick <= 0:
            parser.error("instruction counts must be positive")
        result = direct_image_probe(args.image, args.instructions,
                                    args.instructions_per_tick,
                                    usb_host_reset=args.usb_host_reset,
                                    usb_host_enumerate=args.usb_host_enumerate,
                                    usb_host_serial=args.usb_host_serial)
        print(json.dumps(result, indent=2))
        passed = result["start_kernel_checkpoint_reached"]
        if args.usb_host_enumerate or args.usb_host_serial:
            passed = passed and result["virtual_usb_enumeration_complete"]
        if args.usb_host_serial:
            passed = passed and result["virtual_usb_serial_complete"]
        raise SystemExit(0 if passed else 1)
    elif args.command == "stage-boot":
        from .stage_probe import stage_boot_probe
        import json
        if (args.stage_budget <= 0 or args.kernel_instructions <= 0 or
                args.instructions_per_tick <= 0):
            parser.error("instruction counts must be positive")
        result = stage_boot_probe(args.build_dir, args.stage_budget,
                                  args.kernel_instructions,
                                  args.instructions_per_tick)
        print(json.dumps(result, indent=2))
        passed = (result["raw_kernel_entry_reached"] and
                  result["stage_status"] == "0x00000009" and
                  result["kernel_copy_matches_Image"] and
                  result["start_kernel_checkpoint_reached"])
        raise SystemExit(0 if passed else 1)


if __name__ == "__main__":
    main()
