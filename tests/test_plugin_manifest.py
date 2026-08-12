from __future__ import annotations

import json
import unittest
from pathlib import Path

from lottery_tracker import __version__

ROOT = Path(__file__).resolve().parents[1]
PLUGIN_NAME = "china-lottery-tracker"


class PluginManifestTests(unittest.TestCase):
    def test_manifest_matches_package_and_skill(self) -> None:
        manifest = json.loads(
            (ROOT / ".codex-plugin" / "plugin.json").read_text(encoding="utf-8")
        )

        self.assertEqual(manifest["name"], PLUGIN_NAME)
        self.assertEqual(manifest["version"], __version__)
        self.assertEqual(manifest["skills"], "./skills/")
        self.assertTrue((ROOT / "skills" / PLUGIN_NAME / "SKILL.md").is_file())
        self.assertTrue(
            (ROOT / "skills" / PLUGIN_NAME / "agents" / "openai.yaml").is_file()
        )

    def test_marketplace_points_to_repository_root_plugin(self) -> None:
        marketplace = json.loads(
            (ROOT / ".agents" / "plugins" / "marketplace.json").read_text(
                encoding="utf-8"
            )
        )
        entry = marketplace["plugins"][0]

        self.assertEqual(entry["name"], PLUGIN_NAME)
        self.assertEqual(entry["source"]["source"], "url")
        self.assertEqual(
            entry["source"]["url"],
            "https://github.com/weipch-1980/china-lottery-tracker-skill.git",
        )
        self.assertEqual(entry["policy"]["installation"], "AVAILABLE")
        self.assertIn(entry["policy"]["authentication"], {"ON_INSTALL", "ON_USE"})


if __name__ == "__main__":
    unittest.main()
