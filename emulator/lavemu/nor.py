"""Disposable copy-on-write NOR image fixture with explicit geometry.

This is a host-side flash-image helper, not an MT6261 controller model and not
a physical-device flashing interface. The caller supplies geometry because
the target's exact erase/program contract has not been independently proven.
"""

import os
import struct
import stat
import zlib
import fcntl


_OVERLAY_HEADER = struct.Struct(">4sIIII32s")
_OVERLAY_RECORD = struct.Struct(">II")
_OVERLAY_MAGIC = b"LNO1"
_OVERLAY_VERSION = 1


class NorError(ValueError):
    pass


class VirtualNorImage:
    """Read a regular file and keep erase/program changes in a RAM overlay."""

    def __init__(self, path, size, erase_size, page_size, overlay_path=None):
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
        self.overlay_path = overlay_path
        self.overlay_fd = None
        self._overlay_header = None
        self._overlay_poisoned = False
        self.recovered_truncated_tail = False
        if overlay_path is not None:
            try:
                self._open_overlay()
            except Exception:
                self.close()
                raise

    def _write_all(self, fd, data):
        view = memoryview(data)
        written = 0
        while written < len(view):
            try:
                count = os.write(fd, view[written:])
            except OSError as exc:
                raise NorError("NOR overlay write failed: %s" % exc) from exc
            if count <= 0:
                raise NorError("NOR overlay write made no progress")
            written += count

    def _base_digest(self):
        import hashlib
        digest = hashlib.sha256()
        offset = 0
        while offset < self.size:
            chunk = self._base_read(offset, min(65536, self.size - offset))
            digest.update(chunk)
            offset += len(chunk)
        return digest.digest()

    def _open_overlay(self):
        flags = os.O_RDWR | getattr(os, "O_CLOEXEC", 0) | getattr(os, "O_NOFOLLOW", 0)
        created = False
        try:
            self.overlay_fd = os.open(self.overlay_path, flags | os.O_CREAT | os.O_EXCL, 0o600)
            created = True
        except FileExistsError:
            try:
                self.overlay_fd = os.open(self.overlay_path, flags)
            except OSError as exc:
                raise NorError("cannot open NOR overlay: %s" % exc) from exc
        except OSError as exc:
            raise NorError("cannot create NOR overlay: %s" % exc) from exc

        try:
            fcntl.flock(self.overlay_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError as exc:
            self.close()
            raise NorError("NOR overlay is already open by another process") from exc

        info = os.fstat(self.overlay_fd)
        if not stat.S_ISREG(info.st_mode):
            self.close()
            raise NorError("NOR overlay must be a regular file")
        base_digest = self._base_digest()
        header = _OVERLAY_HEADER.pack(
            _OVERLAY_MAGIC, _OVERLAY_VERSION, self.size, self.erase_size,
            self.page_size, base_digest)
        self._overlay_header = header
        if created:
            try:
                self._write_all(self.overlay_fd, header)
                os.fsync(self.overlay_fd)
            except (OSError, NorError) as exc:
                self.close()
                raise NorError("cannot initialize NOR overlay: %s" % exc) from exc
            return

        if info.st_size < _OVERLAY_HEADER.size:
            self.close()
            raise NorError("NOR overlay header is truncated")
        raw_header = os.pread(self.overlay_fd, _OVERLAY_HEADER.size, 0)
        if len(raw_header) != _OVERLAY_HEADER.size:
            self.close()
            raise NorError("NOR overlay header is truncated")
        fields = _OVERLAY_HEADER.unpack(raw_header)
        if fields != (_OVERLAY_MAGIC, _OVERLAY_VERSION, self.size,
                      self.erase_size, self.page_size, base_digest):
            self.close()
            raise NorError("NOR overlay identity or geometry does not match base")
        record_size = _OVERLAY_RECORD.size + self.erase_size
        records_size = info.st_size - _OVERLAY_HEADER.size
        complete_records = records_size // record_size
        trailing_bytes = records_size % record_size
        offset = _OVERLAY_HEADER.size
        for _ in range(complete_records):
            raw = os.pread(self.overlay_fd, record_size, offset)
            if len(raw) != record_size:
                self.close()
                raise NorError("NOR overlay block record is truncated")
            index, expected_crc = _OVERLAY_RECORD.unpack_from(raw)
            block = raw[_OVERLAY_RECORD.size:]
            if (index >= self.size // self.erase_size or
                    zlib.crc32(block) & 0xffffffff != expected_crc):
                self.close()
                raise NorError("NOR overlay block record is invalid")
            self._overlay[index] = block
            offset += record_size
        if trailing_bytes:
            # Records are append-only and become visible only after a full
            # record has been fsynced. A short EOF tail is therefore an
            # interrupted append; preserve earlier CRC-checked records and
            # truncate only the incomplete final bytes.
            try:
                os.ftruncate(self.overlay_fd, offset)
                os.fsync(self.overlay_fd)
            except OSError as exc:
                self.close()
                raise NorError("cannot remove interrupted NOR overlay tail: %s" % exc) from exc
            self.recovered_truncated_tail = True

    def _persist_block(self, index, block):
        if self.overlay_fd is None:
            self._overlay[index] = block
            return
        if self._overlay_poisoned:
            raise NorError("NOR overlay is unusable after failed append rollback")
        record = _OVERLAY_RECORD.pack(index, zlib.crc32(block) & 0xffffffff) + block
        try:
            start = os.lseek(self.overlay_fd, 0, os.SEEK_END)
        except OSError as exc:
            raise NorError("cannot position NOR overlay append: %s" % exc) from exc
        try:
            self._write_all(self.overlay_fd, record)
            os.fsync(self.overlay_fd)
        except (OSError, NorError) as exc:
            try:
                os.ftruncate(self.overlay_fd, start)
                os.fsync(self.overlay_fd)
            except OSError:
                self._overlay_poisoned = True
            raise NorError("NOR overlay commit failed: %s" % exc) from exc
        self._overlay[index] = block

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
        self._persist_block(index, bytes(changed))

    def erase(self, offset, length):
        self._bounds(offset, length)
        if (offset % self.erase_size or length <= 0 or
                length % self.erase_size):
            raise NorError("erase range must align to declared erase blocks")
        for index in range(offset // self.erase_size,
                           (offset + length) // self.erase_size):
            self._persist_block(index, b"\xff" * self.erase_size)

    @property
    def overlay_blocks(self):
        return len(self._overlay)

    def discard(self):
        """Drop every virtual mutation; the base file is never modified."""
        if self.overlay_fd is not None:
            try:
                os.ftruncate(self.overlay_fd, len(self._overlay_header))
                self._write_all_at(self.overlay_fd, self._overlay_header, 0)
                os.fsync(self.overlay_fd)
            except (OSError, NorError) as exc:
                raise NorError("cannot reset NOR overlay: %s" % exc) from exc
        self._overlay.clear()

    def _write_all_at(self, fd, data, offset):
        view = memoryview(data)
        written = 0
        while written < len(view):
            try:
                count = os.pwrite(fd, view[written:], offset + written)
            except OSError as exc:
                raise NorError("NOR overlay header write failed: %s" % exc) from exc
            if count <= 0:
                raise NorError("NOR overlay header write made no progress")
            written += count

    def close(self):
        if self.fd is not None:
            os.close(self.fd)
            self.fd = None
        if self.overlay_fd is not None:
            os.close(self.overlay_fd)
            self.overlay_fd = None

    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        self.close()
