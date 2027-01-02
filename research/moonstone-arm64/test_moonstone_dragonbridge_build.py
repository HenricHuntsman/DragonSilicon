import tempfile
import unittest
from pathlib import Path

from moonstone_dragonbridge_build import git_blob, verified_sources
from moonstone_lab import ElfError


class DragonBridgeBuildTests(unittest.TestCase):
    def test_git_blob(self):
        self.assertEqual(git_blob(b"hello\n"),"ce013625030ba8dba906f756967f9e9ca394464a")

    def test_missing(self):
        with tempfile.TemporaryDirectory() as p:
            with self.assertRaises(OSError):
                verified_sources(Path(p))

    def test_unpinned(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p)
            (root/"src").mkdir()
            (root/"src"/"main.cpp").write_text("int main(){}")
            with self.assertRaises(ElfError):
                verified_sources(root)

    def test_symlink(self):
        with tempfile.TemporaryDirectory() as p:
            root=Path(p)
            (root/"src").mkdir()
            (root/"other").write_text("test")
            (root/"src"/"main.cpp").symlink_to(root/"other")
            with self.assertRaises(OSError):
                verified_sources(root)
