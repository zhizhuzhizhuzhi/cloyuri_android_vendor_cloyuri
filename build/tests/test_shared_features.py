# SPDX-License-Identifier: Apache-2.0
"""Enforce the split between phone features and board capabilities in one checkout."""
from pathlib import Path
import io
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import zipfile
from xml.etree import ElementTree as ET

ROOT = Path(os.environ.get("ANDROID_BUILD_TOP", ""))
if not (ROOT / "vendor/cloyuri/config/common.mk").is_file():
    ROOT = Path(__file__).resolve().parents[4]
ROM = ROOT / "vendor/cloyuri"
GOOGLE = ROOT / "vendor/cloyuri-gapps"
sys.path.insert(0, str(ROM / "build/tools"))
from release_products import load_products, verify_board_files, verify_packaged_files

FRAMEWORK = {
    "config_enableMultiUserUI": "true",
    "config_multiuserMaximumUsers": "4",
    "config_supportsMicToggle": "true",
    "config_unplugTurnsOnScreen": "true",
    "config_cloyuriThreeFingerScreenshotSupported": "true",
    "config_cloyuriGlobalBlurPreferenceEnabled": "true",
    "config_cloyuriOverviewTaskPoolInitialSize": "20",
    "config_cloyuriSkipScreenshotOnHomeGesture": "true",
    "config_cloyuriSmoothHomeGestureDrag": "true",
}
SYSTEM_UI = {"doze_always_on_timeout": "10000", "config_show_wifi_standard": "false",
             "config_showActivity": "false"}
COMMON = {
    "Launcher3QuickStep", "CloyuriFrameworkOverlay", "CloyuriHideNavigationHint",
    "CloyuriSettingsOverlay", "CloyuriSystemUIOverlay", "CloyuriSecurityCenter",
    "CloyuriNetworkStackOverlay", "CloyuriTelecomOverlay",
}
GAPPS = {"CloyuriGappsSystemUIOverlay", "CloyuriGappsTelephonyOverlay", "CloyuriGappsFrameworkOverlay",
         "CloyuriGappsSettingsOverlay", "CloyuriGappsPersistentDataOverlay"}
ANDROID = "{http://schemas.android.com/apk/res/android}"


def values(file):
    return {n.get("name"): n for n in ET.parse(file).getroot() if n.get("name")}


def installed(path):
    text = re.sub(r"\\\n", " ", path.read_text())
    return {name for line in text.splitlines()
            if re.match(r"^\s*PRODUCT_PACKAGES\s*\+=", line)
            for name in line.partition("=")[2].partition("#")[0].split()}


