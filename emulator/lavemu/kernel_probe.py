"""Bounded direct-entry probe for the existing LavOS raw Image."""

import hashlib
import json
import struct
import time
from pathlib import Path

from unicorn.arm_const import UC_ARM_REG_CPSR, UC_ARM_REG_R0, UC_ARM_REG_R1
from unicorn.arm_const import UC_ARM_REG_R2, UC_ARM_REG_PC

from .cpu import ArmCpu, CpuFault
from .bus import MsdcController, PmuKeypadLed
from .memory import AddressSpace

IMAGE_BASE = 0x00008000
ATAGS_BASE = 0x00002000
TRACE_BASE = 0x00003000
INITCALL_TRACE_BASE = 0x00003100
INITCALL_TRACE_MAGIC = 0x4c494354
INITCALL_TRACE_VERSION = 2
INITCALL_TRACE_EVENTS = 190
INITCALL_TRACE_BYTES = 32 + INITCALL_TRACE_EVENTS * 20
TRACE_MAGIC = 0x4c415654
MACHINE_ID = 0x4c415631
SOFTWARE_CPU_ID = 0x4c415637
RAM_END = 0x003fb000
TRACE_STAGE_NAMES = {
    1: "raw Image entry", 2: "bad boot ABI", 3: "stack initialized",
    4: "start_kernel C entry", 5: "intentional IRQ gate",
    6: "CIRQ initialized", 7: "GPT tick",
    10: "rest_init", 11: "kernel_init", 12: "kernel_init_freeable complete",
    13: "init execution attempt", 14: "init execution failed",
    15: "normal idle entry",
    64: "UDC init entered", 65: "USB PHY ready",
    66: "USB controller configured", 67: "USB pull-up enabled",
    68: "USB bus reset", 69: "USB SETUP received",
    70: "USB control response", 71: "USB configured",
}


def decode_initcall_trace(raw):
    """Decode the optional last-initcall checkpoint and bounded event history."""
    if len(raw) < 16:
        raise ValueError("initcall trace must contain at least four words")
    magic, sequence, function, result = struct.unpack_from("<4I", raw)
    if magic != INITCALL_TRACE_MAGIC:
        return None
    decoded = {
        "sequence": sequence,
        "function_address": "0x%08x" % function,
        "completed": result != 0xffffffff,
        "result": None if result == 0xffffffff else result,
    }
    if len(raw) >= 32:
        header = struct.unpack_from("<8I", raw)
        event_count, version, capacity, completed = header[4:8]
        if version == INITCALL_TRACE_VERSION and capacity == INITCALL_TRACE_EVENTS:
            required = 32 + capacity * 20
            if len(raw) < required:
                raise ValueError("version 2 initcall trace history is truncated")
            first_event = max(0, event_count - capacity)
            events = []
            for event_index in range(first_event, event_count):
                slot = event_index % capacity
                values = struct.unpack_from("<5I", raw, 32 + slot * 20)
                recorded_index, seq, address, value, returned = values
                if recorded_index != event_index:
                    continue
                events.append({
                    "event_index": recorded_index,
                    "sequence": seq,
                    "function_address": "0x%08x" % address,
                    "returned": bool(returned),
                    "result": value if returned else None,
                })
            decoded.update({
                "version": version, "event_count": event_count,
                "event_capacity": capacity, "completed": bool(completed),
                "events": events,
            })
    return decoded


