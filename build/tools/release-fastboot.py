#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Sign Android user target-files and publish a verified, non-wiping Fastboot ZIP."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from zipfile import ZipFile

from apex_signing import apex_plan, check_signed_apex
from avb_inputs import verification_images
from fastboot_package import DATA_IMAGE, package as package_fastboot

from release_products import ANDROID_FASTBOOT


def verify_device(archive, path, device):
    info = archive.read(path).decode()
    matches = re.findall(r"^\s*require\s+(?:board|product)\s*=\s*(\S+)", info, re.M)
    if not any(device in value.split("|") for value in matches):
        raise ValueError("Target device does not match android-info requirements")


def toolchain(host, java):
    for tool in ("sign_target_files_apks", "img_from_target_files", "avbtool", "apksigner"):
        if not os.access(host / tool, os.X_OK):
            raise ValueError("Missing executable " + tool)
    if not os.access(java / "bin/java", os.X_OK):
        raise ValueError("Invalid Java home")
    env = os.environ.copy()
    env["JAVA_HOME"] = str(java)
    env["PATH"] = os.pathsep.join([str(host), str(java / "bin"), env.get("PATH", "")])
    return env


def signing_config(file):
    config = json.loads(file.read_text())
    args = config["signing_args"]
    if not isinstance(args, list) or not all(isinstance(value, str) for value in args):
        raise ValueError("Provide an explicit list of sign_target_files_apks arguments")
    if not any(value in args for value in ["-d", "--default_key_mappings", "-k", "--key_mapping"]):
        raise ValueError("Explicit signing key mappings are required")
    keys = {}
    for name in ("avb_verification_key", "ota_certificate", "platform_certificate"):
        if not config.get(name):
            raise ValueError("Missing public verification input " + name)
        keys[name] = Path(config[name]).resolve(strict=True)
        if not keys[name].is_file():
            raise ValueError("Expected a file for " + name)
    return args, keys


def verify_images(package, images, device):
    with ZipFile(package) as archive:
        verify_device(archive, "android-info.txt", device)
        for name in archive.namelist():
            if DATA_IMAGE.fullmatch(Path(name).name):
                raise ValueError("Unexpected data image")
            if not name.endswith(".img"):
                continue
            reference = images / name
            if reference.parent != images or not reference.is_file():
                raise ValueError("Unverified image in output")
            with archive.open(name) as dest, reference.open("rb") as source:
                if hashlib.file_digest(dest, "sha256").digest() != hashlib.file_digest(
                        source, "sha256").digest():
                    raise ValueError("Output image mismatch " + name)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("target-files", "host-tools", "java-home", "signing-config", "output-dir"):
        parser.add_argument("--" + name, required=True, type=Path)
    parser.add_argument("--device", required=True, choices=ANDROID_FASTBOOT)
    parser.add_argument("--name", required=True, help="Output stem")
    parser.add_argument("--threads", type=int, required=True)
    parser.add_argument("--check-only", action="store_true")
    args = parser.parse_args()
    if not re.fullmatch("[A-Za-z0-9_][A-Za-z0-9_.-]*", args.name) or args.threads < 1:
        parser.error("Invalid output stem or thread count")
    signing_args, keys = signing_config(args.signing_config)
    host = args.host_tools.resolve()
    env = toolchain(host, args.java_home.resolve())
    with ZipFile(args.target_files) as archive:
        if len(archive.namelist()) != len(set(archive.namelist())) or archive.testzip():
            raise ValueError("Duplicate entries or corrupt target-files")
        verify_device(archive, "OTA/android-info.txt", args.device)
        expected_apex = apex_plan(archive, signing_args)
        system = archive.read("SYSTEM/build.prop").decode().splitlines()
        extension = archive.read("SYSTEM_EXT/etc/build.prop").decode().splitlines()
        if "ro.build.type=user" not in system:
            raise ValueError("Expected a user build")
        edition, = [line.split("=", 1)[1].lower() for line in extension
                    if line.startswith("ro.cloyuri.edition=")]
        if edition not in ("gapps", "vanilla"):
            raise ValueError("Unknown product edition")
    for suffix in ("-target_files.zip", ".zip", ".zip.sha256", "-verification.json"):
        if os.path.lexists(args.output_dir / (args.name + suffix)):
            parser.error("Refusing to overwrite existing release output")
    if args.check_only:
        print("Checked inputs and tools only. Signing and AVB checks have not run.")
        return

    def run(*command):
        subprocess.run([str(x) for x in command], env=env, check=True)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".release-", dir=args.output_dir) as work:
        tmp = Path(work)
        signed = tmp / (args.name + "-target_files.zip")
        package = tmp / (args.name + ".zip")
        run(host / "sign_target_files_apks", "--path", host.parent, "--threads", args.threads,
            "-o", *signing_args, args.target_files.resolve(), signed)
        run(sys.executable, Path(__file__).with_name("verify-release.py"), "--target-files", signed,
            "--device", args.device, "--edition", edition, "--ota-cert", keys["ota_certificate"],
            "--platform-cert", keys["platform_certificate"], "--apksigner", host / "apksigner")
        images = tmp / "images"
        images.mkdir()
        with ZipFile(signed) as archive:
            verify_device(archive, "OTA/android-info.txt", args.device)
            check_signed_apex(archive, expected_apex, host, env, tmp)
            for name in archive.namelist():
                if re.fullmatch(r"IMAGES/[a-zA-Z0-9_-]+\.img", name):
                    with archive.open(name) as src, (images / Path(name).name).open("xb") as dst:
                        shutil.copyfileobj(src, dst, 8 * 1024**2)
            with verification_images(archive, images, tmp) as inputs:
                run(host / "avbtool", "verify_image", "--image", inputs / "vbmeta.img",
                    "--key", keys["avb_verification_key"], "--follow_chain_partitions")
        source = tmp / "unsigned-archive.zip"
        run(host / "img_from_target_files", "--path", host.parent, "--exclude",
            "IMAGES/userdata.img:userdata.img", "--exclude", "IMAGES/metadata.img:metadata.img", signed, source)
        package_fastboot(source, package, args.device)
        verify_images(package, images, args.device)
        with package.open("rb") as file:
            digest = hashlib.file_digest(file, "sha256").hexdigest()
        record = tmp / (args.name + "-verification.json")
        record.write_text(json.dumps(dict(device=args.device, edition=edition, sha256=digest,
                                          avb_verified=True, apex_checked=len(expected_apex),
                                          flash_tested=False), indent=2) + "\n")
        for file in (signed, package.with_suffix(".zip.sha256"), record, package):
            # Link from the temporary directory on the same filesystem. A collision
            # with a concurrent publisher leaves the existing archive untouched.
            os.link(file, args.output_dir / file.name)
    print("Signed and verified the release archive. No device was flashed.")


if __name__ == "__main__":
    main()
