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

    def test_reject_non_unique_product_before_output(self):
        for selectors in (
                "require board=pudding|platform", "require board=platform|pudding",
                "require board=pudding | platform", "require product=pudding|*",
                "require product=pudding*", "require board=pudding\nrequire product=pudding",
                "require board=pudding\nproduct=platform", "require board=pudding\rboard=other",
                "require board=pudding\x00|other", "require-for-product:pudding board=pudding",
                "require version-bootloader=pudding", ""):
            with self.subTest(selectors=selectors), tempfile.TemporaryDirectory() as temp:
                source, output = Path(temp) / 'in.zip', Path(temp) / 'out.zip'
                with ZipFile(source, 'w') as archive:
                    archive.writestr('android-info.txt', selectors + '\n')
                    archive.writestr('fastboot-info.txt', 'version 1\nflash boot\n')
                    archive.writestr('boot.img', b'image')
                with self.assertRaises(ValueError):
                    package(source, output, 'pudding')
                self.assertFalse(output.exists())
                self.assertFalse(output.with_suffix('.zip.sha256').exists())

    def test_exact_product_preserves_other_requirements(self):
        with tempfile.TemporaryDirectory() as temp:
            source, output = Path(temp) / 'in.zip', Path(temp) / 'out.zip'
            info = b'require product = pudding\r\nrequire version-bootloader=example\r\n'
            with ZipFile(source, 'w') as archive:
                archive.writestr('android-info.txt', info)
                archive.writestr('fastboot-info.txt', 'version 1\nflash boot\n')
                archive.writestr('boot.img', b'image')
            package(source, output, 'pudding')
            with ZipFile(output) as archive:
                self.assertEqual(archive.read('android-info.txt'), info)

    def test_refuse_ambiguous_plans(self):
        for line in ("wipe-super", "format:ext4 userdata", "flash metadata_b",
                     "flash userdata.img", "flash boot userdata_a.img", "flash boot ../data.img",
                     "flash --unknown boot", "reboot bootloader"):
            with self.subTest(line=line), self.assertRaises(ValueError):
                safe_flash_plan(line)

    def test_reject_missing_or_repeated_targets(self):
        for plan in [None, "version 1", "flash product", "flash boot\nflash boot"]:
            with self.subTest(plan=plan), tempfile.TemporaryDirectory() as temp:
                src, dst = Path(temp) / "in.zip", Path(temp) / "out.zip"
                with ZipFile(src, "w") as archive:
                    archive.writestr("android-info.txt", "require product=pudding\n")
                    archive.writestr("boot.img", b"boot")
                    if plan is not None:
                        archive.writestr("fastboot-info.txt", plan)
                with self.assertRaises(ValueError):
                    package(src, dst, "pudding")
                self.assertFalse(dst.exists())
                self.assertFalse(dst.with_suffix(".zip.sha256").exists())

    def test_only_planned_android_images_are_exported(self):
        with tempfile.TemporaryDirectory() as temp:
            src, out = Path(temp) / "in.zip", Path(temp) / "out.zip"
            plan = "version 1\nflash boot\nreboot fastboot\nupdate-super\nflash product\n"
            expected = {"android-info.txt", "fastboot-info.txt", "boot.img",
                        "super_empty.img", "product.img"}
            with ZipFile(src, "w") as archive:
                archive.writestr("android-info.txt", "require board=pudding\n")
                archive.writestr("fastboot-info.txt", plan)
                for name in ("boot", "product", "super_empty", "system", "modem", "abl",
                             "xbl", "userdata", "metadata"):
                    archive.writestr(name + ".img", name.encode())
            package(src, out, "pudding")
            with ZipFile(out) as result:
                self.assertEqual(set(result.namelist()), expected)
                self.assertEqual(result.read("fastboot-info.txt").decode(), plan)

    def test_unapproved_or_mismatched_flash_targets(self):
        for line in ("flash xbl", "flash modem", "flash boot modem.img", "flash pvmfw",
                     "flash boot_b", "flash --apply-vbmeta boot", "flash boot\nupdate-super"):
            with self.subTest(line=line), tempfile.TemporaryDirectory() as temp:
                src, dst = Path(temp) / "in.zip", Path(temp) / "out.zip"
                with ZipFile(src, "w") as archive:
                    archive.writestr("android-info.txt", "require product=fuxi\n")
                    archive.writestr("fastboot-info.txt", "version 1\n" + line + "\n")
                    for name in ("boot", "xbl", "modem", "boot_b", "pvmfw"):
                        archive.writestr(name + ".img", b"test")
                with self.assertRaises(ValueError):
                    package(src, dst, "fuxi")
                self.assertFalse(dst.exists())

    def test_factory_plan_without_wipes(self):
        plan = "version 1\nflash --apply-vbmeta vbmeta\nreboot fastboot\nupdate-super\nflash system\n"
        self.assertEqual(safe_flash_plan(plan), plan)


if __name__ == "__main__":
    unittest.main()
