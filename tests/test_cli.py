from __future__ import annotations

import unittest

from lottery_tracker.cli import default_backup_path, default_db_path, default_report_path


class RuntimePathTests(unittest.TestCase):
    def test_explicit_database_path_has_priority(self) -> None:
        path = default_db_path(
            {
                "LOTTERY_TRACKER_DB": "/tmp/custom.sqlite3",
                "PLUGIN_DATA": "/tmp/plugin-data",
            }
        )
        self.assertEqual(path, "/tmp/custom.sqlite3")

    def test_plugin_data_contains_all_mutable_outputs(self) -> None:
        environ = {"PLUGIN_DATA": "/tmp/plugin-data"}
        self.assertEqual(
            default_db_path(environ),
            "/tmp/plugin-data/lottery.sqlite3",
        )
        self.assertEqual(
            default_report_path("2026-08-10", environ),
            "/tmp/plugin-data/reports/weekly-2026-08-10.md",
        )
        self.assertEqual(
            default_backup_path("20260813-010203", environ),
            "/tmp/plugin-data/backups/lottery-20260813-010203.sqlite3",
        )

    def test_compatibility_plugin_data_is_supported(self) -> None:
        path = default_db_path({"CLAUDE_PLUGIN_DATA": "/tmp/compat-data"})
        self.assertEqual(path, "/tmp/compat-data/lottery.sqlite3")

    def test_source_checkout_uses_local_directories(self) -> None:
        self.assertEqual(default_db_path({}), "data/lottery.sqlite3")
        self.assertEqual(
            default_report_path("2026-08-10", {}),
            "reports/weekly-2026-08-10.md",
        )
        self.assertEqual(
            default_backup_path("20260813-010203", {}),
            "backups/lottery-20260813-010203.sqlite3",
        )


if __name__ == "__main__":
    unittest.main()
