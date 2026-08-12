import unittest
from unittest.mock import patch

from lottery_tracker.official import fetch_dlt, fetch_ssq


class OfficialParserTests(unittest.TestCase):
    @patch("lottery_tracker.official._get_json")
    def test_dlt_group_rows_do_not_overwrite_basic_prize(self, mocked):
        mocked.return_value = {
            "value": {
                "list": [
                    {
                        "lotteryDrawNum": "26020",
                        "lotteryDrawTime": "2026-02-16",
                        "lotteryDrawResult": "01 02 03 04 05 01 02",
                        "poolBalanceAfterdraw": "900,000,000",
                        "prizeLevelList": [
                            {
                                "group": "101",
                                "prizeLevel": "一等奖",
                                "stakeAmount": "5,000,000",
                                "stakeCount": "2",
                            },
                            {
                                "group": "102",
                                "prizeLevel": "一等奖",
                                "stakeAmount": "4,000,000",
                                "stakeCount": "1",
                            },
                            {
                                "group": "103",
                                "prizeLevel": "一等奖派奖",
                                "stakeAmount": "1,000,000",
                                "stakeCount": "1",
                            },
                            {
                                "group": "301",
                                "prizeLevel": "三等奖",
                                "stakeAmount": "6,666",
                                "stakeCount": "100",
                            },
                        ],
                    }
                ]
            }
        }
        row = fetch_dlt(1)[0]
        tier1 = next(p for p in row["prizes"] if p["tier"] == "1")
        self.assertEqual(tier1["base_amount_yuan"], 5_000_000)
        self.assertEqual(tier1["additional_amount_yuan"], 4_000_000)
        self.assertEqual(len(row["promotion_rows"]), 1)
        self.assertTrue(row["rule_state"]["promotion_review_required"])

    @patch("lottery_tracker.official._get_json")
    def test_ssq_promotion_row_is_separated(self, mocked):
        mocked.return_value = {
            "result": [
                {
                    "code": "2026020",
                    "date": "2026-02-15",
                    "red": "01,02,03,10,20,30",
                    "blue": "16",
                    "poolmoney": "1,600,000,000",
                    "prizegrades": [
                        {"type": "一等奖", "typemoney": "5000000", "typenum": "2"},
                        {"type": "一等奖特别奖", "typemoney": "1000000", "typenum": "1"},
                        {"type": "福运奖", "typemoney": "5", "typenum": "100000"},
                    ],
                }
            ]
        }
        row = fetch_ssq(1)[0]
        self.assertEqual({p["tier"] for p in row["prizes"]}, {"1", "FY"})
        self.assertEqual(len(row["promotion_rows"]), 1)
        self.assertTrue(row["rule_state"]["promotion_review_required"])


if __name__ == "__main__":
    unittest.main()
