#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Create or update a Cloyuri HTTPS index from an independently verified A/B ZIP."""
import argparse
import base64
import contextlib
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import tempfile
from urllib.parse import urlsplit
import zipfile

from release_products import PRODUCTS, product_name


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(stream):
    result = hashlib.sha256()
    while chunk := stream.read(1024 * 1024):
        result.update(chunk)
    return result


def parse_pairs(file, name):
    entry = file.getinfo(name)
    require(0 < entry.file_size <= 131072, "Invalid OTA metadata size")
    data = {}
    for line in file.read(entry).decode("utf-8").splitlines():
        if not line:
            continue
        key, sep, value = line.partition("=")
        require(sep and key and key not in data, "Invalid OTA metadata")
        data[key] = value
    return data


def https_url(url):
    parsed = urlsplit(url)
    require(parsed.scheme == "https" and parsed.hostname and parsed.username is None
            and not parsed.fragment and parsed.port != 0 and len(url) <= 4096
            and not re.search(r'[\s\\#]', url), "Expected a public HTTPS package URL")


def release_metadata(meta, device, edition, variant):
    require(meta.get("ota-type") == "AB" and meta.get("pre-device") == device,
            "Wrong device or OTA type")
    require(not {"ota-wipe", "ota-downgrade", "spl-downgrade"}.intersection(meta),
            "Wipe and downgrade packages cannot be catalogued")
    product = product_name(device, edition)
    target, version = meta["post-build"], meta["post-build-incremental"]
    pattern = (r"[^/\s]+/" + re.escape(product + "/" + device) +
               r":[^/\s]+/[^/\s]+/([A-Za-z0-9._-]{1,64}):" + variant + r"/release-keys")
    match = re.fullmatch(pattern, target)
    require(match and match[1] == version and len(target) <= 512,
            "Wrong product, edition, variant, version or signing tags")
    before = meta.get("pre-build", "*")
    if before != "*":
        source = re.fullmatch(pattern, before)
        require(source and source[1] == meta.get("pre-build-incremental") and len(before) <= 512,
                "Incompatible source fingerprint")
        require(before != target and source[1] != version, "Ambiguous incremental version")
    else:
        require("pre-build" not in meta and "pre-build-incremental" not in meta,
                "Inconsistent source build")
    require(re.fullmatch("[0-9]{1,19}", meta["post-timestamp"]), "Invalid timestamp")
    timestamp = int(meta["post-timestamp"])
    require(0 < timestamp < 2**63, "Invalid timestamp")
    return {"from": before, "fingerprint": target, "timestamp": timestamp, "version": version}


def verify_zip(package, certificate, checker, device, edition, variant, url, notes):
    https_url(url)
    require(len(notes.encode("utf-16-le")) <= 4096, "Release notes too long")
    require(certificate.is_file(), "Supply the public OTA certificate from a trusted source")
    original = package.stat()
    require(0 < original.st_size <= 16 * 1024**3, "Invalid package size")
    subprocess.run([checker, certificate, package], check=True)
    with zipfile.ZipFile(package) as file:
        require(len(file.infolist()) == len(set(file.namelist())) <= 4096, "Duplicate ZIP entries")
        metadata = parse_pairs(file, "META-INF/com/android/metadata")
        props = parse_pairs(file, "payload_properties.txt")
        row = release_metadata(metadata, device, edition, variant)
        payload = file.getinfo("payload.bin")
        require(payload.compress_type == zipfile.ZIP_STORED and payload.file_size >= 24
                and str(payload.file_size) == props.get("FILE_SIZE"), "Invalid A/B payload")
        require(props.get("POWERWASH", "0") == "0", "Unexpected wipe request")
        with file.open(payload) as stream:
            require(stream.read(4) == b"CrAU", "Bad A/B payload magic")
        with file.open(payload) as stream:
            actual = base64.b64encode(digest(stream).digest()).decode("ascii")
        require(actual == props.get("FILE_HASH"), "Payload digest mismatch")
    with package.open("rb") as stream:
        sha = digest(stream).hexdigest()
    final = package.stat()
    require((original.st_ino, original.st_size, original.st_mtime_ns, original.st_ctime_ns) ==
            (final.st_ino, final.st_size, final.st_mtime_ns, final.st_ctime_ns),
            "Package changed during validation")
    return dict(row, notes=notes, url=url, size=final.st_size, sha256=sha)


@contextlib.contextmanager
def locked_directory(folder):
    fd = os.open(folder, os.O_DIRECTORY | os.O_RDONLY)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX)
        yield fd
    finally:
        os.close(fd)


def publish(root, device, edition, variant, row):
    require(device in PRODUCTS and edition in PRODUCTS[device]["products"]
            and variant in {"user", "userdebug"}, "Unsupported update channel")
    empty = dict(schema=1, device=device, edition=edition, variant=variant, updates=[])
    dest = root.resolve() / "v1" / device / edition / (variant + ".json")
    require(dest.resolve() == dest and not dest.is_symlink(), "Unexpected link in update path")
    dest.parent.mkdir(exist_ok=True, parents=True, mode=0o755)
    with locked_directory(dest.parent) as folder:
        data = empty
        if dest.exists():
            require(dest.stat().st_size <= 131072, "Oversized index")
            data = json.loads(dest.read_text(encoding="utf-8"))
            require(isinstance(data, dict) and type(data.get("schema")) is int
                    and dict(data, updates=[]) == empty and isinstance(data.get("updates"), list),
                    "Existing channel identity mismatch")
            if row is None or row in data["updates"]:
                return dest
        if row is not None:
            updates = data["updates"]
            for old in updates:
                require((old["fingerprint"], old["from"]) != (row["fingerprint"], row["from"]),
                        "Refusing to replace an existing build")
                if old["timestamp"] == row["timestamp"] or old["version"] == row["version"]:
                    require(old["fingerprint"] == row["fingerprint"]
                            and old["timestamp"] == row["timestamp"], "Conflicting release")
            updates.append(row)
            updates.sort(key=lambda item: (-item["timestamp"], item["size"]))
        body = (json.dumps(data, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
        require(len(body) <= 131072 and len(data["updates"]) <= 64, "Index requires pruning")
        with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
            temp = Path(out.name)
            try:
                out.write(body)
                out.flush()
                os.fchmod(out.fileno(), 0o644)
                os.fsync(out.fileno())
                os.replace(temp, dest)
                os.fsync(folder)
            finally:
                temp.unlink(missing_ok=True)
    return dest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--device", choices=tuple(PRODUCTS), required=True)
    parser.add_argument("--edition", choices=["gapps", "vanilla"], required=True)
    parser.add_argument("--variant", choices=["user", "userdebug"], default="user")
    parser.add_argument("--package", type=Path)
    parser.add_argument("--trusted-cert", type=Path)
    parser.add_argument("--checker", default="check_ota_package_signature")
    parser.add_argument("--url")
    parser.add_argument("--notes", default="")
    args = parser.parse_args()
    row = None
    if args.package or args.url or args.trusted_cert:
        if not (args.package and args.url and args.trusted_cert):
            parser.error("--package, --url and --trusted-cert must be used together")
        row = verify_zip(args.package, args.trusted_cert, args.checker, args.device, args.edition,
                         args.variant, args.url, args.notes)
    print(publish(args.root, args.device, args.edition, args.variant, row))


if __name__ == "__main__":
    main()
