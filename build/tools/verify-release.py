#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Check a signed phone target-files archive against independently trusted release certificates."""

import argparse
import hashlib
import io
from pathlib import Path
import re
import shutil
import ssl
import stat
import subprocess
import tempfile
import zipfile

from release_products import (PRODUCTS, installed_permissions, product_name, verify_board_files,
                              verify_packaged_files)


COMMON_APKS = {
    "CloyuriFrameworkOverlay.apk",
    "CloyuriHideNavigationHint.apk",
    "CloyuriNetworkStackOverlay.apk",
    "CloyuriSecurityCenter.apk",
    "CloyuriSettingsOverlay.apk",
    "CloyuriSystemUIOverlay.apk",
    "CloyuriTelecomOverlay.apk",
    "Launcher3QuickStep.apk",
}
GAPPS_APKS = {
    "CloyuriGappsFrameworkOverlay.apk",
    "CloyuriGappsPersistentDataOverlay.apk",
    "CloyuriGappsSettingsOverlay.apk",
    "CloyuriGappsSystemUIOverlay.apk",
    "CloyuriGappsTelephonyOverlay.apk",
    "CloyuriGoogleServicesFramework.apk",
    "CloyuriPhonesky.apk",
    "LatinImeGoogle.apk",
    "SoundPickerPrebuilt_33000242.apk",
    "WebViewGoogle64.apk",
}
SHARED_FILES = {
    "framework.jar", "services.jar", "framework-res.apk", "SystemUI.apk", "Settings.apk",
    "SettingsProvider.apk", "TeleService.apk", "NetworkStack.apk", "DocumentsUI.apk",
    "bootanimation.zip", "GoogleSansClock-Regular.ttf", "GoogleSansFlexClock-Regular.ttf",
    "GoogleSansFlex-Regular.ttf", "com.android.telephonycore.capex",
}
SHARED_GAPPS = {
    "GoogleDialer.apk", "GoogleContacts.apk", "DeskClockGoogle.apk",
    "CloyuriPixelWallpaperPicker.apk", "com.google.android.gmssystem.prodvic.apex",
    "SystemUIClocks-BigNum.apk", "SystemUIClocks-Calligraphy.apk", "SystemUIClocks-Growth.apk",
    "SystemUIClocks-Inflate.apk", "SystemUIClocks-Metro.apk", "SystemUIClocks-NumOverlap.apk",
    "SystemUIClocks-Weather.apk",
}
SYSTEM_KEYS = (
    "ro.build.date.utc", "ro.build.id", "ro.build.version.incremental", "ro.build.version.release",
    "ro.build.version.sdk", "ro.build.version.security_patch", "ro.adb.secure",
    "debug.graphics.game_default_frame_rate.disabled", "persist.backup.ntpServer",
    "persist.sys.fflag.override.settings_bluetooth_hearing_aid",
)
EXTENSION_KEYS = (
    "ro.cloyuri.build", "ro.cloyuri.clo_release", "ro.cloyuri.edition", "ro.cloyuri.statusbar",
    "ro.cloyuri.version",
)


def require(value, message):
    if not value:
        raise ValueError(message)


def properties(archive, name):
    body = archive.read(name).decode("utf-8")
    return dict(line.split("=", 1) for line in body.splitlines()
                if not line.startswith("#") and "=" in line)


def verify_telephony_defaults(archive):
    """Keep the carrier and SIM checks for IMS and the initial data roaming policy."""
    ims = re.compile(r"persist\.dbg\.(?:(?:volte|vt|wfc)_avail_ovr|allow_ims_off)[0-9]*")
    partitions = re.compile(r"(?:SYSTEM|SYSTEM_EXT|PRODUCT|VENDOR|ODM)/(?:etc/)?"
                            r"(?:build\.prop|default\.prop|prop\.default)")
    roaming = "ro.com.android.dataroaming"
    product = {}
    for name in archive.namelist():
        if not partitions.fullmatch(name):
            continue
        for line in archive.read(name).decode("utf-8").splitlines():
            key, sep, value = line.partition("=")
            if not sep:
                continue
            key, value = key.strip(), value.strip()
            require(not ims.fullmatch(key), f"Unexpected IMS debug override {key} in {name}")
            if key == roaming:
                require(value == "false", f"Forced data roaming in {name}")
                if name == "PRODUCT/etc/build.prop":
                    require(key not in product, f"Duplicate {key} in {name}")
                    product[key] = value
    require(roaming in product, f"Missing product default for {roaming}")
    return product


