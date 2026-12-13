#!/usr/bin/env python3
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile
from fastboot_package import package, safe_flash_plan

class FlashPlanTest(unittest.TestCase):
    def test_conditional_wipe_is_removed(self):
        self.assertEqual(safe_flash_plan("version 1\nif-wipe erase metadata\nflash boot\n"), "version 1\nflash boot\n")
    def test_destructive_actions_are_rejected(self):
        for line in ("erase userdata", "format metadata", "wipe", "flash userdata_a userdata.img", "flash --slot=all metadata metadata.img"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                safe_flash_plan(line)
    def test_archive_filters_data_and_preserves_images(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source, output = root / "input.zip", root / "output.zip"
            with ZipFile(source, "w") as archive:
                archive.writestr("android-info.txt", "require board=fuxi\n")
                archive.writestr("fastboot-info.txt", "version 1\nif-wipe erase metadata\nflash boot\n")
                archive.writestr("boot.img", b"verified-image")
                archive.writestr("userdata.img", b"data")
                archive.writestr("metadata.img", b"metadata")
            package(source, output, "fuxi")
            with ZipFile(output) as archive:
                self.assertNotIn("userdata.img", archive.namelist())
                self.assertNotIn("metadata.img", archive.namelist())
                self.assertEqual(archive.read("boot.img"), b"verified-image")
                self.assertNotIn(b"if-wipe", archive.read("fastboot-info.txt"))
            with self.assertRaises(ValueError):
                package(source, output, "pudding")
if __name__ == "__main__":
    unittest.main()
