# SPDX-License-Identifier: Apache-2.0
"""Read the supported product identities and packaging constraints from device trees."""
from collections import defaultdict
import json
from pathlib import Path
import re
import stat


def _unique_keys(entries):
    result = {}
    for key, value in entries:
        if key in result:
            raise ValueError(f"Duplicate key {key} in product declaration")
        result[key] = value
    return result


def load_products(root):
    products = {}
    names = set()
    for path in sorted(root.glob("*/*/cloyuri-release.json")):
        device = path.parent.name
        if not re.fullmatch(r"[A-Za-z0-9_]+", device) or device in products:
            raise ValueError(f"Invalid or duplicate device {device}")
        item = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=_unique_keys)
        required = {"products", "fastboot", "pvmfw"}
        optional = {"required_files", "excluded_files"}
        if not isinstance(item, dict) or not required <= item.keys() <= required | optional:
            raise ValueError(f"Invalid device release fields in {path}")
        seen = set()
        for key in sorted(optional):
            files = item.get(key, [])
            if not isinstance(files, list):
                raise ValueError(f"Expected an array for {key} in {path}")
            for name in files:
                if (not isinstance(name, str) or name in seen
                        or not re.fullmatch(r"(?:SYSTEM|SYSTEM_EXT|PRODUCT|VENDOR|ODM)"
                                            r"(?:/[A-Za-z0-9_@.+-]+)+", name)
                        or set(name.split("/")) & {".", ".."}):
                    raise ValueError(f"Invalid or duplicate {key} entry {name!r} in {path}")
                seen.add(name)
        editions = item["products"]
        if (not isinstance(editions, dict) or not editions
                or not set(editions) <= {"gapps", "vanilla"}
                or any(not isinstance(p, str) or not re.fullmatch(r"cloyuri_[A-Za-z0-9_]+", p)
                       for p in editions.values())
                or len(set(editions.values())) != len(editions)
                or names.intersection(editions.values())
                or item["fastboot"] not in ("android", "device")
                or not isinstance(item["pvmfw"], bool)):
            raise ValueError(f"Invalid device release declaration {path}")
        products[device] = item
        names.update(editions.values())
    return products


PRODUCTS = load_products(Path(__file__).resolve().parents[4] / "device")
ANDROID_FASTBOOT = tuple(d for d, item in PRODUCTS.items() if item["fastboot"] == "android")


def product_name(device, edition):
    try:
        return PRODUCTS[device]["products"][edition]
    except KeyError as error:
        raise ValueError("Unsupported device or edition") from error


def installed_permissions(archive, paths):
    """Read image ownership, mode and capabilities once per target-files partition."""
    pending = defaultdict(dict)
    for path in paths:
        part, relative = path.split("/", 1)
        partition = part.lower()
        pending[partition][f"{partition}/{relative}"] = path

    result = {}
    for partition, selected in pending.items():
        prefix = "" if partition == "system" else partition + "_"
        metadata = f"META/{prefix}filesystem_config.txt"
        try:
            lines = archive.read(metadata).decode("utf-8").splitlines()
        except KeyError as error:
            raise ValueError(f"Missing filesystem config {metadata}") from error
        for line in lines:
            fields = line.split()
            if not fields or fields[0] not in selected:
                continue
            path = selected[fields[0]]
            if (path in result or len(fields) < 4
                    or not re.fullmatch(r"[0-9]+", fields[1])
                    or not re.fullmatch(r"[0-9]+", fields[2])
                    or not re.fullmatch(r"0?[0-7]{3}", fields[3])):
                raise ValueError(f"Invalid filesystem config for {path}")
            options = {}
            for field in fields[4:]:
                key, sep, value = field.partition("=")
                if not sep or not key or not value or key in options:
                    raise ValueError(f"Invalid filesystem config for {path}")
                options[key] = value
            caps = options.pop("capabilities", "0x0")
            if not re.fullmatch(r"0x[0-9a-fA-F]+", caps):
                raise ValueError(f"Invalid capabilities for {path}")
            result[path] = (int(fields[1]), int(fields[2]), int(fields[3], 8),
                            int(caps, 16), tuple(sorted(options.items())))
        missing = set(selected.values()) - result.keys()
        if missing:
            raise ValueError(f"Missing filesystem config entries {sorted(missing)}")
    return result


def verify_packaged_files(archive, install_paths=None):
    """Reject leftover application libraries and files outside the product plan.

    Kati's .installable_files lists paths relative to PRODUCT_OUT. It includes
    build-only targets too, so only the archive-to-plan direction is required.
    Do not follow Android's absolute symlinks on the build host.
    """
    partitions = {"SYSTEM", "SYSTEM_EXT", "PRODUCT", "VENDOR", "ODM",
                  "SYSTEM_DLKM", "VENDOR_DLKM", "ODM_DLKM"}
    owners = set()
    libraries = set()
    unexpected = set()
    checked = 0
    for entry in archive.infolist():
        partition, _, relative = entry.filename.partition("/")
        if partition not in partitions or entry.is_dir():
            continue
        if not relative or any(part in ("", ".", "..") for part in relative.split("/")):
            raise ValueError(f"Invalid packaged path {entry.filename}")
        checked += 1
        path = f"{partition.lower()}/{relative}"
        if install_paths is not None and path not in install_paths:
            unexpected.add(path)
        parts = path.split("/")
        if len(parts) < 4 or parts[1] not in ("app", "priv-app"):
            continue
        app = "/".join(parts[:3])
        if (len(parts) == 4 and path.endswith((".apk", ".apk.gz")) and entry.file_size
                and not stat.S_ISLNK(entry.external_attr >> 16)):
            owners.add(app)
        elif len(parts) > 4 and parts[3] == "lib":
            libraries.add(app)
    if libraries - owners:
        raise ValueError(f"Native library directories without APK: {sorted(libraries - owners)}")
    if unexpected:
        raise ValueError(f"Files outside product install plan ({len(unexpected)}): "
                         f"{sorted(unexpected)[:20]}")
    return checked


def verify_board_files(archive, board):
    """Check board requirements in the release, including modules loaded by name."""
    executables = []
    for path in board.get("required_files", []):
        try:
            entry = archive.getinfo(path)
        except KeyError as error:
            raise ValueError(f"Missing board file {path}") from error
        if not entry.file_size or not stat.S_ISREG(entry.external_attr >> 16):
            raise ValueError(f"Invalid board file {path}")
        if "/bin/" in path:
            executables.append(path)
    # Prebuilts can be stored as 0644 in the ZIP but installed as 0755.
    for path, (_, _, mode, _, _) in installed_permissions(archive, executables).items():
        if not mode & 0o111 or mode & 0o022:
            raise ValueError(f"Unsafe executable permissions for {path}")
    excluded = set(board.get("excluded_files", []))
    if excluded:
        found = excluded.intersection(archive.namelist())
        if found:
            raise ValueError(f"Unexpected board files {sorted(found)}")
