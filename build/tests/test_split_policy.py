# SPDX-License-Identifier: Apache-2.0
"""Test split-policy input selection without reading the build outputs."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
from check_split_policy import policy_inputs


class PolicyTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name)
        self.stock = self.base / "stock"
        self.vendor = self.stock / "vendor"
        self.plat = self.base / "system/etc/selinux"
        self.vendor.mkdir(parents=True)
        (self.plat / "mapping").mkdir(parents=True)
        (self.vendor / "plat_sepolicy_vers.txt").write_text("202504\n")
        (self.vendor / "genfs_labels_version.txt").write_text("202504\n")
        for f in ("plat_sepolicy.cil", "mapping/202504.cil", "plat_sepolicy_genfs_202504.cil"):
            (self.plat / f).touch()
        for f in ("vendor_sepolicy.cil", "plat_pub_versioned.cil"):
            (self.vendor / f).touch()

    def test_external_vendor_and_optional_odm(self):
        version, genfs, files = policy_inputs(self.base, self.stock, False)
        self.assertEqual(("202504", "202504"), (version, genfs))
        self.assertEqual(5, len(files))
        odm = self.stock / "odm/odm_sepolicy.cil"
        odm.parent.mkdir()
        odm.touch()
        files = policy_inputs(self.base, self.stock, False)[2]
        self.assertEqual(odm, files[-2])

    def test_target_files_layout(self):
        for src, name in [(self.vendor, "VENDOR"), (self.plat, "SYSTEM")]:
            path = self.base / name / "etc/selinux"
            path.parent.mkdir(parents=True)
            src.rename(path)
        ext = self.base / "SYSTEM_EXT/etc/selinux/system_ext_sepolicy.cil"
        ext.parent.mkdir(parents=True)
        ext.touch()
        self.assertIn(ext, policy_inputs(self.base, None, True)[2])

    def test_missing_genfs(self):
        (self.plat / "plat_sepolicy_genfs_202504.cil").unlink()
        with self.assertRaises(FileNotFoundError):
            policy_inputs(self.base, self.stock, False)
        (self.vendor / "genfs_labels_version.txt").write_text("202404")
        self.assertEqual(4, len(policy_inputs(self.base, self.stock, False)[2]))

    def test_reject_invalid_version_and_missing_vendor(self):
        (self.vendor / "vendor_sepolicy.cil").unlink()
        with self.assertRaises(FileNotFoundError):
            policy_inputs(self.base, self.stock, False)
        (self.vendor / "plat_sepolicy_vers.txt").write_text("../202504")
        with self.assertRaises(ValueError):
            policy_inputs(self.base, self.stock, False)


if __name__ == "__main__":
    unittest.main()
