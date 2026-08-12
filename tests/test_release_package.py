from __future__ import annotations

import hashlib
import tempfile
import unittest
from pathlib import Path
from zipfile import ZipFile

from scripts.build_release import PLUGIN_NAME, build_release


class ReleasePackageTests(unittest.TestCase):
    def test_release_contains_plugin_and_skill_files(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            archive, _ = build_release(temp_dir)
            with ZipFile(archive) as bundle:
                names = set(bundle.namelist())

            self.assertIn(f"{PLUGIN_NAME}/.codex-plugin/plugin.json", names)
            self.assertIn(f"{PLUGIN_NAME}/.agents/plugins/marketplace.json", names)
            self.assertIn(
                f"{PLUGIN_NAME}/skills/china-lottery-tracker/SKILL.md",
                names,
            )
            self.assertIn(
                f"{PLUGIN_NAME}/skills/china-lottery-tracker/agents/openai.yaml",
                names,
            )
            self.assertIn(f"{PLUGIN_NAME}/SKILL.md", names)
            self.assertIn(f"{PLUGIN_NAME}/lottery_tracker/cli.py", names)
            self.assertIn(f"{PLUGIN_NAME}/data/.gitkeep", names)

    def test_release_excludes_runtime_data_and_caches(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            archive, _ = build_release(temp_dir)
            with ZipFile(archive) as bundle:
                names = set(bundle.namelist())

            self.assertFalse(any("__pycache__" in name for name in names))
            self.assertFalse(any(name.endswith(".pyc") for name in names))
            self.assertFalse(any(name.endswith(".sqlite3") for name in names))
            self.assertFalse(any(".egg-info/" in name for name in names))

    def test_sha256_sidecar_matches_archive(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            archive, checksum = build_release(temp_dir)
            expected = checksum.read_text(encoding="utf-8").split()[0]
            actual = hashlib.sha256(archive.read_bytes()).hexdigest()
            self.assertEqual(expected, actual)


if __name__ == "__main__":
    unittest.main()
