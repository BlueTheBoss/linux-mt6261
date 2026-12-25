"""Bounded sparse-file backing for disposable LavEmu SD images."""

import os
import stat


SECTOR_SIZE = 512


class StorageError(OSError):
    pass


class VirtualSdImage:
    """Sector access to an ordinary regular file, never a host block device."""

    def __init__(self, path, readonly=False, fail_reads=(), fail_writes=()):
        self.path = os.fspath(path)
        self.readonly = bool(readonly)
        self.fail_reads = set(fail_reads)
        self.fail_writes = set(fail_writes)
        flags = (os.O_RDONLY if readonly else os.O_RDWR) | getattr(os, "O_NOFOLLOW", 0)
        self.fd = os.open(self.path, flags)
        info = os.fstat(self.fd)
        if not stat.S_ISREG(info.st_mode) or info.st_size == 0 or info.st_size % SECTOR_SIZE:
            os.close(self.fd)
            self.fd = -1
            raise StorageError("virtual SD image must be a nonempty regular 512-byte-sector file")
        self.sectors = info.st_size // SECTOR_SIZE

    @classmethod
    def create(cls, path, sectors, mode=0o600):
        if sectors <= 0:
            raise ValueError("virtual SD image must contain at least one sector")
        flags = os.O_RDWR | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0)
        fd = os.open(os.fspath(path), flags, mode)
        try:
            os.ftruncate(fd, sectors * SECTOR_SIZE)
            os.fsync(fd)
        except Exception:
            os.close(fd)
            os.unlink(os.fspath(path))
            raise
        os.close(fd)
        return cls(path)

    def _check_lba(self, lba):
        if not isinstance(lba, int) or not 0 <= lba < self.sectors:
            raise StorageError("sector address outside virtual SD image")

    def read_sector(self, lba):
        self._check_lba(lba)
        if lba in self.fail_reads:
            raise StorageError("injected virtual SD read failure at sector %d" % lba)
        data = os.pread(self.fd, SECTOR_SIZE, lba * SECTOR_SIZE)
        if len(data) != SECTOR_SIZE:
            raise StorageError("short virtual SD sector read at sector %d" % lba)
        return data

    def write_sector(self, lba, data):
        self._check_lba(lba)
        if self.readonly:
            raise StorageError("virtual SD image is read-only")
        if lba in self.fail_writes:
            raise StorageError("injected virtual SD write failure at sector %d" % lba)
        data = bytes(data)
        if len(data) != SECTOR_SIZE:
            raise ValueError("sector write must contain exactly 512 bytes")
        written = os.pwrite(self.fd, data, lba * SECTOR_SIZE)
        if written != SECTOR_SIZE:
            raise StorageError("short virtual SD sector write at sector %d" % lba)

    def sync(self):
        if self.readonly:
            return
        os.fsync(self.fd)

    def close(self):
        if self.fd >= 0:
            os.close(self.fd)
            self.fd = -1

    def __enter__(self):
        return self

    def __exit__(self, _type, _value, _traceback):
        self.close()
