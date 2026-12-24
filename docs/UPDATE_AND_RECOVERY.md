# Update and recovery architecture proposal

Status: design proposal only. No installer, flash writer, persistent image,
or recovery path has been tested. See
[`PERSISTENT_BOOT_READINESS.md`](PERSISTENT_BOOT_READINESS.md) for the
current installation gates.

## Storage roles

Do not plan two complete kernel images in NOR. The legacy primary slot is
reported as `0x00A000–0x1FC000` (about 1.93 MiB), while the current RAM Image
is about 0.98 MB before a cold-boot stage and container metadata. The exact
available NOR space is not revalidated and the slot is occupied by the
existing firmware. Preserve NOR for the minimum boot and recovery code only
if a replacement contract is independently proven.

Candidate architecture after that gate:

- NOR: small first-stage loader and a recovery entry point, with no full
  duplicate kernel slot.
- SD: two complete kernel/initramfs bundles or a current and previous bundle,
  stored as ordinary files on a Linux filesystem.
- System root: immutable or read-only system image selected by a small
  manifest; writable settings and user data remain separate.
- USB RAM boot: retained as a development and recovery path regardless of
  persistent boot status.

SD A/B bundles are only viable if the NOR loader can initialize MSDC, read a
filesystem or a fixed bundle format, validate the bundle and load it into
PSRAM. That path is not implemented. The 32 GB card capacity is user-reported;
it does not establish controller, filesystem or cold-boot support.

## Update transaction

Once storage and boot support exist, use this sequence:

1. Keep the active bundle and its manifest untouched.
2. Write the candidate into the inactive SD slot using a bounded host or
   userspace transfer.
3. Read it back and verify a cryptographic digest and declared image length.
4. Validate every load range against measured PSRAM reservations and verify
   kernel entry metadata.
5. Write a new generation manifest to a temporary file, sync it, rename it,
   and sync the containing directory if the selected filesystem guarantees
   those semantics.
6. On next boot, attempt the new generation once. If a kernel/userspace
   health record is not committed by an explicit health deadline, revert to
   the previous generation.
7. Never erase the previous known-good bundle until the new generation has
   completed a separately observed hardware acceptance period.

The manifest needs a version, generation, slot, byte length, digest, load
address/entry contract and format identifier. Reject truncated, unknown or
out-of-range values. A digest detects corruption but does not authenticate an
untrusted update; signature policy remains a separate security decision.

## Recovery modes

The first recovery mechanism should remain the already exercised RAM-only
BootROM loader, followed by a host-provided recovery kernel. The legacy
flasher's backup/restore code and old GFH behavior are reference evidence,
not a verified LavOS recovery system. Do not rely on USB enumeration after a
fault as the only recovery signal.

Before installation readiness, demonstrate all of the following without
touching protected regions: exact-device identification, full private backup
readback, hash verification, loader validation, RAM-only execution of the
candidate first stage, and a recovery procedure that restores a known-good
image. Any future installer must default to a parsed dry-run plan and require
a separate explicit owner authorization for a concrete persistent write.

## Current blockers

- Cold boot initialization and the Linux loader contract are not implemented.
- No Linux NOR or SD boot image has been generated.
- NOR free-space and actual current-device contents are not verified.
- SD driver, root filesystem and durable manifest update are not implemented.
- Recovery after a changed boot slot has not been tested.
- No persistent write is authorized by this proposal.
