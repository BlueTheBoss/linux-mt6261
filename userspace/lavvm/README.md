# LavVM reference library

LavVM is an opt-in, single-threaded userspace library for explicit file-backed
buffers on NOMMU systems. It uses caller-supplied offsets and ordinary RAM
buffers; it does not emulate pointers, paging or Linux swap.

The caller opens and sizes a regular backing file. `lavvm_create()` accepts a
logical size and a fixed block cache. The library allocates exactly
`block_size * cache_blocks` bytes for cached data plus bounded metadata. Reads
load blocks on demand. Writes dirty cached blocks. A write that replaces a
whole logical block skips the backing read, including for a short final block.
Partial writes still load missing blocks to preserve surrounding bytes.
The cache chooses the least-
recently-used clean slot first; when every slot is dirty, it writes back the
least-recently-used dirty slot before eviction. `lavvm_sync()` writes dirty
blocks and calls `fsync()` before clearing any dirty flags. On writeback or
sync failure, dirty data remains cached for a retry. `destroy()` does
not write implicitly, so callers must check `sync()` before treating changes
as durable.

The descriptor is borrowed and must remain open. The current implementation is
single-threaded, uses regular files, has a fixed logical size, and has no
crash-consistent transaction or checksum format. Target use of files larger
than 2 GiB requires a NOMMU libc with 64-bit `pread`/`pwrite` offsets. A failed multi-block write
may have changed earlier blocks in cache; callers should treat the operation
as partially applied. File-system cache memory is additional to the LavVM
cache. This prototype is host-validated only and is not yet integrated into
the device userspace or SD-backed root.

`lavvm_create()` rejects descriptors with `O_APPEND`. Linux `pwrite()` ignores
the supplied offset and appends when that status flag is set, which would
break block placement during writeback.

`lavvm_get_stats()` reports `allocated_bytes`, the sum of requested allocation
sizes for the context, slot array and cache payload. It excludes allocator
metadata, alignment, libc state and filesystem page cache. Creation rejects
cache geometry whose allocation-size sum would overflow `size_t`. This is a
host API accounting value; target totals must be measured with the target ABI
because pointer and structure sizes can differ.

Run the host checks from the repository root:

```sh
make -C userspace/lavvm check
```

The test uses temporary ordinary files and covers bounded residency, partial
block reads and writes, clean-first eviction, explicit sync, bounds checking,
retention of dirty data after a read-only-backing writeback failure, and cache
invalidation after a short failed fill into an evicted slot. The latter
regression prevents partially read replacement bytes from being returned as
the old cached block. It also rejects an append-mode descriptor before a
cached write can be committed to the wrong backing-file offset.

The same host check compares 1, 2, 4, 8, and 16 cache slots using an identical
64 KiB full-write, sync, reverse-read workload. It verifies every returned byte
and reports requested allocation, backing reads, writebacks, and evictions.
These figures describe the synthetic host sequence; they do not select a
production cache size or predict physical SD throughput. See
`docs/evidence/optimization/lavvm-cache-matrix.json` for the measured rows.
