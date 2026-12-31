"""Read-only discovery and audited backend integration for LavFlash."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import struct
import zlib

ROOT = Path(__file__).resolve().parents[2]
USB_IDS = {
    ("0e8d", "0003"): "MediaTek BootROM enumerated; protocol handshake unverified",
    ("0525", "a4a0"): "Linux Gadget Zero enumerated; Linux execution evidence limited to USB enumeration",
    ("0525", "a4a6"): "Linux USB serial gadget enumerated; attach console to verify interaction",
}
FEATURE_KEYS = (
    ("CONFIG_USB_G_SERIAL=y", "USB gadget serial"),
    ("CONFIG_MT6261_LAVBOOT_CONSOLE=y", "LavBoot LCD printk console"),
    ("CONFIG_MT6261_INITCALL_TRACE=y", "MT6261 initcall trace"),
    ("CONFIG_MT6261_LCD_FRAMEBUFFER=y", "MT6261 RGB565 framebuffer (read/write)"),
    ("CONFIG_MT6261_LCD_DIAG=y", "LCD diagnostic"),
    ("CONFIG_MT6261_LCD_PATTERN=y", "LCD patterns"),
    ("CONFIG_FB_MT6261=y", "MT6261 framebuffer"),
    ("CONFIG_KEYBOARD_MT6261=y", "keypad input"),
    ("CONFIG_RTC_DRV_MT6261=y", "read-only RTC candidate"),
    ("CONFIG_LEDS_MT6261_KPLED=y", "keypad LED class"),
    ("CONFIG_LEDS_MT6261=y", "keypad LED class"),
    ("CONFIG_MMC_MT6261=y", "MSDC candidate"),
    ("CONFIG_SLOB=y", "SLOB allocator"),
)


def sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


@dataclass(frozen=True)
class ImageRecord:
    build_dir: Path
    config_name: str
    image_size: int
    package_size: int
    stage_size: int
    image_sha256: str
    package_sha256: str
    stage_sha256: str
    features: tuple[str, ...]
    purpose: str
    valid: bool
    reason: str


def _stage_record(build_dir: Path) -> bytes:
    handoff = build_dir / "handoff"
    manifest_path = handoff / "diagnostic/manifest.json"
    manifest = json.loads(manifest_path.read_text())
    item = manifest["0"]
    stage = (handoff / "diagnostic" / item["file"]).read_bytes()
    if len(stage) != item["size"] or sha256(stage) != item["sha256"]:
        raise ValueError("SYSRAM stage differs from its manifest")
    base_stage = (handoff / "stage.bin").read_bytes()
    if base_stage != stage:
        raise ValueError("loader stage does not match manifest checkpoint 0")
    return stage


def inspect_image(build_dir: Path) -> ImageRecord:
    build_dir = build_dir.resolve()
    image_path = build_dir / "arch/arm/boot/Image"
    package_path = build_dir / "handoff/staged-image.bin"
    config_path = build_dir / ".config"
    report_path = build_dir / "handoff/sizes.txt"
    purpose = build_dir.name
    image = image_path.read_bytes()
    package = package_path.read_bytes()
    config = config_path.read_text().splitlines()
    required_config = {"CONFIG_ARCH_MT6261=y", "CONFIG_CPU_ARM7EJS=y",
                       "# CONFIG_MMU is not set"}
    if not required_config.issubset(set(config)):
        raise ValueError("image config is not the expected ARM7EJ-S NOMMU MT6261 target")
    report = report_path.read_text()
    stage = _stage_record(build_dir)
    if "Kernel entry:" not in report or "Kernel resident end:" not in report:
        raise ValueError("audited size report is incomplete")
    if len(package) < 16:
        raise ValueError("staging package is truncated")
    magic, image_size, resident_end, crc = struct.unpack_from("<4I", package)
    if magic != 0x4C415649 or image_size != len(image) or package[16:] != image:
        raise ValueError("package header or embedded Image mismatch")
    if crc != zlib.crc32(image):
        raise ValueError("package Image CRC mismatch")
    if not 0x8000 < resident_end <= 0x00200000:
        raise ValueError("resident kernel boundary outside the RAM staging window")
    enabled = set(config)
    features = tuple(label for key, label in FEATURE_KEYS if key in enabled)
    config_name = next((line.split("=", 1)[1].strip('"') for line in config
                        if line.startswith("CONFIG_LOCALVERSION=")), "") or "MT6261 config"
    report_records = {}
    for line in report.splitlines():
        fields = line.split()
        if len(fields) == 5 and fields[2] == "bytes," and fields[3] == "SHA-256":
            report_records[fields[0].rstrip(":")] = (int(fields[1]), fields[4])
    for label, payload in (("Image", image), ("staged-image.bin", package), ("stage.bin", stage)):
        expected = report_records.get(label)
        if expected is None:
            raise ValueError(f"audited size report has no {label} record")
        if expected != (len(payload), sha256(payload)):
            raise ValueError(f"{label} differs from audited size report")
    return ImageRecord(build_dir, config_name, len(image), len(package), len(stage),
                       sha256(image), sha256(package), sha256(stage), features,
                       purpose, True, "package, manifest and audit report match")


def discover_images(out_root: Path | None = None) -> list[ImageRecord]:
    root = out_root or ROOT / "build/out"
    records = []
    if not root.is_dir():
        return records
    for image in sorted(root.glob("*/arch/arm/boot/Image")):
        build_dir = image.parents[3]
        try:
            records.append(inspect_image(build_dir))
        except (OSError, ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            records.append(ImageRecord(build_dir, "unknown", image.stat().st_size,
                                       0, 0, sha256(image.read_bytes()), "", "", (),
                                       build_dir.name, False, str(exc)))
    return records


def usb_devices(sysfs: Path = Path("/sys/bus/usb/devices")) -> list[tuple[str, str]]:
    found = []
    try:
        paths = list(sysfs.iterdir())
    except OSError:
        return found
    for path in paths:
        try:
            vendor = (path / "idVendor").read_text().strip().lower()
            product = (path / "idProduct").read_text().strip().lower()
        except OSError:
            continue
        key = (vendor, product)
        if key in USB_IDS:
            found.append((f"{vendor}:{product}", USB_IDS[key]))
    return sorted(found)


def state_for_devices(devices: list[tuple[str, str]]) -> str:
    return "No supported LavOS or BootROM USB device enumerated" if not devices else "; ".join(
        f"{identity}: {description}" for identity, description in devices)


def session_root() -> Path:
    import os
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return base / "lavflash/sessions"


MTK_DUMP = ROOT / "references/re-mt6261/mediatek_flash/mtk_dump"
MTK_PAYLOAD = ROOT / "references/re-mt6261/mediatek_flash/payload/payload.bin"
NOR_CAPACITY = 0x400000
NOR_SLOT_START = 0x00A000
NOR_SLOT_END = 0x1FC000
NOR_SLOT_MAX = NOR_SLOT_END - NOR_SLOT_START  # 0x1F2000 (2,039,808 B)
NOR_ERASE_ALIGN = 0x1000
import os
_PERSISTENT_GFH_ENV = os.environ.get("LAVOS_PERSISTENT_GFH", "").strip()
PERSISTENT_MANIFEST_PATH = ROOT / "configs/artifacts/persistent-manifest.json"
PERSISTENT_GFH_DEFAULT = Path(_PERSISTENT_GFH_ENV) if _PERSISTENT_GFH_ENV else (
    ROOT / "build/out/campaign-a/persistent-F/lavos-xip-profile-f-perf.gfh.bin"
)


def _unique_manifest_fields(pairs: list[tuple[str, object]]) -> dict[str, object]:
    fields = {}
    for key, value in pairs:
        if key in fields:
            raise ValueError(f"duplicate manifest field {key!r}")
        fields[key] = value
    return fields


def _check_manifest_slot(fields: dict, *, required: bool) -> None:
    for key, expected in (("slot_start", NOR_SLOT_START), ("slot_end", NOR_SLOT_END)):
        if not required and key not in fields:
            continue
        value = fields.get(key)
        if not isinstance(value, str) or int(value, 16) != expected:
            raise ValueError(f"manifest {key} mismatch")
    if "slot_max_bytes" in fields and fields["slot_max_bytes"] != NOR_SLOT_MAX:
        raise ValueError("manifest slot_max_bytes mismatch")


def load_persistent_manifest(manifest_path: Path = PERSISTENT_MANIFEST_PATH) -> dict[str, object]:
    """Load and validate the canonical persistent artifact manifest."""
    if not manifest_path.is_file():
        raise ValueError(f"persistent artifact manifest not found: {manifest_path}")
    data = json.loads(manifest_path.read_text(encoding="utf-8"),
                      object_pairs_hook=_unique_manifest_fields)
    if not isinstance(data, dict):
        raise ValueError("persistent manifest must be a JSON object")
    if data.get("schema") != "lavos-persistent-artifact-manifest-v1":
        raise ValueError(f"unexpected manifest schema: {data.get('schema')!r}")
    _check_manifest_slot(data, required=False)
    artifacts = data.get("artifacts")
    if not isinstance(artifacts, dict) or not artifacts:
        raise ValueError("manifest contains no artifacts")
    return data


def resolve_manifest_artifact(
    name: str | None = None,
    manifest_path: Path = PERSISTENT_MANIFEST_PATH,
    repo_root: Path = ROOT,
) -> tuple[Path, dict[str, object]]:
    """Resolve and verify an artifact from the canonical manifest."""
    manifest = load_persistent_manifest(manifest_path)
    key = manifest.get("active_product") if name is None else name
    artifacts = manifest["artifacts"]
    if not isinstance(key, str) or not key or key not in artifacts:
        raise ValueError(f"artifact key {key!r} not found in manifest {manifest_path}")
    entry = artifacts[key]
    if not isinstance(entry, dict):
        raise ValueError(f"manifest entry {key!r} is malformed")
    classification = entry.get("classification", "")
    active_classes = ("known_good_physical", "product_candidate", "release_candidate")
    if name is None and classification not in active_classes:
        raise ValueError(
            f"active_product {key!r} has disallowed classification {classification!r}")
    if classification not in (*active_classes, "experimental", "known_good_recovery", "deprecated"):
        raise ValueError(f"unknown manifest classification {classification!r}")
    for field in ("source_revision", "profile"):
        value = entry.get(field)
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"manifest entry {key!r} has missing {field}")
    _check_manifest_slot(entry, required=True)
    if "recovery_compatible" in entry and entry["recovery_compatible"] is not True:
        raise ValueError(f"manifest entry {key!r} is not recovery compatible")
    raw_path = entry.get("path", "")
    if not isinstance(raw_path, str) or not raw_path:
        raise ValueError(f"manifest entry {key!r} has missing path")
    path = Path(raw_path)
    if not path.is_absolute():
        path = repo_root / path
    expected_size = entry.get("size_bytes")
    if type(expected_size) is not int or not 0 < expected_size <= NOR_SLOT_MAX:
        raise ValueError(f"invalid manifest size_bytes for {key!r}")
    expected_sha = entry.get("sha256")
    if not isinstance(expected_sha, str) or len(expected_sha) != 64 or any(
            digit not in "0123456789abcdef" for digit in expected_sha):
        raise ValueError(f"invalid manifest sha256 for {key!r}")
    meta = inspect_persistent_gfh(path)
    if meta["size"] != expected_size:
        raise ValueError(
            f"manifest size mismatch for {key!r}: expected {expected_size} B, got {meta['size']} B")
    if meta["sha256"] != expected_sha:
        raise ValueError(
            f"manifest SHA-256 mismatch for {key!r}: expected {expected_sha}, got {meta['sha256']}")
    meta["manifest_key"] = key
    meta["classification"] = classification
    meta["source_revision"] = entry["source_revision"]
    meta["profile"] = entry["profile"]
    meta["validation_status"] = entry.get("validation_status", "unknown")
    return path, meta


def resolve_default_persistent_gfh(
    out_root: Path = ROOT / "build/out",
    manifest_path: Path = PERSISTENT_MANIFEST_PATH,
) -> Path:
    """Return explicit env override, or the verified active product from the canonical manifest.

    Never silently selects an experimental or deprecated artifact by filesystem mtime.
    """
    env = os.environ.get("LAVOS_PERSISTENT_GFH", "").strip()
    if env:
        return Path(env)
    path, _ = resolve_manifest_artifact(manifest_path=manifest_path, repo_root=ROOT)
    return path


def backup_root() -> Path:
    import os
    base = Path(os.environ.get("XDG_STATE_HOME", Path.home() / ".local/state"))
    return base / "lavflash/backups"


def inspect_persistent_gfh(path: Path) -> dict[str, object]:
    """Validate an unsigned GFH image for the protected 0x00A000..0x1FC000 slot."""
    if not path.is_file():
        raise ValueError(f"persistent GFH image not found: {path}")
    data = path.read_bytes()
    if len(data) < 0x5B4:
        raise ValueError(f"GFH image too small ({len(data)} B)")
    if len(data) > NOR_SLOT_MAX:
        raise ValueError(
            f"GFH image ({len(data)} B) exceeds safe slot 0x{NOR_SLOT_START:06x}..0x{NOR_SLOT_END:06x} ({NOR_SLOT_MAX} B)")
    if data[:4] != b"MMM\x01" or data[8:17] != b"FILE_INFO":
        raise ValueError("missing GFH FILE_INFO signature")
    if data[0x1B] != 0:
        raise ValueError(f"expected unsigned sig_type=0, got {data[0x1B]}")
    load_addr, file_len = struct.unpack_from("<II", data, 0x1C)
    hdr_off = struct.unpack_from("<I", data, 0x28)[0]
    jump_off = struct.unpack_from("<I", data, 0x30)[0]
    if load_addr != 0x1000A000:
        raise ValueError(f"unexpected load_addr=0x{load_addr:08x} (expected 0x1000a000)")
    if hdr_off != 0x5B0 or jump_off != 0x5B0:
        raise ValueError(f"unexpected offset/jump_off=0x{hdr_off:x}/0x{jump_off:x} (expected 0x5b0)")
    if file_len != len(data):
        raise ValueError(f"GFH file_len={file_len} != actual size {len(data)}")
    entry_word = struct.unpack_from("<I", data, 0x5B0)[0]
    if entry_word >> 24 != 0xea:
        raise ValueError(f"entry word 0x{entry_word:08x} is not an unconditional ARM B")
    # ARM B uses a signed 24-bit word displacement relative to PC + 8.
    displacement = entry_word & 0xffffff
    if displacement & 0x800000:
        displacement -= 0x1000000
    target = jump_off + 8 + displacement * 4
    if target < hdr_off or target + 4 > len(data):
        raise ValueError(f"GFH branch target 0x{target:x} outside payload")
    erase_len = (len(data) + NOR_ERASE_ALIGN - 1) & ~(NOR_ERASE_ALIGN - 1)
    if NOR_SLOT_START + erase_len > NOR_SLOT_END:
        raise ValueError(
            f"erase span 0x{NOR_SLOT_START:06x}+0x{erase_len:x} exceeds protected 0x{NOR_SLOT_END:06x}")
    return {
        "path": str(path),
        "size": len(data),
        "erase_len": erase_len,
        "slot_start": NOR_SLOT_START,
        "slot_end": NOR_SLOT_END,
        "headroom": NOR_SLOT_MAX - len(data),
        "entry_addr": 0x1000A5B0,
        "entry_word": entry_word,
        "sha256": sha256(data),
    }

