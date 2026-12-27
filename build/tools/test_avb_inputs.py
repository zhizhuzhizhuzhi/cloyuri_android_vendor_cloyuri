# SPDX-License-Identifier: Apache-2.0
import io
from pathlib import Path
import tempfile
import unittest
from zipfile import ZipFile, ZipInfo

from avb_inputs import verification_images


class VerificationImagesTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.work = Path(temp.name)
        self.images = self.work / "images"
        self.images.mkdir()
        self.main = self.images / "vbmeta.img"
        self.main.write_bytes(b"vbmeta")

    def stage(self, args, extra=()):
        archive = ZipFile(io.BytesIO(), "w")
        self.addCleanup(archive.close)
        archive.writestr("META/misc_info.txt", "avb_vbmeta_args=" + args + "\n")
        for path, data in extra:
            archive.writestr(path, data)
        return verification_images(archive, self.images, self.work)

    def test_no_extra_inputs(self):
        with self.stage("--padding_size 4096") as root:
            self.assertEqual(self.images, root)

    def test_only_requested_images_are_visible_during_verification(self):
        option = "--include_descriptors_from_image"
        with self.stage(f"{option} /build/radio/oem.img {option}=inputs/other.img",
                        [("RADIO/oem.img", b"oem"), ("PREBUILT_IMAGES/other.img", b"extra"),
                         ("RADIO/unused.img", b"unused")]) as root:
            self.assertTrue((root / "vbmeta.img").samefile(self.main))
            self.assertEqual((root / "oem.img").read_bytes(), b"oem")
            self.assertEqual((root / "other.img").read_bytes(), b"extra")
            self.assertFalse((root / "unused.img").exists())
        self.assertFalse(root.exists())
        self.assertEqual(list(self.images.iterdir()), [self.main])

    def test_reject_duplicate_zip_members(self):
        with self.assertWarns(UserWarning), self.assertRaises(ValueError):
            with self.stage("--include_descriptors_from_image oem.img",
                            [("RADIO/oem.img", b"one"), ("RADIO/oem.img", b"two")]):
                self.fail("Accepted duplicate ZIP member")

    def test_in_tree_image_is_not_replaced(self):
        with self.stage("--include_descriptors_from_image vbmeta.img",
                        [("RADIO/vbmeta.img", b"other")]) as root:
            self.assertTrue((root / "vbmeta.img").samefile(self.main))

    def test_reject_bad_descriptor_sources(self):
        option = "--include_descriptors_from_image"
        link = ZipInfo("RADIO/oem.img")
        link.external_attr = 0o120777 << 16
        for value, entries in [
                ("", []), ("../oem.img", []), ("oem.img", []), ("-bad.img", []),
                ("oem.img", [("RADIO/oem.img", b"")]),
                ("oem.img", [(link, b"target.img")]),
                ("oem.img", [("RADIO/oem.img", b"one"), ("PREBUILT_IMAGES/oem.img", b"two")]),
                (f"oem.img {option} oem.img", [("RADIO/oem.img", b"one")]),
                ("oem.img\navb_vbmeta_args=", [("RADIO/oem.img", b"one")])]:
            with self.subTest(value=value), self.assertRaises(ValueError):
                with self.stage(f"{option} {value}", entries):
                    self.fail("Accepted invalid descriptor source")
        self.assertEqual(list(self.work.iterdir()), [self.images])


if __name__ == "__main__":
    unittest.main()
