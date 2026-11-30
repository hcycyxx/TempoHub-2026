"""Regression checks for standalone patch installation."""

import tempfile
import unittest
import sys
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import installer


class InstallerTests(unittest.TestCase):
    def test_default_install_directory_is_versioned(self):
        self.assertEqual(installer.DEFAULT_INSTALL_NAME, "TempoHubNetEase-v1.1.1")

    def test_runtime_is_copied_instead_of_linked(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "official" / "_internal"
            source.mkdir(parents=True)
            (source / "python39.dll").write_bytes(b"runtime")
            target_app = root / "patch"
            target_app.mkdir()

            copied = installer.copy_internal_runtime(source, target_app)

            self.assertEqual(copied, target_app / "_internal")
            self.assertEqual((copied / "python39.dll").read_bytes(), b"runtime")
            self.assertFalse(copied.is_symlink())

            source.rename(root / "official-removed")
            self.assertEqual((copied / "python39.dll").read_bytes(), b"runtime")

    def test_existing_internal_runtime_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "official" / "_internal"
            source.mkdir(parents=True)
            target_app = root / "patch"
            (target_app / "_internal").mkdir(parents=True)

            with self.assertRaises(FileExistsError):
                installer.copy_internal_runtime(source, target_app)


if __name__ == "__main__":
    unittest.main()
