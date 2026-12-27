#!/usr/bin/env python3
"""Hash-pinned, memory-only stock DSP analysis. Emit metadata, never code."""
import argparse
from hashlib import sha256
from itertools import accumulate
import json
from pathlib import Path
from struct import pack, unpack_from

from unicorn import Uc, UcError, UC_ARCH_ARM, UC_MODE_THUMB
from unicorn.arm_const import (UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2,
                               UC_ARM_REG_R3, UC_ARM_REG_R6, UC_ARM_REG_LR, UC_ARM_REG_PC,
                               UC_ARM_REG_SP)
if __package__:
    from .stock_audio import TABLES, descriptor, scan_thumb
else:
    from stock_audio import TABLES, descriptor, scan_thumb

XIP = 0x10000000
ALICE = 0x1024c800
SECONDARY = 0xf02684cc
STOCK_HASH = "104b56708d6a5706304b5d0ec796b6853650c877a052a9568287847d1e589c7e"
ALICE_HASH = "f236ca9051d8926e1c742ed9d74354c69e48767b1cd3cd7690ce6b408b404fcf"
SECONDARY_HASH = "9d303042c11cd2ff4d00af1d01f5b04fe1df54f6bfe3c890d856dbfba1546a32"
# Private emulator scratch, outside all target windows used by these fragments.
STACK, CTX, RETURN = 0x10ff000, 0x1001000, 0x1000100


