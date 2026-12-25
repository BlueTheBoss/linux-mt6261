#!/usr/bin/env python3
"""Build, verify, and safely extract bounded LavOS application archives.

The format is host-side packaging infrastructure. It does not install to a
device, execute an application, or claim a target executable ABI.
"""

import argparse
import ctypes
import errno
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import stat
import sys
import tempfile
import zipfile

FORMAT = "lavos-app-v1"
MANIFEST_MEMBER = "META/manifest.json"
MAX_MANIFEST_BYTES = 64 * 1024
MAX_FILES = 1024
MAX_TOTAL_BYTES = 32 * 1024 * 1024
CHUNK = 64 * 1024
APP_ID = re.compile(r"^[a-z][a-z0-9]*(?:[.-][a-z0-9]+)*$")
VERSION = re.compile(r"^[A-Za-z0-9][A-Za-z0-9.+_-]{0,63}$")


class PackageError(ValueError):
    pass


def _json_object_without_duplicates(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise PackageError("JSON object contains duplicate key: " + key)
        result[key] = value
    return result


def _load_json(data):
    return json.loads(data, object_pairs_hook=_json_object_without_duplicates)


def _safe_name(value):
    if (not isinstance(value, str) or not value or "\\" in value or
            "\x00" in value or value.startswith("/")):
        raise PackageError("invalid package path")
    path = PurePosixPath(value)
    if any(part in ("", ".", "..") for part in value.split("/")):
        raise PackageError("package path contains an unsafe component")
    if path.is_absolute() or str(path) != value:
        raise PackageError("package path is not canonical")
    return value


def _sha256_stream(stream):
    digest = hashlib.sha256()
    size = 0
    while True:
        data = stream.read(CHUNK)
        if not data:
            break
        size += len(data)
        digest.update(data)
    return size, digest.hexdigest()


def _read_app_metadata(source):
    app_json = source / "app.json"
    info = app_json.lstat()
    if not stat.S_ISREG(info.st_mode) or info.st_size > MAX_MANIFEST_BYTES:
        raise PackageError("app.json must be a regular file within the manifest limit")
    try:
        data = _load_json(app_json.read_text(encoding="utf-8"))
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise PackageError("app.json is not valid UTF-8 JSON") from exc
    if not isinstance(data, dict):
        raise PackageError("app.json must contain an object")
    required = {"app_id", "version", "name", "entry", "license"}
    if not required.issubset(data):
        raise PackageError("app.json is missing required metadata")
    if not isinstance(data["app_id"], str) or not APP_ID.fullmatch(data["app_id"]):
        raise PackageError("app_id has invalid syntax")
    if not isinstance(data["version"], str) or not VERSION.fullmatch(data["version"]):
        raise PackageError("version has invalid syntax")
    for key in ("name", "license"):
        if not isinstance(data[key], str) or not data[key].strip() or len(data[key]) > 128:
            raise PackageError(key + " must be a non-empty string of at most 128 characters")
    data["entry"] = _safe_name(data["entry"])
    if "memory_limit_kib" in data and (
            not isinstance(data["memory_limit_kib"], int) or
            isinstance(data["memory_limit_kib"], bool) or
            data["memory_limit_kib"] <= 0):
        raise PackageError("memory_limit_kib must be a positive integer")
    if "minimum_system" in data and not isinstance(data["minimum_system"], str):
        raise PackageError("minimum_system must be a string")
    return data


def _source_files(source):
    files = []
    total = 0
    for path in sorted(source.rglob("*")):
        relative = path.relative_to(source).as_posix()
        if relative == "app.json":
            continue
        _safe_name(relative)
        if relative == MANIFEST_MEMBER:
            raise PackageError("source tree uses the reserved package manifest path")
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        if not stat.S_ISREG(info.st_mode):
            raise PackageError("source tree contains a non-regular file: " + relative)
        total += info.st_size
        if total > MAX_TOTAL_BYTES or len(files) >= MAX_FILES:
            raise PackageError("source tree exceeds package file or size limits")
        files.append((relative, path, info.st_size, info.st_mode))
    if not files:
        raise PackageError("application package contains no payload files")
    return files


def _entry_mode(mode):
    return 0o755 if mode & 0o111 else 0o644


def _zip_info(name, mode):
    info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
    info.compress_type = zipfile.ZIP_STORED
    info.create_system = 3
    info.external_attr = (stat.S_IFREG | mode) << 16
    return info


def _canonical_json(data):
    return (json.dumps(data, sort_keys=True, separators=(",", ":"),
                        ensure_ascii=False) + "\n").encode("utf-8")


def pack(source, output):
    source = Path(source)
    output = Path(output)
    if not source.is_dir():
        raise PackageError("source must be a directory")
    if output.exists() or output.is_symlink():
        raise PackageError("output already exists")
    metadata = _read_app_metadata(source)
    files = _source_files(source)
    by_name = {}
    manifest_files = []
    for name, path, expected_size, mode in files:
        with path.open("rb") as stream:
            size, digest = _sha256_stream(stream)
        if size != expected_size:
            raise PackageError("source changed during package scan: " + name)
        by_name[name] = (path, size, digest, _entry_mode(mode))
        manifest_files.append({"path": name, "size": size, "sha256": digest,
                               "mode": _entry_mode(mode)})
    if metadata["entry"] not in by_name:
        raise PackageError("entry does not name a packaged file")
    if by_name[metadata["entry"]][3] != 0o755:
        raise PackageError("entry file must have an executable source mode")
    manifest = {
        "format": FORMAT,
        "app_id": metadata["app_id"],
        "version": metadata["version"],
        "name": metadata["name"],
        "entry": metadata["entry"],
        "license": metadata["license"],
        "files": manifest_files,
    }
    for optional in ("minimum_system", "memory_limit_kib"):
        if optional in metadata:
            manifest[optional] = metadata[optional]
    manifest_bytes = _canonical_json(manifest)
    if len(manifest_bytes) > MAX_MANIFEST_BYTES:
        raise PackageError("generated manifest exceeds size limit")

    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temporary_name = tempfile.mkstemp(prefix=".lavapp-", dir=output.parent)
    os.close(fd)
    temporary = Path(temporary_name)
    try:
        os.chmod(temporary, 0o644)
        with zipfile.ZipFile(temporary, "w", allowZip64=False) as archive:
            archive.writestr(_zip_info(MANIFEST_MEMBER, 0o644), manifest_bytes)
            for name, (path, expected_size, expected_hash, mode) in by_name.items():
                info = _zip_info(name, mode)
                digest = hashlib.sha256()
                size = 0
                with path.open("rb") as source_stream, archive.open(info, "w") as target:
                    while True:
                        chunk = source_stream.read(CHUNK)
                        if not chunk:
                            break
                        target.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
                if size != expected_size or digest.hexdigest() != expected_hash:
                    raise PackageError("source changed while packaging: " + name)
        verify(temporary)
        os.link(temporary, output)
        temporary.unlink()
    except Exception:
        temporary.unlink(missing_ok=True)
        raise
    return verify(output)


def _member_mode(info):
    mode = (info.external_attr >> 16) & 0xffff
    if stat.S_IFMT(mode) != stat.S_IFREG:
        raise PackageError("archive contains a non-regular member")
    return mode & 0o777


def verify(package):
    package = Path(package)
    try:
        with zipfile.ZipFile(package, "r") as archive:
            infos = archive.infolist()
            if len(infos) < 2 or len(infos) > MAX_FILES + 1:
                raise PackageError("archive member count is outside limits")
            names = []
            total = 0
            for info in infos:
                name = _safe_name(info.filename)
                if name in names:
                    raise PackageError("archive contains duplicate member names")
                names.append(name)
                if info.is_dir():
                    raise PackageError("directory entries are not allowed")
                _member_mode(info)
                if info.compress_type != zipfile.ZIP_STORED:
                    raise PackageError("only stored ZIP members are supported")
                if info.file_size < 0:
                    raise PackageError("archive member has invalid size")
                total += info.file_size
                if total > MAX_TOTAL_BYTES + MAX_MANIFEST_BYTES:
                    raise PackageError("archive expands beyond total size limit")
            if names.count(MANIFEST_MEMBER) != 1:
                raise PackageError("archive must contain exactly one package manifest")
            manifest_info = archive.getinfo(MANIFEST_MEMBER)
            if manifest_info.file_size > MAX_MANIFEST_BYTES:
                raise PackageError("package manifest exceeds size limit")
            try:
                manifest = _load_json(archive.read(manifest_info).decode("utf-8"))
            except (UnicodeDecodeError, json.JSONDecodeError, zipfile.BadZipFile) as exc:
                raise PackageError("package manifest is invalid or corrupt") from exc
            _validate_manifest(manifest)
            declared = {item["path"]: item for item in manifest["files"]}
            actual = set(names) - {MANIFEST_MEMBER}
            if actual != set(declared):
                raise PackageError("archive members do not match the manifest")
            for name, expected in declared.items():
                info = archive.getinfo(name)
                if info.file_size != expected["size"] or _member_mode(info) != expected["mode"]:
                    raise PackageError("member metadata mismatch: " + name)
                with archive.open(info, "r") as stream:
                    size, digest = _sha256_stream(stream)
                if size != expected["size"] or digest != expected["sha256"]:
                    raise PackageError("member checksum mismatch: " + name)
            if manifest["entry"] not in declared:
                raise PackageError("entry does not name a packaged file")
            return {"format": FORMAT, "app_id": manifest["app_id"],
                    "version": manifest["version"], "entry": manifest["entry"],
                    "file_count": len(declared), "payload_bytes": sum(
                        item["size"] for item in declared.values()),
                    "verified": True}
    except (OSError, zipfile.BadZipFile, zipfile.LargeZipFile) as exc:
        raise PackageError("cannot read application package: " + str(exc)) from exc


def _validate_manifest(manifest):
    if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
        raise PackageError("unsupported package manifest format")
    required = ("app_id", "version", "name", "entry", "license", "files")
    if any(key not in manifest for key in required):
        raise PackageError("package manifest is missing required fields")
    if not isinstance(manifest["app_id"], str) or not APP_ID.fullmatch(manifest["app_id"]):
        raise PackageError("invalid manifest app_id")
    if not isinstance(manifest["version"], str) or not VERSION.fullmatch(manifest["version"]):
        raise PackageError("invalid manifest version")
    _safe_name(manifest["entry"])
    if not isinstance(manifest["name"], str) or not manifest["name"]:
        raise PackageError("invalid manifest name")
    if not isinstance(manifest["license"], str) or not manifest["license"]:
        raise PackageError("invalid manifest license")
    files = manifest["files"]
    if not isinstance(files, list) or not files or len(files) > MAX_FILES:
        raise PackageError("manifest file list is outside limits")
    seen = set()
    paths = []
    total = 0
    for item in files:
        if not isinstance(item, dict) or any(key not in item for key in
                                             ("path", "size", "sha256", "mode")):
            raise PackageError("invalid file record")
        name = _safe_name(item["path"])
        if name == MANIFEST_MEMBER or name in seen:
            raise PackageError("manifest has reserved or duplicate file path")
        seen.add(name)
        paths.append(name)
        if (not isinstance(item["size"], int) or isinstance(item["size"], bool) or
                item["size"] < 0):
            raise PackageError("invalid file size")
        if not isinstance(item["sha256"], str) or not re.fullmatch(
                r"[0-9a-f]{64}", item["sha256"]):
            raise PackageError("invalid file digest")
        if item["mode"] not in (0o644, 0o755):
            raise PackageError("unsupported package file mode")
        total += item["size"]
        if total > MAX_TOTAL_BYTES:
            raise PackageError("manifest payload exceeds total size limit")
    if manifest["entry"] not in seen:
        raise PackageError("entry does not name a packaged file")
    if paths != sorted(paths):
        raise PackageError("manifest file records are not sorted")
    if next(item for item in files if item["path"] == manifest["entry"])["mode"] != 0o755:
        raise PackageError("manifest entry is not executable")
    for key in ("name", "license"):
        if len(manifest[key]) > 128:
            raise PackageError("manifest " + key + " exceeds length limit")
    if ("minimum_system" in manifest and
            not isinstance(manifest["minimum_system"], str)):
        raise PackageError("invalid manifest minimum_system")
    if "memory_limit_kib" in manifest and (
            not isinstance(manifest["memory_limit_kib"], int) or
            isinstance(manifest["memory_limit_kib"], bool) or
            manifest["memory_limit_kib"] <= 0):
        raise PackageError("invalid manifest memory_limit_kib")


def _publish_directory_no_replace(source, destination):
    """Atomically publish a completed directory without replacing a path.

    Linux renameat2(RENAME_NOREPLACE) avoids a check-then-replace race where
    an empty destination directory could otherwise be overwritten.
    """
    libc = ctypes.CDLL(None, use_errno=True)
    renameat2 = getattr(libc, "renameat2", None)
    if renameat2 is None:
        raise PackageError("atomic no-replace directory publish is unavailable")
    renameat2.argtypes = (ctypes.c_int, ctypes.c_char_p,
                          ctypes.c_int, ctypes.c_char_p, ctypes.c_uint)
    renameat2.restype = ctypes.c_int
    result = renameat2(-100, os.fsencode(source), -100,
                       os.fsencode(destination), 1)  # AT_FDCWD, RENAME_NOREPLACE
    if result == 0:
        return
    error = ctypes.get_errno()
    if error == errno.EEXIST:
        raise PackageError("extraction destination appeared during publish")
    raise PackageError("cannot publish extracted application: " + os.strerror(error))


def extract(package, destination):
    package = Path(package)
    destination = Path(destination)
    if destination.exists() or destination.is_symlink():
        raise PackageError("extraction destination already exists")
    result = verify(package)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temp = Path(tempfile.mkdtemp(prefix=".lavapp-extract-", dir=destination.parent))
    try:
        with zipfile.ZipFile(package, "r") as archive:
            manifest = _load_json(archive.read(MANIFEST_MEMBER).decode("utf-8"))
            _validate_manifest(manifest)
            names = [info.filename for info in archive.infolist()]
            if (len(names) != len(set(names)) or
                    set(names) != {MANIFEST_MEMBER} |
                    {item["path"] for item in manifest["files"]}):
                raise PackageError("package changed after verification")
            for item in manifest["files"]:
                info = archive.getinfo(item["path"])
                if (info.file_size != item["size"] or
                        _member_mode(info) != item["mode"] or
                        info.compress_type != zipfile.ZIP_STORED):
                    raise PackageError("package member changed after verification")
                path = temp.joinpath(*PurePosixPath(item["path"]).parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                digest = hashlib.sha256()
                size = 0
                with archive.open(item["path"], "r") as source_stream, path.open("xb") as output:
                    while True:
                        chunk = source_stream.read(CHUNK)
                        if not chunk:
                            break
                        output.write(chunk)
                        digest.update(chunk)
                        size += len(chunk)
                if size != item["size"] or digest.hexdigest() != item["sha256"]:
                    raise PackageError("package changed during extraction: " + item["path"])
                path.chmod(item["mode"])
        _publish_directory_no_replace(temp, destination)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    result["extracted_to"] = str(destination)
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    pack_parser = commands.add_parser("pack", help="build a deterministic .lapp")
    pack_parser.add_argument("source", type=Path)
    pack_parser.add_argument("output", type=Path)
    verify_parser = commands.add_parser("verify", help="verify archive and contents")
    verify_parser.add_argument("package", type=Path)
    extract_parser = commands.add_parser("extract", help="extract verified package")
    extract_parser.add_argument("package", type=Path)
    extract_parser.add_argument("destination", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "pack":
            result = pack(args.source, args.output)
        elif args.command == "verify":
            result = verify(args.package)
        else:
            result = extract(args.package, args.destination)
    except (OSError, PackageError, zipfile.BadZipFile) as exc:
        print("lavos_app_package: " + str(exc), file=sys.stderr)
        return 1
    print(json.dumps(result, sort_keys=True, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