def direct_image_probe(image_path, instruction_count=100000,
                       instructions_per_tick=10000, usb_host_reset=False,
                       usb_host_enumerate=False, usb_host_serial=False,
                       usb_host_serial_race=False,
                       usb_ep1_irq_delay=512,
                       usb_host_keypad=False, usb_host_led=False,
                       usb_host_rtc=False,
                       rtc_profile=None,
                       usb_host_memory=False,
                       usb_host_rootfs=False,
                       usb_host_rootfs_apps=False,
                       usb_host_hush=False,
                       usb_host_recovery=False,
                       usb_host_commands=None,
                       usb_host_responses=None,
                       gpt4_instructions_per_step=None,
                       execution_profile="strict",
                       allow_upll_word_access=False,
                       msdc_profile="none",
                       sd_image_path=None,
                       msdc_allow_cmd24_write=False,
                       msdc_data_fault=None,
                       msdc_data_fault_opcode=None,
                       msdc_data_fault_argument=None,
                       lcd_panel=None,
                       lcd_ppm_path=None,
                       keypad_script=None,
                       nor_image_path=None, nor_overlay_path=None,
                       nor_erase_size=None, nor_page_size=None):
    image_path = Path(image_path)
    image = image_path.read_bytes()
    if not image:
        raise ValueError("raw Image is empty")
    if IMAGE_BASE + len(image) > 0x00200000:
        raise ValueError("Image overlaps the established package staging base")

    msdc = None
    sd_store = None
    if msdc_profile != "none":
        from .sdcard import VirtualSdCard
        from .storage import VirtualSdImage
        if sd_image_path is not None:
            sd_store = VirtualSdImage(sd_image_path,
                                      readonly=not msdc_allow_cmd24_write)
        card = VirtualSdCard(image=sd_store, high_capacity=True,
                             present=msdc_profile != "no-card")
        if msdc_profile in ("unknown-r2", "no-card"):
            msdc = MsdcController(card=card, data_fault=msdc_data_fault,
                                  data_fault_opcode=msdc_data_fault_opcode,
                                  data_fault_argument=msdc_data_fault_argument)
        elif msdc_profile == "synthetic-wire-r2":
            msdc = MsdcController(card=card, r2_register_order=(0, 1, 2, 3),
                                  data_fault=msdc_data_fault,
                                  data_fault_opcode=msdc_data_fault_opcode,
                                  data_fault_argument=msdc_data_fault_argument,
                                  allow_cmd24_write=msdc_allow_cmd24_write)
        elif msdc_profile == "verified-a3-r2":
            msdc = MsdcController(
                card=card, r2_register_order=MsdcController.VERIFIED_A3_R2_ORDER,
                data_fault=msdc_data_fault,
                data_fault_opcode=msdc_data_fault_opcode,
                data_fault_argument=msdc_data_fault_argument,
                allow_cmd24_write=msdc_allow_cmd24_write)
        else:
            raise ValueError("unknown MSDC profile %r" % msdc_profile)
    memory = AddressSpace.mt6261(nor_image_path, nor_overlay_path,
                                 nor_erase_size, nor_page_size)
    cpu = ArmCpu(memory=memory, instructions_per_tick=instructions_per_tick,
                 usb_host_reset=usb_host_reset,
                 usb_host_enumerate=usb_host_enumerate,
                 usb_host_serial=usb_host_serial,
                 usb_host_serial_race=usb_host_serial_race,
                 usb_ep1_irq_delay=usb_ep1_irq_delay,
                 usb_host_keypad=usb_host_keypad,
                 usb_host_led=usb_host_led,
                 usb_host_rtc=usb_host_rtc,
                 rtc_profile=rtc_profile,
                 usb_host_memory=usb_host_memory,
                 usb_host_rootfs=usb_host_rootfs,
                 usb_host_rootfs_apps=usb_host_rootfs_apps,
                 usb_host_hush=usb_host_hush,
                 usb_host_recovery=usb_host_recovery,
                 usb_host_commands=usb_host_commands,
                 usb_host_responses=usb_host_responses,
                 stop_on_usb_complete=(bool(usb_host_commands) or usb_host_serial or
                                       usb_host_serial_race or usb_host_keypad or
                                       usb_host_led or usb_host_rtc or usb_host_memory or
                                       usb_host_rootfs or usb_host_rootfs_apps or
                                       usb_host_hush or usb_host_recovery),
                 msdc_controller=msdc, lcd_panel=lcd_panel,
                 gpt4_instructions_per_step=gpt4_instructions_per_step,
                 execution_profile=execution_profile,
                 allow_upll_word_access=allow_upll_word_access)
    cpu.write(IMAGE_BASE, image)
    # Same CORE/MEM/NONE ATAG sequence as the existing volatile loader.
    tags = (5, 0x54410001, 1, 4096, 0,
            4, 0x54410002, RAM_END, 0,
            0, 0)
    cpu.write(ATAGS_BASE, struct.pack("<11I", *tags))
    cpu.set_reg(UC_ARM_REG_CPSR, 0xD3)  # ARM SVC, IRQ/FIQ masked
    cpu.set_reg(UC_ARM_REG_R0, 0)
    cpu.set_reg(UC_ARM_REG_R1, MACHINE_ID)
    cpu.set_reg(UC_ARM_REG_R2, ATAGS_BASE)

    # Schedule deterministic native keypad transitions directly on the
    # MT6261 KeypadMatrix hardware model (0xA00D0000) so events travel:
    # KeypadMatrix -> mt6261-kpd -> /dev/input/event0 -> LavUI -> LVGL.
    key_name_to_code = {
        "F1": 59, "SOFT_LEFT": 59, "F2": 60, "SOFT_RIGHT": 60, "BACK": 60,
        "UP": 103, "DOWN": 108, "LEFT": 105, "RIGHT": 106,
        "OK": 352, "ENTER": 352, "SEND": 231,
        "0": 11, "1": 2, "2": 3, "3": 4, "4": 5,
        "5": 6, "6": 7, "7": 8, "8": 9, "9": 10,
        "STAR": 55, "HASH": 523,
    }
    injected_keys = []
    if keypad_script and cpu.keypad is not None:
        from .bus import ScriptedUsbDevice
        code_to_matrix = {code: (w, b) for w, b, code in ScriptedUsbDevice.KEYPAD_SCRIPT}
        for spec in keypad_script.split(","):
            spec = spec.strip()
            if not spec:
                continue
            if "@" not in spec:
                raise ValueError("invalid --keypad-script item %r (expected KEY@INSN[:HOLD])" % spec)
            name, timing = spec.split("@", 1)
            name = name.strip().upper()
            if ":" in timing:
                at_s, hold_s = timing.split(":", 1)
                at_insn, hold_insn = int(at_s, 0), int(hold_s, 0)
            else:
                at_insn, hold_insn = int(timing, 0), 300_000
            if name not in key_name_to_code:
                raise ValueError("unknown keypad key name %r" % name)
            code = key_name_to_code[name]
            word, bit = code_to_matrix[code]
            cpu.keypad.schedule_key(word, bit, True, at_insn)
            cpu.keypad.schedule_key(word, bit, False, at_insn + hold_insn)
            injected_keys.append({
                "key": name, "evdev_code": code,
                "word": word, "bit": bit,
                "press_instruction": at_insn,
                "release_instruction": at_insn + hold_insn,
            })

    started = time.monotonic()
    error = None
    try:
        cpu.run(IMAGE_BASE, count=instruction_count)
    except CpuFault as exc:
        error = str(exc)
    finally:
        if sd_store is not None:
            sd_store.close()
    elapsed = time.monotonic() - started
    trace = struct.unpack("<7I", cpu.read(TRACE_BASE, 28))
    initcall_trace = decode_initcall_trace(
        cpu.read(INITCALL_TRACE_BASE, INITCALL_TRACE_BYTES))
    lcd_device = next((device for device in cpu.mmio.devices
                       if device.__class__.__name__ == "VirtualLcdPanel"), None)
    lcd_capture = None
    if lcd_ppm_path is not None:
        if lcd_device is None:
            raise ValueError("--lcd-ppm requires an enabled LCD panel fixture")
        lcd_path = Path(lcd_ppm_path)
        lcd_path.parent.mkdir(parents=True, exist_ok=True)
        ppm = lcd_device.ppm_bytes()
        lcd_path.write_bytes(ppm)
        lcd_capture = {"path": str(lcd_path), "bytes": len(ppm),
                       "sha256": hashlib.sha256(ppm).hexdigest(),
                       "format": "P6 RGB888 converted from captured RGB565"}
    reached = (trace[0] == TRACE_MAGIC and trace[1] == 1 and
               any(event["value"] == 4 for event in cpu.trace_write_events))
    timer = cpu.gpt
    event_summary = []
    for device in cpu.mmio.devices:
        events = getattr(device, "events", [])
        if events:
            event_summary.append({"device": device.__class__.__name__,
                                  "count": len(events), "first": events[:6],
                                  "truncated": max(0, len(events) - 6)})
    return {
        "mode": "direct-image; skips SYSRAM stage and BootROM protocol",
        "backend": "Unicorn 2.1.4 ARM926 candidate with LavEmu CP15 guard",
        "execution_profile": execution_profile,
        "accelerated_block_hook": execution_profile == "accelerated",
        "image": str(image_path),
        "image_bytes": len(image),
        "image_sha256": hashlib.sha256(image).hexdigest(),
        "virtual_nor_image": (str(nor_image_path) if nor_image_path else None),
        "virtual_nor_overlay": (str(nor_overlay_path) if nor_overlay_path else None),
        "virtual_nor_sha256": (hashlib.sha256(memory.read(0x10000000, 0x400000)).hexdigest()
                               if nor_image_path else None),
        "instruction_budget": instruction_count,
        "instruction_count": cpu.instruction_count,
        "pc_samples": [{"instruction": item["instruction"],
                        "pc": "0x%08x" % item["pc"],
                        "r0": "0x%08x" % item["r0"],
                        "lr": "0x%08x" % item["lr"],
                        "cpsr": "0x%08x" % item["cpsr"]}
                       for item in cpu.pc_samples],
        "trace_stage_writes": [{"instruction": item["instruction"],
                                "pc": "0x%08x" % item["pc"],
                                "address": "0x%08x" % item["address"],
                                "size": item["size"],
                                "value": item["value"]}
                               for item in cpu.trace_write_events],
        "virtual_instructions_per_gpt_tick": instructions_per_tick,
        "virtual_gpt4_instructions_per_counter_step": (
            gpt4_instructions_per_step or instructions_per_tick),
        "virtual_usb_host_reset": usb_host_reset,
        "virtual_usb_reset_recovery_instructions": getattr(
            cpu.usb, "reset_recovery_instructions", None),
        "virtual_usb_host_enumerate": usb_host_enumerate,
        "virtual_usb_host_serial": usb_host_serial,
        "virtual_usb_host_serial_race": usb_host_serial_race,
        "virtual_usb_ep1_irq_delay_instructions": (usb_ep1_irq_delay
                                                    if usb_host_serial_race else 0),
        "virtual_usb_host_keypad": usb_host_keypad,
        "virtual_usb_host_led": usb_host_led,
        "virtual_usb_host_rtc": usb_host_rtc,
        "virtual_rtc_profile": rtc_profile or (
            "synthetic-valid" if usb_host_rtc or usb_host_memory else None),
        "virtual_usb_host_memory": usb_host_memory,
        "virtual_usb_host_rootfs": usb_host_rootfs,
        "virtual_usb_host_rootfs_apps": usb_host_rootfs_apps,
        "virtual_usb_host_hush": usb_host_hush,
        "virtual_usb_host_recovery": usb_host_recovery,
        "virtual_usb_host_command_script": bool(usb_host_commands),
        "virtual_rtc_events": next(
            (device.events for device in cpu.mmio.devices
             if device.__class__.__name__ == "VirtualRtcRegisters"), []),
        "virtual_keypad_injected": injected_keys,
        "virtual_keypad_led_reset_value": next(
            (device.virtual_reset_value for device in cpu.mmio.devices
             if isinstance(device, PmuKeypadLed)), None),
        "virtual_keypad_led_events": next(
            (device.events for device in cpu.mmio.devices
             if isinstance(device, PmuKeypadLed)), []),
        "virtual_msdc_profile": msdc_profile,
        "virtual_msdc_fault": ({"data_fault": msdc.data_fault,
                                "data_fault_opcode": msdc.data_fault_opcode,
                                "data_fault_argument": msdc.data_fault_argument}
                               if msdc else None),
        "virtual_msdc_commands": ([event for event in msdc.events
                                    if event.get("action") == "command"]
                                   if msdc else []),
        "virtual_lcd_capture": lcd_capture,
        "virtual_lcd": next(({
            "panel_profile": device.panel,
            "panel_id": "0x%04x" % device.panel_id,
            "display_on": device.display_on,
            "mmio_read_count": device.mmio_read_count,
            "mmio_write_count": device.mmio_write_count,
            "mmio_reads_by_offset": device.mmio_reads_by_offset,
            "mmio_writes_by_offset": device.mmio_writes_by_offset,
            "command_count": device.command_count,
            "command_prefix": device.commands[:64],
            "data_byte_count": device.data_byte_count,
            "ramwr_start_count": device.ramwr_start_count,
            "pixel_count_last_window": device.pixel_count,
            "pixel_overflow": device.pixel_overflow,
            "pixel_bytes_written": device.pixel_bytes_written,
            "window_history": device.window_history_snapshot(),
            "framebuffer_bytes": len(device.framebuffer),
            "framebuffer_sha256": device.framebuffer_sha256(),
            "events": device.events,
        } for device in cpu.mmio.devices
            if device.__class__.__name__ == "VirtualLcdPanel"), None),
        "virtual_usb_enumeration_complete": bool(
            cpu.usb and getattr(cpu.usb, "enum_complete", False)),
        "virtual_usb_host_responses": (getattr(cpu.usb, "host_responses", [])
                                       if cpu.usb else []),
        "virtual_usb_serial_complete": bool(
            cpu.usb and getattr(cpu.usb, "serial_test_complete", False)),
        "virtual_usb_serial_commands_verified": (
            getattr(cpu.usb, "serial_verified_commands", 0) if cpu.usb else 0),
        "virtual_usb_serial_integrity_errors": (
            getattr(cpu.usb, "serial_integrity_errors", []) if cpu.usb else []),
        "virtual_usb_serial_meminfo": (getattr(cpu.usb, "serial_meminfo", [])
                                       if cpu.usb else []),
        "virtual_usb_serial_uptime": (getattr(cpu.usb, "serial_uptime", [])
                                      if cpu.usb else []),
        "virtual_keypad_transitions": ([item for item in cpu.keypad.events
                                         if item.get("action") == "virtual key transition"]
                                        if cpu.keypad else []),
        "virtual_usb_host_ep1_out": ([item.hex() for item in getattr(cpu.usb, "host_ep1_out_payloads", [])]
                                      if cpu.usb else []),
        "virtual_usb_host_ep1_out_packets": ([item.hex() for item in getattr(cpu.usb, "host_ep1_out_packets", [])]
                                              if cpu.usb else []),
        "virtual_usb_host_ep1_in_packets": ([item.hex() for item in getattr(cpu.usb, "host_ep1_in_packets", [])]
                                             if cpu.usb else []),
        "virtual_tick_period": "10 ms per configured event; accelerated, not physical timing",
        "elapsed_seconds_host_only": round(elapsed, 6),
        "pc_after_run": "0x%08x" % cpu.reg(UC_ARM_REG_PC),
        "trace_words": ["0x%08x" % word for word in trace],
        "initcall_trace": initcall_trace,
        "trace_checkpoint": trace[2] if trace[0] == TRACE_MAGIC else None,
        "trace_checkpoint_name": TRACE_STAGE_NAMES.get(trace[2], "unknown"),
        "start_kernel_checkpoint_reached": reached,
        "irq_exception_deliveries": cpu.irq_deliveries,
        "guest_cpu_exceptions": [
            {**event, "pc": "0x%08x" % event["pc"],
             "instruction_pc": "0x%08x" % event["instruction_pc"],
             "cpsr": "0x%08x" % event["cpsr"]}
            for event in cpu.exception_events],
        "gpt_virtual_ticks": timer.timer_events if timer else 0,
        "virtual_gpt4": ({"control": "0x%08x" % timer.gpt4_con,
                          "counter": "0x%08x" % timer.gpt4_dat,
                          "instruction_remainder": timer.instruction_remainder}
                         if timer else None),
        "mmio_event_summary": event_summary,
        "usb_events": cpu.usb.events if cpu.usb else [],
        "error": error,
        "hardware_verified": False,
    }


def main(argv=None):
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("image", type=Path)
    parser.add_argument("--instructions", type=int, default=100000)
    parser.add_argument("--instructions-per-tick", type=int, default=10000)
    parser.add_argument("--usb-host-keypad", action="store_true")
    args = parser.parse_args(argv)
    if args.instructions <= 0 or args.instructions_per_tick <= 0:
        parser.error("instruction counts must be positive")
    result = direct_image_probe(args.image, args.instructions,
                                args.instructions_per_tick,
                                usb_host_keypad=args.usb_host_keypad)
    print(json.dumps(result, indent=2))
    return 0 if result["start_kernel_checkpoint_reached"] else 1
