from __future__ import annotations

import hashlib
import json
import sqlite3
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .rules import dlt_match, rule_version, ssq_match
from .service import json_loads


def _money(value: int | None) -> str:
    return "待核定" if value is None else f"¥{value:,.0f}"


def _week_bounds(day_text: str) -> tuple[date, date]:
    day = date.fromisoformat(day_text)
    start = day - timedelta(days=day.weekday())
    return start, start + timedelta(days=6)


def _recommendation_performance(conn: sqlite3.Connection, start: date, end: date) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT r.*, d.id AS draw_id, d.zone1_json AS draw_zone1_json,
               d.zone2_json AS draw_zone2_json, d.rule_state_json
        FROM recommendations r
        JOIN draws d ON d.game = r.game AND d.issue = r.target_issue
        WHERE d.draw_date BETWEEN ? AND ?
        ORDER BY r.game, r.target_issue, r.rank_no
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    result = []
    for row in rows:
        z1 = set(json.loads(row["zone1_json"]))
        z2 = set(json.loads(row["zone2_json"]))
        d1 = set(json.loads(row["draw_zone1_json"]))
        d2 = set(json.loads(row["draw_zone2_json"]))
        hit1, hit2 = len(z1 & d1), len(z2 & d2)
        if row["game"] == "ssq":
            tier = ssq_match(
                hit1, hit2, json_loads(row["rule_state_json"], {}).get("special_active")
            )
        else:
            tier = dlt_match(hit1, hit2, rule_version("dlt", row["target_issue"]))
        result.append(
            {
                "game": row["game"],
                "issue": row["target_issue"],
                "rank": row["rank_no"],
                "hit": f"{hit1}+{hit2}",
                "tier": tier,
            }
        )
    return result


