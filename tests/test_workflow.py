import tempfile
import unittest
from pathlib import Path

from lottery_tracker.db import connect, init_db
from lottery_tracker.service import add_ticket_adjustment, import_ticket_data, settle_issue, upsert_draw_data


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self.tmp.name) / "test.sqlite3"
        self.conn = connect(self.db_path)
        init_db(self.conn)

    def tearDown(self):
        self.conn.close()
        self.tmp.cleanup()

    def test_ssq_fuyun_settlement(self):
        upsert_draw_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026020",
                "draw_date": "2026-02-15",
                "zone1": [1, 2, 3, 10, 20, 30],
                "zone2": [16],
                "pool_after_yuan": 1_600_000_000,
                "rule_state": {"special_active": True},
                "prizes": [{"tier": "FY", "base_amount_yuan": 5}],
                "source_url": "https://www.cwl.gov.cn/ygkj/kjgg/",
                "verification_status": "official_fetched",
            },
            fetched=True,
        )
        import_ticket_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026020",
                "purchase_date": "2026-02-15",
                "multiplier": 2,
                "bets": [{"red": [1, 2, 3, 4, 5, 6], "blue": [1]}],
            },
        )
        result = settle_issue(self.conn, "ssq", "2026020")
        self.assertEqual(result["total_prize_yuan"], 10)
        self.assertEqual(result["tickets"][0]["tiers"]["FY"], 2)

    def test_dlt_first_prize_additional_multiplier(self):
        upsert_draw_data(
            self.conn,
            {
                "game": "dlt",
                "issue": "26020",
                "draw_date": "2026-02-16",
                "zone1": [1, 2, 3, 4, 5],
                "zone2": [1, 2],
                "pool_after_yuan": 900_000_000,
                "rule_state": {"boosted_fixed_prizes": True},
                "prizes": [
                    {
                        "tier": "1",
                        "base_amount_yuan": 5_000_000,
                        "additional_amount_yuan": 4_000_000,
                    }
                ],
                "source_url": "https://www.lottery.gov.cn/dlt/",
                "verification_status": "official_fetched",
            },
            fetched=True,
        )
        import_ticket_data(
            self.conn,
            {
                "game": "dlt",
                "issue": "26020",
                "purchase_date": "2026-02-16",
                "multiplier": 2,
                "additional": True,
                "bets": [{"front": [1, 2, 3, 4, 5], "back": [1, 2]}],
            },
        )
        result = settle_issue(self.conn, "dlt", "26020")
        self.assertEqual(result["total_prize_yuan"], 18_000_000)

    def test_multiple_ticket_cost_and_multiple_prizes(self):
        ticket_id = import_ticket_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026089",
                "purchase_date": "2026-08-09",
                "multiplier": 1,
                "bets": [{"red": [1, 2, 3, 4, 5, 6, 7], "blue": [8]}],
            },
        )
        row = self.conn.execute(
            "SELECT computed_cost_yuan FROM tickets WHERE id=?", (ticket_id,)
        ).fetchone()
        self.assertEqual(row["computed_cost_yuan"], 14)


    def test_ssq_unknown_special_state_is_not_silently_treated_as_no_win(self):
        upsert_draw_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026080",
                "draw_date": "2026-07-14",
                "zone1": [1, 2, 3, 10, 20, 30],
                "zone2": [16],
                "pool_after_yuan": 500_000_000,
                "prizes": [],
                "source_url": "https://www.cwl.gov.cn/ygkj/kjgg/",
            },
            fetched=False,
        )
        import_ticket_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026080",
                "purchase_date": "2026-07-14",
                "bets": [{"red": [1, 2, 3, 4, 5, 6], "blue": [1]}],
            },
        )
        result = settle_issue(self.conn, "ssq", "2026080")
        self.assertEqual(result["tickets"][0]["status"], "pending_rule_state")
        self.assertIsNone(result["tickets"][0]["prize_yuan"])



    def test_confirmed_promotion_adjustment_is_included(self):
        upsert_draw_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026090",
                "draw_date": "2026-08-11",
                "zone1": [1, 2, 3, 4, 5, 6],
                "zone2": [7],
                "prizes": [{"tier": "6", "base_amount_yuan": 5}],
                "source_url": "https://www.cwl.gov.cn/ygkj/kjgg/",
            },
            fetched=True,
        )
        ticket_id = import_ticket_data(
            self.conn,
            {
                "game": "ssq",
                "issue": "2026090",
                "purchase_date": "2026-08-11",
                "bets": [{"red": [10, 11, 12, 13, 14, 15], "blue": [7]}],
            },
        )
        settle_issue(self.conn, "ssq", "2026090")
        add_ticket_adjustment(
            self.conn,
            ticket_id,
            10,
            source_url="https://www.cwl.gov.cn/c/2026/example.shtml",
            note="官方派奖示例",
            confirmed=True,
        )
        row = self.conn.execute(
            "SELECT total_prize_yuan, settlement_status FROM tickets WHERE id=?",
            (ticket_id,),
        ).fetchone()
        self.assertEqual(row["total_prize_yuan"], 15)
        self.assertEqual(row["settlement_status"], "complete")



if __name__ == "__main__":
    unittest.main()