class PackagedFilesTest(unittest.TestCase):
    def test_stale_link_without_apk(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            link = zipfile.ZipInfo("PRODUCT/app/Removed/lib/arm64/libjni.so")
            link.external_attr = 0o120777 << 16
            archive.writestr(link, "/product/lib64/libjni.so")
            archive.writestr("SYSTEM/app/Removed/Removed.apk", b"other partition")
            with self.assertRaisesRegex(ValueError, "without APK"):
                verify_packaged_files(archive)
            archive.writestr("PRODUCT/app/Removed/Removed.apk", b"actual application")
            self.assertEqual(3, verify_packaged_files(archive))

    def test_compressed_privileged_app(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("SYSTEM_EXT/priv-app/Service/Service.apk.gz", b"package")
            archive.writestr("SYSTEM_EXT/priv-app/Service/lib/arm64/libclient.so", b"jni")
            archive.writestr("META/misc_info.txt", b"")
            archive.writestr("IMAGES/boot.img", b"image")
            self.assertEqual(2, verify_packaged_files(archive))

    def test_unplanned_library_and_link(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("VENDOR/lib64/a.so", b"device library")
            link = zipfile.ZipInfo("VENDOR/lib64/b.so")
            link.external_attr = 0o120777 << 16
            archive.writestr(link, "a.so")
            plan = {"system/lib64/a.so", "vendor/lib64/b.so"}
            with self.assertRaisesRegex(ValueError, "vendor/lib64/a.so"):
                verify_packaged_files(archive, plan)
            plan = {"vendor/lib64/a.so"}
            with self.assertRaisesRegex(ValueError, "vendor/lib64/b.so"):
                verify_packaged_files(archive, plan)
            self.assertEqual(2, verify_packaged_files(archive, plan | {"vendor/lib64/b.so"}))

    def test_reject_ambiguous_path(self):
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            archive.writestr("ODM/../vendor/lib64/b.so", b"device library")
            with self.assertRaisesRegex(ValueError, "Invalid packaged path"):
                verify_packaged_files(archive)


class ReleaseDeclarations(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.valid = dict(products={"gapps": "cloyuri_sample"}, fastboot="android", pvmfw=False)

    def write(self, board, definition):
        path = self.root / board / "cloyuri-release.json"
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(definition), encoding="utf-8")
        return path

    def test_reject_invalid_board_paths(self):
        test = "SYSTEM_EXT/bin/sensor-service"
        for bad in [test, [test, test], ["SYSTEM/../bin/tool"], ["VENDOR//bin/tool"],
                    ["SYSTEM/etc/."], ["/ODM/bin/tool"], ["IMAGES/system.img"], [None], [{}]]:
            self.write("first/sample", dict(self.valid, required_files=bad))
            with self.subTest(files=bad), self.assertRaises(ValueError):
                load_products(self.root)
        self.write("first/sample", dict(self.valid, required_files=[test], excluded_files=[test]))
        with self.assertRaises(ValueError):
            load_products(self.root)

    def test_verify_actual_board_installs(self):
        service = "SYSTEM_EXT/bin/sensor-service"
        old = "SYSTEM_EXT/bin/old-service"
        board = dict(self.valid, required_files=[service], excluded_files=[old])
        self.write("first/sample", board)
        self.assertEqual(board, load_products(self.root)["sample"])
        with zipfile.ZipFile(io.BytesIO(), "w") as archive:
            with self.assertRaisesRegex(ValueError, "Missing board file"):
                verify_board_files(archive, board)
            item = zipfile.ZipInfo(service)
            item.external_attr = 0o100644 << 16
            archive.writestr(item, b"test")
            with self.assertRaisesRegex(ValueError, "Missing filesystem config"):
                verify_board_files(archive, board)
            archive.writestr("META/system_ext_filesystem_config.txt",
                             "system_ext/bin/sensor-service 0 2000 755 capabilities=0x0\n")
            verify_board_files(archive, board)
            archive.writestr(old, b"legacy")
            with self.assertRaisesRegex(ValueError, "Unexpected board files"):
                verify_board_files(archive, board)
        for mode, data in [(0o120777, b"link"), (0o100755, b"")]:
            with self.subTest(mode=mode), zipfile.ZipFile(io.BytesIO(), "w") as archive:
                item = zipfile.ZipInfo(service)
                item.external_attr = mode << 16
                archive.writestr(item, data)
                with self.assertRaisesRegex(ValueError, "Invalid board file"):
                    verify_board_files(archive, board)

    def test_reject_invalid_image_permissions(self):
        service = "SYSTEM/bin/test-sensor"
        board = dict(self.valid, required_files=[service])
        for mode in ["644", "777", "4755", "bad", "755\nsystem/bin/test-sensor 0 0 644"]:
            with self.subTest(mode=mode), zipfile.ZipFile(io.BytesIO(), "w") as archive:
                item = zipfile.ZipInfo(service)
                item.external_attr = 0o100755 << 16
                archive.writestr(item, b"test")
                archive.writestr("META/filesystem_config.txt", f"system/bin/test-sensor 0 0 {mode}\n")
                with self.assertRaises(ValueError):
                    verify_board_files(archive, board)

    def test_reject_ambiguous_device_or_product(self):
        self.write("first/sample", self.valid)
        self.assertEqual({"sample": self.valid}, load_products(self.root))
        for board in ["second/sample", "first/other"]:
            path = self.write(board, self.valid)
            with self.subTest(board=board), self.assertRaises(ValueError):
                load_products(self.root)
            path.unlink()

    def test_reject_duplicate_fields_or_invalid_values(self):
        for error in [dict(products={}), dict(products={"gapps": []}),
                      dict(products={"gapps": "cloyuri_../bad"}), dict(fastboot=[]),
                      dict(pvmfw="true"), dict(unknown=True)]:
            path = self.write("first/sample", dict(self.valid, **error))
            with self.subTest(error=error), self.assertRaises(ValueError):
                load_products(self.root)
        path.write_text('{"pvmfw": true, ' + json.dumps(self.valid)[1:], encoding="utf-8")
        with self.assertRaises(ValueError):
            load_products(self.root)


class SharedFeatures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.products = load_products(ROOT / "device")
        cls.boards = sorted(p.parent for p in (ROOT / "device").glob("*/*/cloyuri-release.json"))

    def test_every_edition_uses_the_same_feature_set(self):
        self.assertTrue(self.products)
        self.assertLessEqual(COMMON, installed(ROM / "config/common.mk"))
        self.assertLessEqual(GAPPS, installed(GOOGLE / "config/minimal.mk"))
        seen = set()
        for board in self.boards:
            for edition, product in self.products[board.name]["products"].items():
                with self.subTest(product=product):
                    self.assertNotIn(product, seen)
                    seen.add(product)
                    makefile = board / (product + ".mk")
                    self.assertIn(makefile.name, (board / "AndroidProducts.mk").read_text())
                    contents = makefile.read_text()
                    self.assertEqual(edition == "gapps", bool(re.search(
                        r"(?m)^\s*include\s+vendor/cloyuri-gapps/config/gapps\.mk\s*$", contents)))
                    self.assertNotIn("CLOYURI_EDITION", contents)
                    self.assertNotIn("TARGET_PROVIDES_NETWORK_LOCATION", contents)

    def test_network_provider_selection(self):
        # The edition decides the provider, the board selects the GNSS HAL.
        gps = ROOT / "device/qcom/common/vendor"
        candidates = sorted(gps.glob("gps*/qti-gps*.mk"))
        self.assertTrue(candidates)
        for entry in candidates:
            for google in (True, False):
                with self.subTest(gps=entry.name, google=google):
                    mk = "include vendor/cloyuri-gapps/config/gapps.mk\n" if google else ""
                    mk += f"include {entry.relative_to(ROOT)}\n"
                    mk += "report:\n\t@echo $(CLOYURI_EDITION) $(PRODUCT_PACKAGES) $(PRODUCT_COPY_FILES)\n"
                    result = subprocess.run(["make", "--no-print-directory", "-f", "-", "report"],
                                            input=mk, cwd=ROOT, text=True, check=True,
                                            capture_output=True, env={"PATH": os.environ["PATH"]})
                    words = result.stdout.split()
                    self.assertEqual(google, "GApps" in words)
                    self.assertEqual(not google, "QCOMGPSFrameworksOverlay" in words)
                    self.assertTrue(any("android.hardware.location.gps.xml" in s for s in words))

    def test_phone_packaging_policy(self):
        product = (ROM / "config/common.mk").read_text()
        self.assertRegex(product, r"(?m)^PRODUCT_ENFORCE_RRO_TARGETS\s*\+=\s*framework-res\b")
        self.assertIn("soong_config_set_bool,reproducible_build,map_output_paths,true", product)
        self.assertRegex(product, r"(?m)^SYSTEM_OPTIMIZE_JAVA\s*:=\s*true\s*$")
        for folder in sorted({p.parent for p in self.boards}):
            for path in folder.glob("*/*.mk"):
                self.assertNotRegex(path.read_text(), r"(?m)^\s*PRODUCT_AAPT_(?:PREF_)?CONFIG\s*[:+?]?=",
                                    f"{path} would filter resources from common applications")

    def test_shared_build_flags_and_settings(self):
        shared = (ROM / "config/common.mk").read_text()
        self.assertIn("soong_config_set_bool,cloyuri_gallery,disable_c2pa,true", shared)
        self.assertIn("android_resources,inline_product_characteristics,nosdcard", shared)
        props = {"debug.graphics.game_default_frame_rate.disabled": "1",
                 "persist.sys.fflag.override.settings_bluetooth_hearing_aid": "true",
                 "persist.backup.ntpServer": "0.pool.ntp.org",
                 "ro.com.android.dataroaming": "false"}
        for key, value in props.items():
            self.assertIn(key + "=" + value, shared)
        banned = [*props, "net.tethering.noprovisioning",
                  "persist.sys.fflag.override.settings_network_and_internet_v2"]
        pattern = re.compile(r"(?<![\w.])(?:" + "|".join(map(re.escape, banned)) + r")\s*\??=")
        # Only evaluate SoCs used by the release phones and the shared system layer.
        folders = {p.parent for p in self.boards} | {ROOT / "device/qcom/common/system"}
        for folder in sorted(folders):
            for path in sorted(folder.rglob("*")):
                if path.suffix not in {".mk", ".prop"} or not path.is_file():
                    continue
                contents = re.sub(r"(?m)#.*", "", path.read_text())
                self.assertIsNone(pattern.search(contents), str(path))
                self.assertNotIn("cloyuri_gallery,disable_c2pa", contents, str(path))

    def test_common_overlays(self):
        for package, root, target, expected in (
                ("Frameworks", ROM, "android", FRAMEWORK),
                ("SystemUI", ROM, "com.android.systemui", SYSTEM_UI),
                ("NetworkStack", ROM, "com.android.networkstack", {}),
                ("Telecom", ROM, "com.android.server.telecom.resources",
                 {"dialer_default_class": "com.android.dialer.app.DialtactsActivity"}),
                ("PersistentData", GOOGLE, "android",
                 {"config_persistentDataPackageName": "com.google.android.gms"}),
                ("SystemUI", GOOGLE, "com.android.systemui", {}),
                ("Telephony", GOOGLE, "com.android.phone",
                 {"platform_number_verification_package": "com.google.android.gms"})):
            folder = root / "overlay" / package
            with self.subTest(folder=folder):
                entry = ET.parse(folder / "AndroidManifest.xml").find("overlay")
                self.assertEqual(target, entry.get(ANDROID + "targetPackage"))
                self.assertEqual("true", entry.get(ANDROID + "isStatic"))
                config = values(folder / "res/values/config.xml")
                for key, value in expected.items():
                    self.assertEqual(value, config[key].text.strip())
        systemui = values(GOOGLE / "overlay/SystemUI/res/values/config.xml")
        clocks = systemui["config_pluginAllowlist"]
        base = values(ROOT / "frameworks/base/packages/SystemUI/res/values/config.xml")
        self.assertLessEqual(set(SYSTEM_UI), set(base))
        key = "config_quickSettingsAutoAdd"
        tiles = [item.text for item in systemui[key].findall("item")]
        self.assertEqual(len(tiles), len(set(tiles)))
        self.assertLessEqual({item.text for item in base[key].findall("item")}, set(tiles))
        names = [item.text for item in clocks.findall("item")]
        self.assertIn("com.android.systemui", names)
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(7, len([s for s in names if s.startswith("com.android.systemui.clocks.")]))

    def test_overlayable_resources_and_client_gate(self):
        for directory, module, group in [
                ("packages/modules/NetworkStack", "NetworkStack", "NetworkStackConfig"),
                ("packages/services/Telecomm", "Telecom", "TelecomLibCustomization")]:
            with self.subTest(module=module):
                path = ROM / "overlay" / module
                overlay = ET.parse(path / "AndroidManifest.xml").find("overlay")
                self.assertEqual(group, overlay.get(ANDROID + "targetName"))
                xml = ROOT / directory / "res/values/overlayable.xml"
                group_xml = ET.parse(xml).find(f"overlayable[@name='{group}']")
                allowed = {(node.get("type"), node.get("name"))
                           for policy in group_xml.findall("policy")
                           if "product" in policy.get("type").split("|")
                           for node in policy.findall("item")}
                for key, node in values(path / "res/values/config.xml").items():
                    typ = "array" if node.tag.endswith("-array") else node.tag
                    self.assertIn((typ, key), allowed)
        probes = values(ROM / "overlay/NetworkStack/res/values/config.xml")
        for name, protocol in [("http", "http"), ("https", "https"), ("fallback", "http")]:
            key = f"config_captive_portal_{protocol}_url"
            array = probes[f"config_captive_portal_{name}_urls"]
            self.assertEqual(["@string/" + key], [it.text for it in array.findall("item")])
            self.assertTrue(probes[key].text.startswith(protocol + "://"))
        overlay = ET.parse(GOOGLE / "overlay/PersistentData/AndroidManifest.xml").find("overlay")
        self.assertEqual("ro.cloyuri.hardware.pdb_client",
                         overlay.get(ANDROID + "requiredSystemPropertyName"))
        self.assertEqual("true", overlay.get(ANDROID + "requiredSystemPropertyValue"))

    def test_board_pins_only_extend_the_system_list(self):
        base = values(ROM / "overlay/Frameworks/res/values/config.xml")
        key = "config_defaultPinnerServiceFiles"
        paths = [node.text for node in base[key].findall("item")]
        self.assertEqual(["/system/framework/framework.jar", "/system/framework/services.jar",
                          "/system/bin/surfaceflinger"], paths)
        for folder in sorted({board.parent for board in self.boards}):
            for xml in folder.glob("*/**/res/values/*.xml"):
                value = values(xml).get("config_cloyuriDevicePinnerFiles")
                if value is not None:
                    for item in value.findall("item"):
                        self.assertTrue(item.text.startswith(("/vendor/", "/odm/")), str(xml))
                        self.assertNotIn("..", Path(item.text).parts)

    def test_no_device_override_of_common_features(self):
        reserved = set(FRAMEWORK) | set(SYSTEM_UI) | {
            "config_pluginAllowlist", "config_quickSettingsAutoAdd",
            "config_persistentDataPackageName", "dialer_default_class", "incall_default_class",
            "config_defaultPinnerServiceFiles",
            "config_captive_portal_http_url", "config_captive_portal_https_url",
            "config_captive_portal_http_urls", "config_captive_portal_https_urls",
            "config_captive_portal_fallback_urls",
            "platform_number_verification_package", "config_telephonyEuiccDeviceCapabilities",
            # Keep the same user-controlled data policy and translated preference text.
            "auto_data_switch_availability_stability_time_threshold_millis",
            "auto_data_switch_performance_stability_time_threshold_millis",
            "backup_calling_settings_title", "backup_calling_setting_summary", "keywords_backup_calling",
        }
        # Protect every declared shared value as overlays evolve, including arrays
        # and localized board overrides. The explicit checks above also cover the
        # resources that should retain their Android defaults.
        for root in (ROM, GOOGLE):
            for config in (root / "overlay").glob("*/res/values/config.xml"):
                reserved.update(values(config))
        dirs = {p.parent for p in self.boards} | {
            ROOT / "device/cloyuri", ROOT / "device/qcom/common/system/overlay",
        }
        patterns = re.compile(r"\b(?:" + "|".join(sorted(COMMON | GAPPS)) + r")\b")
        for folder in sorted(dirs):
            for path in sorted(folder.rglob("*")):
                if not path.is_file() or path.suffix not in {".mk", ".bp", ".xml"}:
                    continue
                if path.suffix == ".xml":
                    if not any(p.startswith("values") for p in path.parts):
                        continue
                    collision = reserved.intersection(values(path))
                    self.assertFalse(collision, f"{path} redefines {sorted(collision)}")
                else:
                    code = re.sub(r"(?m)(?:#|//).*", "", path.read_text())
                    self.assertIsNone(patterns.search(code), f"{path} selects a common module")

    def test_board_capabilities_have_the_right_overlay_target(self):
        settings = ROOT / "packages/apps/Settings"
        system_ui = ROOT / "frameworks/base/packages/SystemUI"
        face = "config_face_enroll_hal_owns_camera"
        pulse = "doze_notification_pulse_brightness"
        vibration = "config_vibrateOnIconAnimation"
        self.assertEqual("false", values(settings / "res/values/config.xml")[face].text)
        defaults = values(system_ui / "res/values/config.xml")
        self.assertLess(float(defaults[pulse].text), 0)
        self.assertEqual("false", defaults[vibration].text)
        preview = settings / "src/com/android/settings/biometrics/face/FaceEnrollPreviewFragment.java"
        brightness = system_ui / "src/com/android/systemui/doze/DozeScreenBrightness.java"
        self.assertIn("R.bool." + face, preview.read_text())
        self.assertIn("R.dimen." + pulse, brightness.read_text())
        self.assertIn("DozeLog.PULSE_REASON_NOTIFICATION", brightness.read_text())
        self.assertEqual(1, brightness.read_text().count("mDozeService.setDozeScreenBrightness("))
        targets = {face: "com.android.settings", pulse: "com.android.systemui",
                   vibration: "com.android.systemui"}
        for folder in sorted({board.parent for board in self.boards}):
            for manifest in folder.glob("*/overlay*/*/AndroidManifest.xml"):
                config = manifest.parent / "res/values/config.xml"
                if not config.is_file():
                    continue
                resources = values(config)
                for name in targets.keys() & resources.keys():
                    with self.subTest(overlay=manifest, resource=name):
                        overlay = ET.parse(manifest).getroot().find("overlay")
                        self.assertEqual(targets[name], overlay.get(ANDROID + "targetPackage"))
                        if name == pulse:
                            self.assertTrue(0 < float(resources[name].text) <= 1)

    def test_fan_tile_and_preference_use_the_same_control(self):
        settings = ROOT / "packages/apps/Settings"
        config = values(settings / "res/values/cloyuri_device_fan.xml")
        self.assertEqual("false", config["config_cloyuri_show_fan_control"].text)
        self.assertFalse(config["config_cloyuri_fan_service"].text)
        self.assertEqual(["auto", "manual", "off"],
                         [item.text for item in config["cloyuri_fan_mode_values"]])
        self.assertEqual(3, len(config["cloyuri_fan_mode_entries"]))
        entries = ET.parse(settings / "res/xml/display_settings.xml").getroot()
        keys = {entry.get(ANDROID + "key"): entry for entry in entries.iter()}
        for key in ("cooling_fan_mode", "cooling_fan_manual_speed"):
            self.assertEqual("false", keys[key].get(ANDROID + "persistent"))
        display = settings / "src/com/android/settings/display"
        for name in ("CoolingFanController", "CoolingFanTileService"):
            code = (display / (name + ".java")).read_text()
            self.assertIn("CoolingFanControl.selectMode(", code)
            self.assertIn("CoolingFanControl.read(", code)
            self.assertNotIn("SystemProperties.", code)
            self.assertNotIn("getSharedPreferences(", code)
        control = (display / "CoolingFanControl.java").read_text()
        self.assertIn("isAdminUser()", control)
        self.assertIn("R.string.config_cloyuri_fan_service", control)
        self.assertNotIn("/sys/", control)

    def test_touch_polling_has_one_ui_and_a_protected_provider(self):
        settings = ROOT / "packages/apps/Settings"
        xml = values(settings / "res/values/touch_sampling.xml")
        self.assertEqual("false", xml["config_show_touch_sampling_rate"].text)
        for key in ("control_property", "status_prefix", "service"):
            self.assertFalse(xml["config_touch_sampling_" + key].text)
        self.assertNotIn("Hz", xml["touch_sampling_high"].text)
        self.assertIn('"CloyuriTouchPolling"', (settings / "Android.bp").read_text())
        controller = (settings / "src/com/android/settings/display/TouchSamplingRateController.java").read_text()
        self.assertIn("TouchPollingProvider.METHOD", controller)
        self.assertNotIn("sys.touch_sampling", controller)
        providers = []
        for folder in sorted({board.parent for board in self.boards}):
            for manifest in folder.glob("*/parts/AndroidManifest.xml"):
                root = ET.parse(manifest).getroot()
                for entry in root.findall("application/provider"):
                    if entry.get(ANDROID + "authorities") != "org.cloyuri.device.touch.settings":
                        continue
                    providers.append(manifest)
                    with self.subTest(manifest=manifest):
                        self.assertEqual("android.uid.system", root.get(ANDROID + "sharedUserId"))
                        self.assertEqual("true", entry.get(ANDROID + "exported"))
                        self.assertEqual("android.permission.WRITE_SECURE_SETTINGS",
                                         entry.get(ANDROID + "permission"))
                        self.assertIsNone(entry.find("intent-filter"))
                        bp = (manifest.parent / "Android.bp").read_text()
                        self.assertIn('"CloyuriTouchPolling"', bp)
                        self.assertNotIn('"SettingsLibTile"', bp)
                        files = list((manifest.parent / "src").rglob("TouchSettingsProvider.*"))
                        self.assertEqual(1, len(files))
                        adapter = files[0].read_text()
                        self.assertIn("TouchPollingProvider", adapter)
                        self.assertNotIn("EntriesProvider", adapter)
        self.assertTrue(providers)

    def test_boot_jar_extensions_stay_on_their_board(self):
        folder = ROOT / "build/soong/scripts/check_boot_jars"
        rules = (folder / "package_allowed_list.txt").read_text().splitlines()
        platform = [re.compile(line.strip()) for line in rules
                    if line.strip() and not line.lstrip().startswith("#")]
        for board in self.boards:
            path = board / "boot-jar-packages.txt"
            if not path.is_file():
                continue
            device = (board / "device.mk").read_text()
            self.assertIn("boot_jar_check,device_packages," + str(path.relative_to(ROOT)), device)
            seen = set()
            for row in path.read_text().splitlines():
                row = row.partition("#")[0].strip()
                if not row:
                    continue
                name, package = row.split()
                with self.subTest(board=board.name, jar=name, package=package):
                    self.assertIn(name.removesuffix(".jar"), device)
                    self.assertNotIn((name, package), seen)
                    self.assertFalse(any(rule.fullmatch(package) for rule in platform))
                    seen.add((name, package))
            self.assertTrue(seen)

    def test_no_board_names_in_common_implementations(self):
        # Device identifiers in release tests and OTA metadata are expected.
        token = re.compile(r"(?<![a-z0-9])(?:" + "|".join(map(re.escape, self.products))
                           + r")(?![a-z0-9])", re.I)
        roots = [ROM / "hardware", ROM / "config", ROM / "overlay", GOOGLE / "config", GOOGLE / "overlay",
                 ROOT / "frameworks/base/services/core/java/com/android/server/cloyuri",
                 ROOT / "frameworks/base/core/java/com/android/internal/camera",
                 ROOT / "frameworks/av/services/camera/libcameraservice",
                 ROOT / "frameworks/native/services/surfaceflinger",
                 ROOT / "packages/apps/Settings/src/com/android/settings",
                 ROOT / "frameworks/base/packages/SystemUI/src/com/android/systemui",
                 ROOT / "packages/modules/Virtualization/android/virtmgr"]
        for folder in roots:
            for path in folder.rglob("*"):
                if path.suffix not in {".mk", ".bp", ".rs", ".java", ".kt", ".xml", ".prop",
                                       ".cpp", ".cc", ".h"}:
                    continue
                if path.is_file() and not {"test", "tests"}.intersection(path.parts):
                    self.assertIsNone(token.search(path.read_text()), str(path))


if __name__ == "__main__":
    unittest.main()
