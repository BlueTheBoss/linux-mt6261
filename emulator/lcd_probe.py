"""Run the audited LCD init function in isolation with the LCD-002 readback."""
import argparse
import hashlib
import json
from pathlib import Path
import struct

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_LR, UC_ARM_REG_R0, UC_ARM_REG_SP

from lavemu.bus import KeypadGpio, VirtualLcdPanel
from lavemu.cpu import ArmCpu


def probe(build):
    image = (build / "arch/arm/boot/Image").read_bytes()
    symbols = {}
    for line in (build / "System.map").read_text().splitlines():
        fields = line.split()
        if len(fields) == 3:
            symbols[fields[2]] = int(fields[0], 16)
    if "CONFIG_MT6261_LCD_DIAG=y" not in (build / ".config").read_text().splitlines():
        raise ValueError("LCD diagnostic configuration required")
    if "lcd_pattern_ops" in symbols:
        raise ValueError("use the LCD-002 build without procfs pattern registration")
    cpu = ArmCpu(lcd_panel="lcd-002", instructions_per_tick=1)
    cpu.write(0x8000, image)
    # Only printk is stubbed. This is a function test without a booted kernel.
    cpu.write(symbols["printk"], bytes.fromhex("1eff2fe1"))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xd3)
    cpu.set_reg(UC_ARM_REG_SP, 0x1ff000)
    cpu.set_reg(UC_ARM_REG_LR, 0x1fe000)
    cpu.gpt.clock_gate.write(0xa0010328, 4, 4)
    cpu.gpt.write(0xa00c0028, 4, 1)
    cpu.run(symbols["mt6261_lcd_diag"], until=0x1fe000, count=6000000)
    trace = struct.unpack("<6I3H2xi", cpu.read(symbols["lcd_trace"], 36))
    panel = next(d for d in cpu.mmio.devices if isinstance(d, VirtualLcdPanel))
    gpio = next(d for d in cpu.mmio.devices if isinstance(d, KeypadGpio))
    restored = (gpio.registers[0xa0020010] == 0x3eec0 and
                gpio.registers[0xa0020c50] == 0x11111111)
    passed = (cpu.reg(UC_ARM_REG_R0) == 0 and trace[:2] == (13, 20480)
              and trace[6:] == (0x13c0, 0x13c0, 0x89f0, 0)
              and restored and panel.id_bytes_read == 4 and panel.display_on
              and panel.pixel_count == 20480 and not panel.pixel_overflow)
    return {"mode": "isolated initcall, printk stub, accelerated GPT4",
            "image_sha256": hashlib.sha256(image).hexdigest(),
            "instructions": cpu.instruction_count, "trace": trace,
            "restored_gpio": restored, "pixels": panel.pixel_count,
            "display_on": panel.display_on, "passed": passed,
            "hardware_verified": False}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("build", type=Path)
    result = probe(parser.parse_args().build)
    print(json.dumps(result, indent=2))
    raise SystemExit(0 if result["passed"] else 1)