def checked(data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError("image digest mismatch")
    return data


def alice(rom):
    """Decode only this image's fixed-length ALICE_2 stream.

    Format reference https://github.com/donnm/mtk_fw_tools/blob/master/unalice.py
    and pinned RESEARCH.md §4.2. Each group starts after all smaller groups.
    """
    checked(rom, STOCK_HASH)
    widths = (4, 6, 7, 8, 9, 11, 12, 16)
    bases = list(accumulate((1 << w for w in widths), initial=0))
    dictionary = unpack_from('<7178H', rom, 0x2b0fec)
    out = []
    bit = 0x17f608 * 8
    for i in range(0x17f8e0 // 2):
        if i % 32 == 0:
            bit = (bit + 7) & ~7
        look = (unpack_from('>I', rom, bit // 8)[0] << (bit % 8)) & 0xffffffff
        group = look >> 29
        size = widths[group]
        token = (look >> (29 - size)) & ((1 << size) - 1)
        out.append(token if group == 7 else dictionary[bases[group] + token])
        bit += 3 + size
    # Branch pairs are relative to the next halfword, within a 64-byte block.
    for i, hi in enumerate(out[:-1]):
        if hi >> 11 != 30 or i % 32 == 31:
            continue
        lo = out[i + 1]
        if lo >> 11 in (29, 31):
            relative = ((hi & 2047) << 11) + (lo & 2047) - i - 1
            out[i] = 0xf000 | ((relative >> 11) & 2047)
            out[i + 1] = (lo & 0xf800) | (relative & 2047)
    return checked(pack('<%dH' % len(out), *out), ALICE_HASH)


def machine(rom):
    checked(rom, STOCK_HASH)
    cpu = Uc(UC_ARCH_ARM, UC_MODE_THUMB)
    cpu.mem_map(XIP, 0x400000)
    cpu.mem_write(XIP, rom[:0x16cc20])
    cpu.mem_map(0xf0000000, 0x400000)
    cpu.mem_map(0x1000000, 0x100000)
    # Scratch allocator (return one fixed workspace) and no-op free.
    cpu.mem_write(0x1000000, pack('<HHI', 0x4800, 0x4770, 0x1010000))
    return cpu


def snippet(cpu, start, end, args=(), limit=10000):
    regs = UC_ARM_REG_R0, UC_ARM_REG_R1, UC_ARM_REG_R2, UC_ARM_REG_R3
    for reg, value in zip(regs, args):
        cpu.reg_write(reg, value)
    cpu.emu_start(start | 1, end, timeout=30000000, count=limit)
    if cpu.reg_read(UC_ARM_REG_PC) != end:
        raise ValueError(f"unexpected stop in block {start:#x}")
    return cpu.reg_read(UC_ARM_REG_R0)


def frame(cpu):
    cpu.reg_write(UC_ARM_REG_SP, STACK)
    cpu.reg_write(UC_ARM_REG_LR, RETURN | 1)


def secondary(rom, dictionary):
    # Arguments recovered from 1000F1C6..1000F1FE and 100297F0..1002983C.
    cpu = machine(rom)
    cpu.mem_write(ALICE, checked(dictionary, ALICE_HASH))
    size, packed = 0x166fdc, 0xa97de - 13
    cpu.mem_write(CTX, pack('<7I', size, packed, CTX + 12, ALICE, len(dictionary),
                            0x1000001, 0x1000003))
    cpu.mem_write(STACK, pack('<6I', 0x100c3440, 5, 0, CTX + 8, CTX + 20, 3))
    frame(cpu)
    rc = snippet(cpu, 0x100297f0, RETURN, (SECONDARY, CTX, 0x100c344d, CTX + 4),
                 limit=1000000000)
    if rc or unpack_from('<II', cpu.mem_read(CTX, 8)) != (size, packed):
        raise ValueError("secondary decoder result or length mismatch")
    return checked(bytes(cpu.mem_read(SECONDARY, size)), SECONDARY_HASH)


def segments(rom):
    """Isolate the real 10045444 wrapper and check both length pointers."""
    checked(rom, STOCK_HASH)
    for selector, bank, address, stored in TABLES:
        src, size, length, dest, _ = descriptor(rom, XIP, address, stored)
        if stored:
            data = rom[src:src + length]
        else:
            cpu = machine(rom)
            frame(cpu)
            cpu.mem_write(CTX, pack('<II', 0x1000001, 0x1000003))
            cpu.mem_write(STACK, pack('<I', CTX))
            rc = snippet(cpu, 0x10045444, 0x10045474,
                         (0x1080000, length, XIP + src, size), limit=50000000)
            produced, _, consumed = unpack_from('<III', cpu.mem_read(STACK - 20, 12))
            if rc or (produced, consumed) != (length, size):
                raise ValueError(f"decoder failed for {address:#x}")
            data = cpu.mem_read(0x1080000, length)
        row = dict(selector=selector, bank=bank, word=dest, bytes=length,
                   stored=stored, decoded_sha256=sha256(data).hexdigest())
        if (selector, bank) == (6001, 3):
            # Isolate stock type-3 writer. Use anonymous host-backed RAM
            # and compare every word against an independent byte swap.
            start = 0x82130800
            if dest != 0x400 or length != 3066:
                raise ValueError("unexpected C12 dimensions")
            cpu.mem_map(0x82130000, 8192)
            cpu.mem_write(0x82130000, b'\xa5' * 8192)
            frame(cpu)
            snippet(cpu, 0x10044f0c, RETURN, (bank, dest, length, 0x1080000),
                    limit=30000)
            expected = bytearray(length)
            expected[0::2], expected[1::2] = data[1::2], data[0::2]
            if cpu.mem_read(start - 2, length + 4) != b'\xa5\xa5' + expected + b'\xa5\xa5':
                raise ValueError("C12 word packing or boundary mismatch")
            row.update(aperture=hex(start), written_sha256=sha256(expected).hexdigest())
        yield row


def dispatch(rom, sec, event, ctrl, registered=True):
    """Exercise selected AP blocks with supplied observations and no DSP or OS."""
    cpu = machine(rom)
    cpu.mem_write(SECONDARY, checked(sec, SECONDARY_HASH))
    cpu.mem_map(0x82207000, 4096)  # disposable RAM, only the mailbox page
    cpu.mem_write(0x82207e0c, pack('<3H', ctrl, 16, 32))
    cpu.mem_write(0xf00ac794, b'\1')  # explicitly choose DSP branch
    if registered:
        frame(cpu)
        snippet(cpu, 0xf0303838, 0xf0303842)
    frame(cpu)
    # Save the input ID. Skip timestamp, debug and peripheral write.
    snippet(cpu, 0x1001a148, 0x1001a150, (event,))
    # Run the stock classifier and lookup up to the first scheduling
    # call or lookup return. Neither case executes the raw-ID tail.
    stop = 0x1001b606 if registered and event == 5 else 0x1001a1ce
    snippet(cpu, 0x1001a178, stop, limit=256)
    pending, = unpack_from('<H', cpu.mem_read(0xf00614d0, 2))
    if pending:
        if stop != 0x1001b606:
            raise ValueError("slot match without scheduling edge")
        frame(cpu)
        # Enter after pre-helper, omit critical-section enter/leave veneers.
        snippet(cpu, 0x1001377a, 0x10013796)
        snippet(cpu, 0x1001379a, 0x100137a0)
        snippet(cpu, 0x100137a4, 0xf03037b0)
        snippet(cpu, 0xf03037b0, 0xf0303660)
    observed, left, right = unpack_from('<3H', cpu.mem_read(0x82207e0c, 6))
    remaining, = unpack_from('<H', cpu.mem_read(0xf00614d0, 2))
    return dict(registered=registered, event=event, pending=pending,
                pending_after=remaining, ctrl_input=ctrl, ctrl_output=observed,
                pointers_after=[left, right],
                saved_geometry=list(unpack_from('<3H', cpu.mem_read(0xf00ac788, 6))))


def irq_input(rom, sec, mask, lane, event, forwarded):
    """Check stock lane filtering in disposable RAM before the event handler.

    The test supplies status and data separately. No interrupt is generated.
    Stop at the handler or after all three lane tests, before the fourth.
    """
    cpu = machine(rom)
    cpu.mem_write(SECONDARY, checked(sec, SECONDARY_HASH))
    cpu.mem_map(0x82ca0000, 4096)
    cpu.mem_write(0x82ca0010, pack('<H', mask))
    cpu.mem_write(0x82ca0060 + 4 * lane, pack('<H', event))
    frame(cpu)
    # Enter after masking. Bits 2 and 3 are absent from these test cases.
    stop = 0x1001a148 if forwarded else 0xf027d534
    result = snippet(cpu, 0xf027d4ae, stop, limit=96)
    return dict(mask=mask, lane=lane, input=event,
                handler_arg=result if stop == 0x1001a148 else None)


def open_branch(rom, sec, mode):
    """Run across the selector veneer, then inspect the branch after the call."""
    cpu = machine(rom)
    cpu.mem_write(SECONDARY, checked(sec, SECONDARY_HASH))
    cpu.mem_map(0x82207000, 4096)
    cpu.mem_write(0xf00ac794, bytes([mode]))
    frame(cpu)
    snippet(cpu, 0xf030382a, 0xf0303832)
    cpu.reg_write(UC_ARM_REG_R6, 0xf00ac778)
    selector = snippet(cpu, 0xf03038aa, 0x1005b8a0)
    # Omit the entire loader. Do not assume a successful return.
    stop = 0xf02ae2ac if mode else 0xf030390c
    snippet(cpu, 0xf03038be, stop, (0xffffffff,))
    return dict(mode=mode, selector=selector, next_pc=hex(stop))


def task_records(rom, dictionary, sec):
    """Read only three known task descriptors through their factory literals."""
    for index in (43, 44, 97):
        factory, = unpack_from('<I', rom, 0x64430 + 24 * index + 16)
        kind, pc, va = scan_thumb(dictionary, ALICE, factory - 1, 8)[0]
        if kind != 'LITERAL' or pc != factory - 1:
            raise ValueError('unexpected task factory')
        entry, init = unpack_from('<2I', sec, va - SECONDARY)
        yield dict(index=index, factory=hex(factory), descriptor=hex(va),
                   entry=hex(entry), init=hex(init))


def report(path):
    with path.open('rb') as source:
        rom = checked(source.read(0x400001), STOCK_HASH)
    dictionary = alice(rom)
    sec = secondary(rom, dictionary)
    return dict(scope='isolated AP fragments, supplied events and mailbox inputs',
                stock_sha256=STOCK_HASH, alice_sha256=ALICE_HASH,
                secondary_sha256=SECONDARY_HASH,
                tasks=list(task_records(rom, dictionary, sec)),
                branches=[open_branch(rom, sec, mode) for mode in (0, 1)],
                cases=[dispatch(rom, sec, *case) for case in
                       ((5, 1), (5, 2), (6, 2), (5, 2, False))],
                lanes=[irq_input(rom, sec, *case) for case in
                       ((16, 0, 5, True), (32, 1, 5, True), (64, 2, 5, True),
                        (32, 0, 5, False), (16, 0, 0x8888, False),
                        (32, 1, 0x8888, True), (64, 2, 0, False))],
                segments=list(segments(rom)))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('dump', type=Path)
    try:
        print(json.dumps(report(parser.parse_args().dump), sort_keys=True, indent=2))
    except (OSError, UcError, ValueError) as error:
        parser.error(str(error))
