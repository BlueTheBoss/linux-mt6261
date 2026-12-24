#!/usr/bin/env python3
"""Small Linux-host terminal for a LavOS generic USB serial gadget."""

import argparse
import os
import select
import signal
import sys
import termios
import tty


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("device", help="host gadget-serial node, for example /dev/ttyUSB0")
    parser.add_argument("--baud", type=int, default=115200)
    args = parser.parse_args()
    if not sys.stdin.isatty():
        parser.error("run from an interactive host terminal")

    fd = os.open(args.device, os.O_RDWR | os.O_NOCTTY)
    saved_stdin = termios.tcgetattr(sys.stdin.fileno())
    saved_device = termios.tcgetattr(fd)
    old_int = signal.signal(signal.SIGINT, signal.SIG_IGN)
    try:
        tty.setraw(sys.stdin.fileno(), termios.TCSANOW)
        attrs = termios.tcgetattr(fd)
        speed = getattr(termios, f"B{args.baud}", None)
        if speed is None:
            raise ValueError(f"unsupported baud rate: {args.baud}")
        attrs[0] = 0
        attrs[1] = 0
        attrs[2] = termios.CS8 | termios.CREAD | termios.CLOCAL
        attrs[3] = 0
        attrs[4] = speed
        attrs[5] = speed
        attrs[6][termios.VMIN] = 1
        attrs[6][termios.VTIME] = 0
        termios.tcsetattr(fd, termios.TCSANOW, attrs)
        print(f"LavOS serial terminal on {args.device}; Ctrl-C exits.", flush=True)
        while True:
            ready, _, _ = select.select([sys.stdin.fileno(), fd], [], [])
            if fd in ready:
                data = os.read(fd, 4096)
                if data:
                    os.write(sys.stdout.fileno(), data)
            if sys.stdin.fileno() in ready:
                data = os.read(sys.stdin.fileno(), 4096)
                if not data or b"\x03" in data:
                    break
                os.write(fd, data)
    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(sys.stdin.fileno(), termios.TCSANOW, saved_stdin)
        termios.tcsetattr(fd, termios.TCSANOW, saved_device)
        signal.signal(signal.SIGINT, old_int)
        os.close(fd)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