def generate_weekly_report(
    conn: sqlite3.Connection,
    day_text: str,
    output_path: str | Path | None = None,
) -> str:
    start, end = _week_bounds(day_text)
    purchases = conn.execute(
        """
        SELECT * FROM tickets
        WHERE purchase_date BETWEEN ? AND ?
        ORDER BY purchase_date, id
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    results = conn.execute(
        """
        SELECT t.*, d.draw_date, d.verification_status
        FROM tickets t
        JOIN draws d ON d.game = t.game AND d.issue = t.issue
        WHERE d.draw_date BETWEEN ? AND ?
        ORDER BY d.draw_date, t.id
        """,
        (start.isoformat(), end.isoformat()),
    ).fetchall()
    pending = conn.execute(
        """
        SELECT t.game, t.issue, t.purchase_date, t.computed_cost_yuan,
               t.settlement_status, d.draw_date
        FROM tickets t
        LEFT JOIN draws d ON d.game = t.game AND d.issue = t.issue
        WHERE t.settlement_status <> 'complete'
        ORDER BY t.purchase_date, t.game, t.issue
        """
    ).fetchall()

    spend = sum(int(row["computed_cost_yuan"]) for row in purchases)
    exact_income = sum(
        int(row["total_prize_yuan"] or 0)
        for row in results
        if row["settlement_status"] == "complete"
    )
    provisional_income = sum(
        int(row["total_prize_yuan"] or 0)
        for row in results
        if row["settlement_status"] == "unverified_draw"
    )
    unresolved_results = sum(
        1 for row in results if row["settlement_status"] == "pending_amount"
    )

    breakdown: dict[str, dict[str, int]] = defaultdict(
        lambda: {"purchases": 0, "spend": 0, "result_tickets": 0, "income": 0}
    )
    for row in purchases:
        item = breakdown[row["game"]]
        item["purchases"] += 1
        item["spend"] += int(row["computed_cost_yuan"])
    for row in results:
        item = breakdown[row["game"]]
        item["result_tickets"] += 1
        if row["settlement_status"] == "complete":
            item["income"] += int(row["total_prize_yuan"] or 0)

    cumulative = conn.execute(
        """
        SELECT
          COALESCE(SUM(computed_cost_yuan), 0) AS spend,
          COALESCE(SUM(CASE WHEN settlement_status='complete'
                       THEN total_prize_yuan ELSE 0 END), 0) AS income,
          SUM(CASE WHEN settlement_status <> 'complete' THEN 1 ELSE 0 END) AS pending
        FROM tickets
        """
    ).fetchone()

    rec_perf = _recommendation_performance(conn, start, end)
    hypothetical_wins = [row for row in rec_perf if row["tier"]]

    net = exact_income - spend
    roi = (exact_income / spend - 1) * 100 if spend else None

    lines = [
        f"# 彩票项目周报：{start.isoformat()} 至 {end.isoformat()}",
        "",
        "> 口径：支出按购票日期；兑奖收入按开奖日期。只有 `complete` 状态计入已核验收入。",
        "",
        "## 本周总览",
        "",
        "| 指标 | 数值 |",
        "|---|---:|",
        f"| 本周购票张数 | {len(purchases)} |",
        f"| 本周投注支出 | {_money(spend)} |",
        f"| 本周已核验中奖收入 | {_money(exact_income)} |",
        f"| 本周暂定中奖收入（未计入净收益） | {_money(provisional_income)} |",
        f"| 本周待核定奖金票数 | {unresolved_results} |",
        f"| 本周已核验净额 | {_money(net)} |",
        f"| 本周已核验收益率 | {'—' if roi is None else f'{roi:.2f}%'} |",
        "",
        "## 分游戏",
        "",
        "| 游戏 | 购票张数 | 投注支出 | 开奖票数 | 已核验中奖 |",
        "|---|---:|---:|---:|---:|",
    ]
    for game in ("ssq", "dlt"):
        item = breakdown[game]
        label = "双色球" if game == "ssq" else "超级大乐透"
        lines.append(
            f"| {label} | {item['purchases']} | {_money(item['spend'])} | "
            f"{item['result_tickets']} | {_money(item['income'])} |"
        )

    lines.extend(
        [
            "",
            "## 累计",
            "",
            "| 指标 | 数值 |",
            "|---|---:|",
            f"| 累计投注 | {_money(int(cumulative['spend']))} |",
            f"| 累计已核验中奖 | {_money(int(cumulative['income']))} |",
            f"| 累计已核验净额 | {_money(int(cumulative['income']) - int(cumulative['spend']))} |",
            f"| 当前未完成兑奖核定票数 | {int(cumulative['pending'] or 0)} |",
            "",
            "## 推荐组合回看（仅统计，不计入真实盈亏）",
            "",
        ]
    )
    if rec_perf:
        lines.extend(
            [
                f"- 本周已开奖推荐组合：{len(rec_perf)} 组",
                f"- 出现任一奖级的推荐组合：{len(hypothetical_wins)} 组",
                "- 推荐组合只有在实际购买后才属于真实投注；本节不计入支出或中奖。",
                "",
                "| 游戏 | 期号 | 组次 | 命中（一区+二区） | 理论奖级 |",
                "|---|---|---:|---:|---|",
            ]
        )
        for row in rec_perf:
            label = "双色球" if row["game"] == "ssq" else "大乐透"
            lines.append(
                f"| {label} | {row['issue']} | {row['rank']} | {row['hit']} | "
                f"{row['tier'] or '未中奖'} |"
            )
    else:
        lines.append("- 本周没有已开奖的推荐组合记录。")

    lines.extend(["", "## 待处理", ""])
    if pending:
        lines.extend(
            [
                "| 游戏 | 期号 | 购票日期 | 兑奖截止日 | 金额 | 状态 |",
                "|---|---|---|---|---:|---|",
            ]
        )
        for row in pending[:50]:
            label = "双色球" if row["game"] == "ssq" else "大乐透"
            deadline = (
                (date.fromisoformat(row["draw_date"]) + timedelta(days=60)).isoformat()
                if row["draw_date"] else "待开奖"
            )
            lines.append(
                f"| {label} | {row['issue']} | {row['purchase_date']} | {deadline} | "
                f"{_money(int(row['computed_cost_yuan']))} | {row['settlement_status']} |"
            )
        if len(pending) > 50:
            lines.append(f"\n另有 {len(pending) - 50} 条未显示。")
    else:
        lines.append("- 无。")

    lines.extend(
        [
            "",
            "## 风险提示",
            "",
            "历史频率、遗漏、奇偶、和值等只能用于整理与分散组合，不能预测随机开奖结果。建议预先设置固定娱乐预算，不追损、不借款购彩。",
            "",
        ]
    )
    markdown = "\n".join(lines)
    digest = hashlib.sha256(markdown.encode("utf-8")).hexdigest()
    with conn:
        conn.execute(
            """
            INSERT INTO weekly_reports(week_start, week_end, generated_at, markdown, content_sha256)
            VALUES(?, ?, ?, ?, ?)
            ON CONFLICT(week_start) DO UPDATE SET
              week_end=excluded.week_end,
              generated_at=excluded.generated_at,
              markdown=excluded.markdown,
              content_sha256=excluded.content_sha256
            """,
            (
                start.isoformat(),
                end.isoformat(),
                datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
                markdown,
                digest,
            ),
        )

    if output_path:
        path = Path(output_path)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(markdown, encoding="utf-8")
    return markdown
