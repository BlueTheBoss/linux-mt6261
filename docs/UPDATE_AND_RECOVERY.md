# Update and recovery architecture

Updated: 2026-12-29

Persistent boot from the reviewed NOR slot and an owner-operated guarded
`LavFlash` workflow have physical evidence. GUI v5 was physically displayed;
GUI v6 is a separate hardware-pending candidate. This does not establish a
transactional A/B updater, rollback after a failed product update, or a
complete release recovery campaign. Current retained artifact identities are
in [`PERSISTENT_GUI_DEPLOYMENT.md`](PERSISTENT_GUI_DEPLOYMENT.md).

## Storage roles

Do not plan two complete kernel images in NOR. The reviewed LavOS installation
window is `0x00A000–0x1FC000`, exactly 2,039,808 bytes (1,992 KiB, about
1.945 MiB). The bootloader below `0x00A000`, settings pool at
`0x1FC000–0x200000`, and upper flash regions remain protected. The retained v5
and v6 persistent bundles each fit within the reviewed window; this is not
permission to enlarge it or rewrite protected areas.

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

Keep the separately retained known-good recovery image, native USB recovery
shell, and private verified NOR backups. A recovery test must identify its
exact artifact and not rely on USB enumeration after a fault as the only
signal. The legacy flasher's backup/restore code and old GFH behavior remain
reference evidence, not proof of transactional update recovery.

For future update readiness, preserve exact-device identification, full
private backup readback, hash verification, loader validation, RAM-only
execution of candidates where supported, and a recovery procedure that
restores a known-good image. Persistent writes continue to require a reviewed
candidate and explicit owner operation through the guarded workflow.

## Remaining update blockers

- Transactional A/B updates and automatic rollback are not implemented.
- Durable app-data filesystem and update manifest semantics are incomplete.
- Recovery after an interrupted product update has not been demonstrated.
- Device contents must be re-identified and backed up for every physical write
  session; prior evidence is specific to its recorded artifact/session.
- Physical SD writes remain outside the accepted workflow until a separately
  approved disposable card or region is available.