def certificate_digest(pem):
    return hashlib.sha256(ssl.PEM_cert_to_DER_cert(pem.decode("ascii"))).hexdigest()


def verify_identity(system, extension, device, edition):
    product = product_name(device, edition)
    expected = {
        "ro.build.tags": "release-keys",
        "ro.build.type": "user",
        "ro.product.system.name": product,
        "ro.product.system.device": device,
        "ro.debuggable": "0",
        "ro.secure": "1",
    }
    for key, value in expected.items():
        require(system.get(key) == value, f"Unexpected {key}")
    require(extension.get("ro.cloyuri.edition", "").lower() == edition, "Wrong edition")
    number = system["ro.build.version.incremental"]
    require(re.fullmatch("[0-9]{1,64}", number), "Expected a numeric incremental version")
    fingerprint = system["ro.system.build.fingerprint"]
    pattern = rf"[^/]+/{re.escape(product)}/{device}:17/[^/]+/{number}:user/release-keys"
    require(re.fullmatch(pattern, fingerprint), "Wrong build fingerprint")
    return fingerprint


def verify_contents(names, edition):
    test_only = {"ChannelSoundingTestApp.apk", "com.android.bluetooth.channelsoundingtestapp.xml"}
    partitions = ("SYSTEM/", "SYSTEM_EXT/", "PRODUCT/", "VENDOR/", "ODM/")
    found = sorted(name for name in names if name.startswith(partitions)
                   and name.rsplit("/", 1)[-1] in test_only)
    require(not found, f"Bluetooth test components in release: {found}")
    apks = {Path(name).name for name in names if name.startswith(
        ("SYSTEM/", "SYSTEM_EXT/", "PRODUCT/")) and name.endswith(".apk")}
    require("Browser2.apk" not in apks, "WebView Browser Tester present")
    require(COMMON_APKS <= apks, f"Missing common components {sorted(COMMON_APKS - apks)}")
    if edition == "gapps":
        require(GAPPS_APKS <= apks, f"Missing GApps components {sorted(GAPPS_APKS - apks)}")
        require(apks.isdisjoint({"webview.apk", "LatinIME.apk", "SoundPicker.apk"}),
                "Duplicate platform packages in GApps build")
    else:
        require(GAPPS_APKS.isdisjoint(apks), "Google APK in Vanilla build")
        require({"webview.apk", "LatinIME.apk"} <= apks, "Missing platform WebView or keyboard")
    require("SYSTEM/bin/update_engine" in names, "Missing A/B updater")
    require("SYSTEM_EXT/priv-app/SystemUI/SystemUI.apk" in names, "Missing SystemUI")


def verify_apk(archive, name, signer, expected):
    with tempfile.TemporaryDirectory(prefix="cloyuri-verify-") as directory:
        apk = Path(directory) / Path(name).name
        with archive.open(name) as src, apk.open("xb") as dest:
            shutil.copyfileobj(src, dest)
        text = subprocess.check_output([signer, "verify", "--print-certs", apk], text=True)
        found = re.findall(r"^(?:Signer #\d+|V3\.0 Signer:) certificate SHA-256 digest: ([a-f0-9]+)$",
                           text, re.MULTILINE)
        require(found == [expected], f"Unexpected APK signature in {name}")


def shared_receipt(archive, system, extension, edition):
    """Compare uncompressed contents, paths, ZIP modes and final image permissions."""
    required = COMMON_APKS | SHARED_FILES
    if edition == "gapps":
        required |= GAPPS_APKS | SHARED_GAPPS
    else:
        required |= {"webview.apk", "LatinIME.apk"}
    files = {}
    for info in archive.infolist():
        path = info.filename
        if not path.startswith(("PRODUCT/", "SYSTEM/", "SYSTEM_EXT/")) or info.is_dir():
            continue
        name = Path(path).name
        if name not in required:
            continue
        require(name not in files, f"Multiple copies of {name}")
        require(".." not in Path(path).parts and info.file_size > 0, f"Invalid component {path}")
        require(stat.S_ISREG(info.external_attr >> 16), f"Expected regular file {path}")
        digest = hashlib.sha256()
        with archive.open(info) as source:
            for block in iter(lambda: source.read(1024 * 1024), b""):
                digest.update(block)
        files[name] = (path, info.external_attr >> 16, digest.hexdigest())
    missing = required - files.keys()
    require(not missing, f"Missing shared files {sorted(missing)}")
    values = verify_telephony_defaults(archive)
    for props, keys in ((system, SYSTEM_KEYS), (extension, EXTENSION_KEYS)):
        for key in keys:
            require(props.get(key), f"Missing shared property {key}")
            values[key] = props[key]
    require(values["ro.adb.secure"] == "1", "Expected authenticated ADB")
    require(values["ro.cloyuri.build"] == values["ro.build.version.incremental"],
            "ROM and Android build numbers differ")
    permissions = installed_permissions(archive, (entry[0] for entry in files.values()))
    for path, (_, _, mode, capabilities, _) in permissions.items():
        require(not (mode & 0o022) and not capabilities, f"Unsafe shared file {path}")
    return {"files": files, "properties": values, "permissions": permissions}


