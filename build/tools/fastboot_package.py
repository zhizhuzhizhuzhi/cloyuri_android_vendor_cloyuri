#!/usr/bin/env python3
"""Publish a checked, no-wipe Fastboot archive from the Android updatepackage."""
import argparse
import hashlib
from pathlib import Path, PurePosixPath
import re
import shutil
import tempfile
from zipfile import ZIP_STORED, ZipFile

DATA_IMAGE = re.compile(r"(?:userdata|metadata)(?:_[ab])?(?:\.img)?", re.IGNORECASE)

from release_products import ANDROID_FASTBOOT, PRODUCTS


def safe_flash_plan(text):
    """Keep explicit flash steps and drop conditional data wipes from AOSP plans."""
    lines = []
    for line in text.splitlines():
        words = line.split()
        if not words or words[0].startswith("#"):
            lines.append(line)
            continue
        if words[0] == "if-wipe":
            continue
        if words[0] == "flash":
            args = words[1:]
            if args and args[0] == "--apply-vbmeta":
                args = args[1:]
            if (len(args) not in (1, 2)
                    or not all(re.fullmatch(r"[a-zA-Z0-9_][a-zA-Z0-9_.-]*", arg) for arg in args)
                    or any(DATA_IMAGE.fullmatch(arg) for arg in args)):
                raise ValueError(f"Unexpected flash step in fastboot-info.txt: {line}")
        elif words not in (["version", "1"], ["reboot", "fastboot"], ["update-super"]):
            raise ValueError(f"Unsupported command in fastboot-info.txt: {line}")
        lines.append(line)
    return "\n".join(lines) + "\n"


ANDROID_PARTITIONS = frozenset({
    "boot", "init_boot", "vendor_boot", "dtbo", "recovery", "vbmeta", "vbmeta_system",
    "system", "system_dlkm", "system_ext", "product", "vendor", "vendor_dlkm", "odm",
})


def check_plan(archive, device):
    if "fastboot-info.txt" not in archive.namelist():
        raise ValueError("Missing explicit Fastboot plan")
    plan = safe_flash_plan(archive.read("fastboot-info.txt").decode("utf-8"))
    seen = set()
    keep = {"android-info.txt", "fastboot-info.txt"}
    if device not in ANDROID_FASTBOOT:
        raise ValueError("Use the corresponding device-specific packager")
    allowed = ANDROID_PARTITIONS | ({"pvmfw"} if PRODUCTS[device]["pvmfw"] else set())
    for line in plan.splitlines():
        step = line.split()
        if step == ["update-super"]:
            if ("super_empty.img" not in archive.namelist()
                    or archive.getinfo("super_empty.img").file_size == 0):
                raise ValueError("Missing super partition metadata")
            keep.add("super_empty.img")
        if not step or step[0] != "flash":
            continue
        args = [arg for arg in step[1:] if arg != "--apply-vbmeta"]
        partition = args[0]
        image = args[-1] if len(args) == 2 else partition + ".img"
        if (partition not in allowed or image != partition + ".img"
                or ("--apply-vbmeta" in step and partition != "vbmeta")):
            raise ValueError("Invalid Android flash target " + partition)
        if (partition in seen or image not in archive.namelist()
                or archive.getinfo(image).file_size == 0):
            raise ValueError(f"Duplicate flash step or missing image for {partition}")
        seen.add(partition)
        keep.add(image)
    if not seen:
        raise ValueError("No partitions to flash")
    return plan, keep


def verify_product(requirements, device):
    """The shared packager accepts only the declared device's exact product ID."""
    # Fastboot treats board and product as aliases. A platform name shared by
    # unrelated phones, or a wildcard, cannot identify the intended product.
    # Devices with additional identifiers must validate them in their own packager.
    text = requirements.replace('\r\n', '\n')
    if re.search(r'[^\t\n\x20-\x7e]', text):
        raise ValueError('Invalid android-info.txt encoding')
    selectors = []
    for line in text.split('\n'):
        line = line.strip()
        if re.match(r'^(?:require\s+)?(?:board|product)\s*=', line):
            match = re.fullmatch(r'require\s+(?:board|product)\s*=\s*([A-Za-z0-9_]+)', line)
            if not match:
                raise ValueError('Expected one exact Fastboot product requirement')
            selectors.append(match[1])
    if selectors != [device]:
        raise ValueError(f'Archive does not uniquely target {device}')


def package(source, output, device):
    with tempfile.TemporaryDirectory(prefix='.cloyuri-fastboot-', dir=output.parent) as work:
        temporary = Path(work) / output.name
        with ZipFile(source) as original, ZipFile(temporary, 'w', ZIP_STORED) as result:
            entries = original.namelist()
            if len(set(entries)) != len(entries):
                raise ValueError('Duplicate archive paths')
            plan, keep = check_plan(original, device)
            verify_product(original.read('android-info.txt').decode('utf-8'), device)
            for name in entries:
                path = PurePosixPath(name)
                if (path.is_absolute() or '..' in path.parts or '\\' in name
                        or str(path) != name.removesuffix('/')):
                    raise ValueError(f'Unexpected archive entry: {name}')
                # img_from_target_files also exports firmware in AB_OTA_PARTITIONS.
                # Keep the exact files the reviewed Android flash plan will use.
                if name not in keep:
                    continue
                if name == 'fastboot-info.txt':
                    result.writestr(name, plan)
                else:
                    zip64 = original.getinfo(name).file_size >= (1 << 31) - 1
                    with original.open(name) as src, result.open(
                            name, 'w', force_zip64=zip64) as dst:
                        shutil.copyfileobj(src, dst, length=8 * 1024 * 1024)
        with ZipFile(temporary) as result:
            if result.testzip() is not None:
                raise ValueError('Fastboot ZIP failed CRC verification')
        with temporary.open('rb') as package_file:
            digest = hashlib.file_digest(package_file, 'sha256').hexdigest()
        temporary.replace(output)
        output.with_suffix('.zip.sha256').write_text(f'{digest}  {output.name}\n')
    print(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--output', required=True, type=Path)
    parser.add_argument('--device', required=True)
    args = parser.parse_args()
    package(args.source, args.output, args.device)


if __name__ == '__main__':
    main()
