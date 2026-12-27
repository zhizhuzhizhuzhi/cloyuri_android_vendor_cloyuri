#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
"""Exercise the release archive policy without handling private keys or device data."""
from pathlib import Path
import io
import runpy
import tempfile
import unittest
from zipfile import ZipFile

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))


tools = Path(__file__).resolve().parent.parent / "tools"
policy = runpy.run_path(tools / "verify-release.py")
apex = runpy.run_path(tools / "apex_signing.py")
overrides = apex["key_overrides"]
apex_plan = apex["apex_plan"]
verify_apex = apex["check_signed_apex"]
identity = policy["verify_identity"]
contents = policy["verify_contents"]


class TestRelease(unittest.TestCase):
    def setUp(self):
        self.paths = {"SYSTEM/bin/update_engine", "SYSTEM_EXT/priv-app/SystemUI/SystemUI.apk"}
        self.paths.update("PRODUCT/" + f + ".apk" for f in (
            "CloyuriFrameworkOverlay", "CloyuriSettingsOverlay", "CloyuriSystemUIOverlay",
            "CloyuriNetworkStackOverlay", "CloyuriTelecomOverlay",
            "CloyuriHideNavigationHint", "CloyuriSecurityCenter", "Launcher3QuickStep"))
        self.aosp = {"PRODUCT/app/webview/webview.apk", "PRODUCT/app/LatinIME/LatinIME.apk"}
        self.gapps = {"PRODUCT/" + f + ".apk" for f in [
            "CloyuriPhonesky", "CloyuriGoogleServicesFramework", "WebViewGoogle64",
            "LatinImeGoogle", "SoundPickerPrebuilt_33000242", "CloyuriGappsFrameworkOverlay",
            "CloyuriGappsPersistentDataOverlay",
            "CloyuriGappsSettingsOverlay", "CloyuriGappsTelephonyOverlay", "CloyuriGappsSystemUIOverlay"]}
        self.product = dict(zip(["ro.product.system.name", "ro.product.system.device",
                                 "ro.build.version.incremental", "ro.build.tags", "ro.build.type",
                                 "ro.debuggable", "ro.secure", "ro.system.build.fingerprint"],
                                ["cloyuri_fuxi", "fuxi", "100", "release-keys", "user", "0", "1",
                                 "Xiaomi/cloyuri_fuxi/fuxi:17/ID/100:user/release-keys"]))
        self.extension = {"ro.cloyuri.edition": "Vanilla"}

    def test_block_unexpected_identity(self):
        identity(self.product, self.extension, "fuxi", "vanilla")
        for key in self.product:
            with self.subTest(key=key), self.assertRaises(ValueError):
                identity(dict(self.product, **{key: "wrong"}), self.extension, "fuxi", "vanilla")

    def test_block_wrong_channel(self):
        for device, edition in [("pudding", "vanilla"), ("fuxi", "gapps"), ("HNAAP", "vanilla")]:
            with self.assertRaises(ValueError):
                identity(self.product, self.extension, device, edition)

    def test_ims_availability_uses_device_and_carrier_policy(self):
        def check(path, text):
            data = io.BytesIO()
            with ZipFile(data, "w") as archive:
                if path != "PRODUCT/etc/build.prop":
                    archive.writestr("PRODUCT/etc/build.prop", "ro.com.android.dataroaming=false")
                archive.writestr(path, text)
            with ZipFile(data) as archive:
                policy["verify_telephony_defaults"](archive)

        check("SYSTEM/build.prop", "# persist.dbg.vt_avail_ovr=1\nro.telephony.sim_slots.count=2")
        for path in ("SYSTEM/build.prop", "SYSTEM_EXT/etc/build.prop", "VENDOR/default.prop",
                     "PRODUCT/etc/build.prop", "ODM/etc/prop.default"):
            for key in ("volte_avail_ovr", "vt_avail_ovr1", "wfc_avail_ovr0", "allow_ims_off"):
                with self.subTest(path=path, key=key), self.assertRaisesRegex(ValueError, key):
                    check(path, f"  persist.dbg.{key} = 1\npersist.dbg.{key}=0")

    def test_data_roaming_not_forced(self):
        key = "ro.com.android.dataroaming"
        default = key + "=false"
        for product, vendor in (("", default), (default, key + "=true"),
                                (key + "=true", ""), (default + "\n" + default, "")):
            data = io.BytesIO()
            with ZipFile(data, "w") as archive:
                archive.writestr("PRODUCT/etc/build.prop", product)
                archive.writestr("VENDOR/build.prop", vendor)
            with self.subTest(product=product, vendor=vendor), ZipFile(data) as archive:
                with self.assertRaises(ValueError):
                    policy["verify_telephony_defaults"](archive)

    def test_reject_bluetooth_test_payloads_and_orphan_permissions(self):
        for part in ("SYSTEM", "SYSTEM_EXT", "PRODUCT", "VENDOR", "ODM"):
            for path in ("priv-app/ChannelSoundingTestApp/ChannelSoundingTestApp.apk",
                         "etc/permissions/com.android.bluetooth.channelsoundingtestapp.xml"):
                for edition, apps in (("vanilla", self.aosp), ("gapps", self.gapps)):
                    item = f"{part}/{path}"
                    with self.subTest(edition=edition, path=item), self.assertRaisesRegex(
                            ValueError, "Bluetooth test components"):
                        contents(self.paths | apps | {item}, edition)

    def test_allow_production_bluetooth_components(self):
        contents(self.paths | self.gapps | {
            "SYSTEM/apex/com.android.bt.capex",
            "VENDOR/etc/permissions/android.hardware.bluetooth.xml",
            "VENDOR/etc/permissions/android.hardware.bluetooth_le.xml",
        }, "gapps")

    def test_edition_isolation(self):
        contents(self.paths | self.gapps, "gapps")
        contents(self.paths | self.aosp, "vanilla")
        for edition, required, other in [
                ("vanilla", self.aosp, self.gapps), ("gapps", self.gapps, self.aosp)]:
            for path in required | self.paths:
                with self.subTest(path=path), self.assertRaises(ValueError):
                    contents((self.paths | required) - {path}, edition)
            for path in other | {"PRODUCT/app/Browser2/Browser2.apk"}:
                with self.subTest(path=path), self.assertRaises(ValueError):
                    contents(self.paths | required | {path}, edition)