def compare_shared(reference, candidate, device):
    differences = []
    for section in ("properties", "files", "permissions"):
        left, right = reference[section], candidate[section]
        differences.extend(key for key in sorted(left.keys() | right.keys())
                           if left.get(key) != right.get(key))
    require(not differences, f"{device} differs in {', '.join(differences)}")


def verify_archive(path, expected, args, platform, ota):
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        require(len(names) == len(archive.filelist), "Duplicate archive entries")
        require(not archive.testzip(), "Target-files CRC error")
        system = properties(archive, "SYSTEM/build.prop")
        extension = properties(archive, "SYSTEM_EXT/etc/build.prop")
        device = expected or system.get("ro.product.system.device")
        require(device in PRODUCTS, f"Unknown release device {device!r}")
        identity = verify_identity(system, extension, device, args.edition)
        verify_contents(names, args.edition)
        install_paths = None
        if expected and args.install_list:
            install_paths = set(args.install_list.read_text().split())
            require(install_paths, "Empty product install plan")
        verify_packaged_files(archive, install_paths)
        verify_board_files(archive, PRODUCTS[device])
        with zipfile.ZipFile(io.BytesIO(archive.read("SYSTEM/etc/security/otacerts.zip"))) as certs:
            trusted = {certificate_digest(certs.read(name)) for name in certs.namelist()}
            require(trusted == {ota}, "OTA trust store does not match the supplied certificate")
        for name in ["SYSTEM/framework/framework-res.apk",
                     "SYSTEM_EXT/priv-app/SystemUI/SystemUI.apk"]:
            verify_apk(archive, name, args.apksigner, platform)
        misc = properties(archive, "META/misc_info.txt")
        require(misc.get("avb_enable") == "true", "Expected AVB metadata")
        require(not re.search(r"(?:^|\s)--flags(?:=|\s+)(?!0(?:\s|$))",
                              misc.get("avb_vbmeta_args", "")), "Unexpected vbmeta flags")
        receipt = None
        if args.compare_with:
            receipt = shared_receipt(archive, system, extension, args.edition)
        else:
            verify_telephony_defaults(archive)
    print("Verified release identity, contents, framework and SystemUI signatures, OTA trust", identity)
    return device, receipt


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--target-files", type=Path, required=True)
    parser.add_argument("--compare-with", type=Path, action="append", default=[], metavar="ZIP",
                        help="Also verify and compare another device's signed target-files (repeatable)")
    parser.add_argument("--device", choices=tuple(PRODUCTS), required=True)
    parser.add_argument("--edition", choices=["vanilla", "gapps"], required=True)
    parser.add_argument("--ota-cert", type=Path, required=True)
    parser.add_argument("--platform-cert", type=Path, required=True)
    parser.add_argument("--install-list", type=Path,
                        help="Check the primary target-files against its .installable_files")
    parser.add_argument("--apksigner", default="apksigner")
    args = parser.parse_args()
    ota = certificate_digest(args.ota_cert.read_bytes())
    platform = certificate_digest(args.platform_cert.read_bytes())
    require(ota != platform, "Expected distinct platform and OTA signing identities")
    seen = set()
    reference = None
    for path in [args.target_files, *args.compare_with]:
        expected = args.device if not seen else None
        device, receipt = verify_archive(path, expected, args, platform, ota)
        require(device not in seen, f"Duplicate release for {device}")
        seen.add(device)
        if reference is None:
            reference = receipt
        else:
            compare_shared(reference, receipt, device)
    if args.compare_with:
        print(f"Matched {len(reference['files'])} common files and "
              f"{len(reference['properties'])} properties across {len(seen)} signed releases")


if __name__ == "__main__":
    main()
