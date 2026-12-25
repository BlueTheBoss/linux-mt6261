"""Disposable copy-on-write NOR image fixture with explicit geometry.

This is a host-side flash-image helper, not an MT6261 controller model and not
a physical-device flashing interface. The caller supplies geometry because
the target's exact erase/program contract has not been independently proven.
"""

import os
import stat


class NorError(ValueError):
    pass


class VirtualNorImage:
    """Read a regular file and keep erase/program changes in a RAM overlay."""

    def __init__(self, path, size, erase_size, page_size):
        if (size <= 0 or erase_size <= 0 or page_size <= 0 or
                size % erase_size or erase_size % page_size):
            raise NorError("NOR size/erase/page geometry is inconsistent")
        flags = os.O_RDONLY | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        try:
            self.fd = os.open(path, flags)
        except OSError as exc:
            raise NorError("cannot open NOR base image: %s" % exc) from exc
        info = os.fstat(self.fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size != size:
            os.close(self.fd)
            raise NorError("NOR base must be a regular file of the exact declared size")
        self.size = size
        self.erase_size = erase_size
        self.page_size = page_size
        self._overlay = {}

    def _bounds(self, offset, length):
        if (not isinstance(offset, int) or not isinstance(length, int) or
                offset < 0 or length < 0 or offset > self.size or
                length > self.size - offset):
            raise NorError("NOR access is outside the declared image")

    def _base_read(self, offset, length):
        out = bytearray()
        while len(out) < length:
            try:
                chunk = os.pread(self.fd, length - len(out), offset + len(out))
            except OSError as exc:
                raise NorError("NOR base read failed: %s" % exc) from exc
            if not chunk:
                raise NorError("NOR base image returned a short read")
            out.extend(chunk)
        return bytes(out)

    def _block(self, index):
        block = self._overlay.get(index)
        if block is not None:
            return block
        start = index * self.erase_size
        return self._base_read(start, self.erase_size)

    def read(self, offset, length):
        self._bounds(offset, length)
        result = bytearray()
        while length:
            index = offset // self.erase_size
            within = offset % self.erase_size
            amount = min(length, self.erase_size - within)
            result.extend(self._block(index)[within:within + amount])
            offset += amount
            length -= amount
        return bytes(result)

    def program(self, offset, payload):
        payload = bytes(payload)
        self._bounds(offset, len(payload))
        if not payload:
            return
        if len(payload) > self.page_size or offset // self.page_size != (
                offset + len(payload) - 1) // self.page_size:
            raise NorError("program operation crosses a declared page boundary")
        index = offset // self.erase_size
        within = offset % self.erase_size
        original = self._block(index)
        old = original[within:within + len(payload)]
        if any((before & after) != after for before, after in zip(old, payload)):
            raise NorError("NOR programming cannot change zero bits back to one")
        changed = bytearray(original)
        changed[within:within + len(payload)] = payload
        self._overlay[index] = bytes(changed)

    def erase(self, offset, length):
        self._bounds(offset, length)
        if (offset % self.erase_size or length <= 0 or
                length % self.erase_size):
            raise NorError("erase range must align to declared erase blocks")
        for index in range(offset // self.erase_size,
                           (offset + length) // self.erase_size):
            self._overlay[index] = b"\xff" * self.erase_size

    @property
    def overlay_blocks(self):
        return len(self._overlay)

    def discard(self):
        """Drop every virtual mutation; the base file is never modified."""
        self._overlay.clear()

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
            self._overlay.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