class SharedReleaseTest(unittest.TestCase):
    def build(self, *, edition="gapps", missing=None, extra=None, moved=None,
              changed=None, mode=None, system=None, extension=None, hardware=b"hal",
              installed="0 0 644 capabilities=0x0", link=None):
        sysprops = dict.fromkeys(policy["SYSTEM_KEYS"], "1")
        extprops = dict.fromkeys(policy["EXTENSION_KEYS"], "1")
        sysprops.update(system or {})
        extprops.update(extension or {})
        modules = policy["COMMON_APKS"] | policy["SHARED_FILES"]
        if edition == "gapps":
            modules |= policy["GAPPS_APKS"] | policy["SHARED_GAPPS"]
        else:
            modules |= {"webview.apk", "LatinIME.apk"}
        from zipfile import ZipInfo
        store = io.BytesIO()
        with ZipFile(store, "w") as archive:
            config = {"": [], "product_": []}
            for name in sorted(modules - {missing}):
                info = ZipInfo(("PRODUCT/" if name == moved else "SYSTEM/") + name)
                info.external_attr = (0o100600 if name == mode else 0o100644) << 16
                if name == link:
                    info.external_attr = 0o120777 << 16
                archive.writestr(info, b"new" if name == changed else b"old")
                row = installed if name == "services.jar" else "0 0 644 capabilities=0x0"
                part = "product" if name == moved else "system"
                if row is not None:
                    config["product_" if name == moved else ""].append(f"{part}/{name} {row}")
            for prefix, rows in config.items():
                archive.writestr(f"META/{prefix}filesystem_config.txt", "\n".join(rows))
            if extra:
                archive.writestr("SYSTEM_EXT/" + extra, b"old")
            archive.writestr("VENDOR/bin/hw/hal", hardware)
            archive.writestr("PRODUCT/etc/build.prop", "ro.com.android.dataroaming=false")
        with ZipFile(store) as archive:
            return policy["shared_receipt"](archive, sysprops, extprops, edition)

    def test_hardware_and_product_names_may_vary(self):
        for edition in ("gapps", "vanilla"):
            original = self.build(edition=edition)
            other = self.build(edition=edition, system={"ro.product.system.model": "other"},
                               hardware=b"other")
            policy["compare_shared"](original, other, "other")

    def test_require_unique_and_complete_inputs(self):
        for args in ({"extra": "Settings.apk"}, {"missing": "framework.jar"},
                     {"system": {"ro.build.date.utc": ""}}, {"system": {"ro.adb.secure": "0"}},
                     {"extension": {"ro.cloyuri.build": "wrong"}}):
            with self.subTest(**args), self.assertRaises(ValueError):
                self.build(**args)

    def test_image_config_required_and_safe(self):
        for bad in [None, "0 0 666", "0 0 0644 capabilities=0x1", "0 0 644 capabilities=-1",
                    "0 0 644 capabilities=0x0 capabilities=0x1", "0 root 644", "-1 0 644",
                    "0 0 644\nsystem/services.jar 0 0 644"]:
            with self.subTest(config=bad), self.assertRaisesRegex(ValueError, "services.jar"):
                self.build(installed=bad)
        with self.assertRaisesRegex(ValueError, "regular file"):
            self.build(link="framework.jar")

    def test_compare_final_permissions(self):
        original = self.build()
        equivalent = self.build(installed="0 0 0644 capabilities=0x00")
        policy["compare_shared"](original, equivalent, "other")
        for changed in ["1000 0 644", "0 1000 644", "0 0 600", "0 0 644 selabel=u:object_r:test:s0"]:
            with self.subTest(config=changed), self.assertRaisesRegex(ValueError, "services.jar"):
                policy["compare_shared"](original, self.build(installed=changed), "other")

    def test_identify_drift(self):
        reference = self.build()
        for args, key in (({"changed": "services.jar"}, "services.jar"),
                          ({"changed": "CloyuriTelecomOverlay.apk"}, "CloyuriTelecomOverlay.apk"),
                          ({"moved": "Settings.apk"}, "Settings.apk"),
                          ({"mode": "SystemUI.apk"}, "SystemUI.apk"),
                          ({"system": {"ro.build.version.security_patch": "new"}}, "security_patch"),
                          ({"extension": {"ro.cloyuri.statusbar": "other"}}, "statusbar")):
            with self.subTest(**args), self.assertRaisesRegex(ValueError, key):
                policy["compare_shared"](reference, self.build(**args), "other")


