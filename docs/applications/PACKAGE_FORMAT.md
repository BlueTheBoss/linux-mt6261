# LavOS application package format v1

Status: `HOST_VALIDATED` packaging and extraction tools. No target installer,
executable ABI, filesystem integration, or application execution is claimed.

## Container

A `.lapp` is a deterministic ZIP archive using stored entries. It contains one
`META/manifest.json` and a bounded set of regular payload files. The manifest
identifies `format: "lavos-app-v1"`, `app_id`, `version`, `name`, `entry`,
`license`, and a sorted file list containing each file's canonical relative
path, byte length, SHA-256, and mode (`0644` or `0755`). Optional fields are
`minimum_system` and `memory_limit_kib`. `entry` must name an executable-mode
payload, but the packer does not validate bFLT, ELF, CPU instructions, or ABI.

The format caps manifests at 64 KiB, the payload at 32 MiB, and members at
1024. It rejects absolute paths, backslashes, `.` and `..` components,
duplicate members, symlinks and other non-regular entries, undeclared files,
duplicate JSON object keys, size mismatches, and checksum failures. Extraction
requires a destination
that does not already exist and writes into a temporary sibling directory
before publishing it. The final directory rename uses Linux
`renameat2(RENAME_NOREPLACE)` so a destination created during extraction is
not replaced. If the host libc does not expose that operation, extraction
fails closed and removes its temporary tree. Packaging refuses to overwrite
an existing output.

Package SHA-256 and per-file SHA-256 values provide integrity checks, not
publisher authentication or signatures. A manifest license field does not
replace source notices or the repository's third-party inventory.

## Commands

From the repository root, with an application source directory containing
`app.json`, an executable entry, and optional resources:

```sh
python3 tools/lavos_app_package.py pack path/to/app path/to/output.lapp
python3 tools/lavos_app_package.py verify path/to/output.lapp
python3 tools/lavos_app_package.py extract path/to/output.lapp path/to/unpacked
```

The packer uses only the Python standard library. The output path and
extraction destination must not already exist. No device access or storage
write is performed by these commands.

## Host tests

```sh
python3 -m unittest tools.test_lavos_app_package -v
```

Tests use temporary directories and cover deterministic output, verified
extraction, binary payload preservation, duplicate-member, duplicate-key and
traversal rejection, source symlink rejection, checksum failure, existing
destinations, and a destination appearing at publication time. These are
host-side format tests only.

## Example `app.json`

```json
{
  "app_id": "lavos.notes",
  "version": "0.1.0",
  "name": "Notes",
  "entry": "bin/notes.bflt",
  "license": "GPL-2.0-or-later",
  "minimum_system": "0.1",
  "memory_limit_kib": 96
}
```

The target package manager must separately validate the executable format,
resource budget, permissions, install paths, compatibility, and runtime
dependencies. A package is not considered installable merely because this
host tool verifies it.
