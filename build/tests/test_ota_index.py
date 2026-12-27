#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
import base64
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest
from unittest import mock
import zipfile

import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))

module = runpy.run_path(str(Path(__file__).resolve().parents[1] / "tools/ota-index.py"))
publish = module["publish"]
verify_zip = module["verify_zip"]
metadata = module["release_metadata"]


class ReleaseIndexTest(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        self.product = ("pudding", "gapps", "user")
        self.before = "Xiaomi/cloyuri_pudding_gapps/pudding:17/ID/100:user/release-keys"
        self.meta = {"ota-type": "AB", "pre-device": "pudding",
                     "pre-build": self.before, "pre-build-incremental": "100",
                     "post-build": self.before.replace("100", "101"),
                     "post-build-incremental": "101", "post-timestamp": "400"}
        self.url = "https://cdn.example.org/ota.zip"

    def test_initialization_does_not_overwrite(self):
        count = 0
        for device, item in module["PRODUCTS"].items():
            for edition in item["products"]:
                for variant in ["user", "userdebug"]:
                    count += 1
                    path = publish(self.root, device, edition, variant, None)
                    self.assertEqual(json.loads(path.read_text())["updates"], [])
                    original = path.stat()
                    publish(self.root, device, edition, variant, None)
                    self.assertEqual(original.st_ino, path.stat().st_ino)
        self.assertEqual(count, len(list(self.root.rglob("*.json"))))

    def test_reject_undeclared_edition_before_creating_files(self):
        with self.assertRaises(ValueError):
            publish(self.root, "HNAAP", "vanilla", "user", None)
        self.assertFalse(list(self.root.iterdir()))

    def test_reject_wrong_identity(self):
        for key, value in [("post-build", self.before), ("post-build-incremental", "999"),
                           ("pre-device", "fuxi"), ("ota-type", "BLOCK"),
                           ("pre-build-incremental", "already"), ("ota-wipe", "yes"),
                           ("ota-downgrade", "yes"), ("spl-downgrade", "yes"),
                           ("post-build", self.meta["post-build"].replace("release-", "test-"))]:
            with self.assertRaises(ValueError):
                metadata(dict(self.meta, **{key: value}), *self.product)
        with self.assertRaises(ValueError):
            metadata(self.meta, "pudding", "vanilla", "user")
        with self.assertRaises(ValueError):
            metadata(self.meta, "pudding", "gapps", "userdebug")

    def test_honor_gapps_cannot_be_published_as_vanilla(self):
        full = dict(self.meta)
        del full["pre-build"]
        del full["pre-build-incremental"]
        full["pre-device"] = "HNAAP"
        full["post-build"] = "HONOR/cloyuri_HNAAP/HNAAP:17/ID/101:user/release-keys"
        self.assertEqual("101", metadata(full, "HNAAP", "gapps", "user")["version"])
        with self.assertRaises(ValueError):
            metadata(full, "HNAAP", "vanilla", "user")

    def test_invalid_timestamp(self):
        for value in ["0", "-1", "x1", " 400", "+400", "9223372036854775808"]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                metadata(dict(self.meta, **{"post-timestamp": value}), *self.product)

    def test_full_package(self):
        full = dict(self.meta)
        del full["pre-build"]
        del full["pre-build-incremental"]
        self.assertEqual("*", metadata(full, *self.product)["from"])

    def test_unsafe_urls(self):
        for value in ["http://host/u.zip", "https://user@host/f", "https://example/a#frag",
                      "https://a:0/b", "file:///tmp/u.zip", "https:///path"]:
            with self.assertRaises(ValueError):
                module["https_url"](value)

    def test_index_conflict_preserves_existing(self):
        row = dict(metadata(self.meta, *self.product), size=128, url=self.url)
        dest = publish(self.root, *self.product, row)
        original = dest.read_bytes()
        publish(self.root, *self.product, row)
        with self.assertRaises(ValueError):
            publish(self.root, *self.product, dict(row, size=129))
        self.assertEqual(dest.read_bytes(), original)
        dest.write_text('{"device":"foreign","updates":[]}')
        with self.assertRaises(ValueError):
            publish(self.root, *self.product, row)

    def test_signature_gate_and_payload_hash(self):
        payload = b"CrAU" + bytes(32)
        sha = base64.b64encode(hashlib.sha256(payload).digest()).decode()
        certificate = self.root / "certificate.pem"
        certificate.touch()
        path = self.root / "package.zip"

        def fixture(digest):
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("payload.bin", payload)
                archive.writestr("payload_properties.txt",
                                 f"FILE_HASH={digest}\nFILE_SIZE={len(payload)}\n")
                archive.writestr("META-INF/com/android/metadata",
                                 "".join(f"{k}={v}\n" for k, v in self.meta.items()))

        fixture(sha)
        args = (path, certificate, "check_ota_package_signature", *self.product, self.url, "test")
        with mock.patch("subprocess.run", side_effect=RuntimeError("untrusted")):
            with self.assertRaises(RuntimeError):
                verify_zip(*args)
        with mock.patch("subprocess.run") as checker:
            row = verify_zip(*args)
            checker.assert_called_once_with([args[2], certificate, path], check=True)
            self.assertEqual(row["sha256"], hashlib.sha256(path.read_bytes()).hexdigest())
            fixture("bad")
            with self.assertRaises(ValueError):
                verify_zip(*args)


if __name__ == "__main__":
    unittest.main()