class TestApexSigning(unittest.TestCase):
    def fixture(self, directory, *, presigned=False, data=b"input"):
        name = Path(directory) / "target.zip"
        container = "PRESIGNED" if presigned else "source/test.x509.pem"
        payload = "PRESIGNED" if presigned else "source/test.pem"
        metadata = (f'name="com.android.sample.apex" container_certificate="{container}" '
                    f'private_key="{payload}"\n')
        with ZipFile(name, "w") as f:
            f.writestr("SYSTEM/apex/com.android.sample.capex", data)
            f.writestr("META/apexkeys.txt", metadata)
        return ZipFile(name)

    def test_key_options(self):
        c, p = overrides(["-e", "a.apex,b.apex=/cert",
                          "--extra_apex_payload_key=a.apex=/payload"])
        self.assertEqual(c, {"a.apex": "/cert", "b.apex": "/cert"})
        self.assertEqual(p, {"a.apex": "/payload"})
        for args in [["-e"], ["-e", "a.apex=x", "--extra_apks", "a.apex=y"],
                     ["--extra_apex_payload_key", "missing"]]:
            with self.assertRaises(ValueError):
                overrides(args)

    def test_require_both_overrides(self):
        with tempfile.TemporaryDirectory() as directory, self.fixture(directory) as z:
            for args in [[], ["-k", "old=release"],
                         ["--extra_apex_payload_key", "com.android.sample.apex=/payload"],
                         ["-e", "com.android.sample.apex=/cert"]]:
                with self.subTest(args=args), self.assertRaisesRegex(ValueError, "container and payload"):
                    apex_plan(z, args)

    def test_presigned_payload_must_stay_identical(self):
        with tempfile.TemporaryDirectory() as directory:
            with self.fixture(directory, presigned=True) as z:
                plan = apex_plan(z, [])
                verify_apex(z, plan, None, None, None)
                with self.assertRaisesRegex(ValueError, "presigned"):
                    apex_plan(z, ["-e", "com.android.sample.apex=/cert"])
            with self.fixture(directory, presigned=True, data=b"changed") as z:
                with self.assertRaisesRegex(ValueError, "Presigned APEX changed"):
                    verify_apex(z, plan, None, None, None)

    def test_duplicate_installed_apex(self):
        with tempfile.TemporaryDirectory() as directory:
            f = Path(directory) / "archive.zip"
            with ZipFile(f, "w") as archive:
                archive.writestr("PRODUCT/apex/a.apex", b"first")
                archive.writestr("SYSTEM/apex/a.capex", b"second")
            with ZipFile(f) as archive, self.assertRaisesRegex(ValueError, "Ambiguous"):
                apex["installed"](archive)


if __name__ == "__main__":
    unittest.main()
