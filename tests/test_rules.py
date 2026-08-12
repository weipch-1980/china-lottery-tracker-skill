import unittest

from lottery_tracker.rules import (
    dlt_match,
    fixed_prize_amount,
    normalize_issue,
    rule_version,
    ssq_match,
)


class RuleTests(unittest.TestCase):
    def test_issue_normalization(self):
        self.assertEqual(normalize_issue("ssq", "26014"), "2026014")
        self.assertEqual(normalize_issue("dlt", "2026014"), "26014")

    def test_ssq_all_tiers_and_fuyun(self):
        self.assertEqual(ssq_match(6, 1, False), "1")
        self.assertEqual(ssq_match(6, 0, False), "2")
        self.assertEqual(ssq_match(5, 1, False), "3")
        self.assertEqual(ssq_match(5, 0, False), "4")
        self.assertEqual(ssq_match(4, 1, False), "4")
        self.assertEqual(ssq_match(4, 0, False), "5")
        self.assertEqual(ssq_match(3, 1, True), "5")
        self.assertEqual(ssq_match(0, 1, False), "6")
        self.assertEqual(ssq_match(3, 0, True), "FY")
        self.assertIsNone(ssq_match(3, 0, False))

    def test_dlt_2026_tiers(self):
        expected = {
            (5, 2): "1", (5, 1): "2", (5, 0): "3", (4, 2): "3",
            (4, 1): "4", (4, 0): "5", (3, 2): "5", (3, 1): "6",
            (2, 2): "6", (3, 0): "7", (2, 1): "7", (1, 2): "7",
            (0, 2): "7",
        }
        for hits, tier in expected.items():
            self.assertEqual(dlt_match(*hits, "dlt_2026"), tier)

    def test_dlt_legacy_tiers(self):
        expected = {
            (5, 2): "1", (5, 1): "2", (5, 0): "3", (4, 2): "4",
            (4, 1): "5", (3, 2): "6", (4, 0): "7", (3, 1): "8",
            (2, 2): "8", (3, 0): "9", (2, 1): "9", (1, 2): "9",
            (0, 2): "9",
        }
        for hits, tier in expected.items():
            self.assertEqual(dlt_match(*hits, "dlt_2019"), tier)

    def test_rule_boundaries(self):
        self.assertEqual(rule_version("ssq", "2026013"), "ssq_legacy")
        self.assertEqual(rule_version("ssq", "2026014"), "ssq_2026")
        self.assertEqual(rule_version("dlt", "26013"), "dlt_2019")
        self.assertEqual(rule_version("dlt", "26014"), "dlt_2026")

    def test_dlt_fixed_boost(self):
        self.assertEqual(
            fixed_prize_amount(
                "dlt", "3", "dlt_2026", {"boosted_fixed_prizes": False}
            ).base,
            5000,
        )
        self.assertEqual(
            fixed_prize_amount(
                "dlt", "3", "dlt_2026", {"boosted_fixed_prizes": True}
            ).base,
            6666,
        )


if __name__ == "__main__":
    unittest.main()
