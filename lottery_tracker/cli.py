from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Mapping

from .db import connect, init_db, integrity_check
from .official import fetch_dlt, fetch_ssq
from .recommendations import generate_recommendations
from .reports import generate_weekly_report
from .service import (
    add_ticket_adjustment,
    backup_database,
    database_status,
    import_draw_file,
    import_ticket_file,
    settle_all,
    settle_issue,
    upsert_draw_data,
)


def plugin_data_dir(environ: Mapping[str, str] | None = None) -> Path | None:
    values = os.environ if environ is None else environ
    raw = values.get("PLUGIN_DATA") or values.get("CLAUDE_PLUGIN_DATA")
    return Path(raw) if raw else None


def default_db_path(environ: Mapping[str, str] | None = None) -> str:
    values = os.environ if environ is None else environ
    explicit = values.get("LOTTERY_TRACKER_DB")
    if explicit:
        return explicit

    data_dir = plugin_data_dir(values)
    if data_dir is not None:
        return str(data_dir / "lottery.sqlite3")

    return "data/lottery.sqlite3"


def default_report_path(date: str, environ: Mapping[str, str] | None = None) -> str:
    data_dir = plugin_data_dir(environ)
    base = data_dir / "reports" if data_dir is not None else Path("reports")
    return str(base / f"weekly-{date}.md")


def default_backup_path(stamp: str, environ: Mapping[str, str] | None = None) -> str:
    data_dir = plugin_data_dir(environ)
    base = data_dir / "backups" if data_dir is not None else Path("backups")
    return str(base / f"lottery-{stamp}.sqlite3")


DEFAULT_DB = default_db_path()


def _print_json(value) -> None:
    print(json.dumps(value, ensure_ascii=False, indent=2))


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="lottery-tracker",
        description="双色球 / 超级大乐透长期购票、兑奖、周报与组合生成工具",
    )
    parser.add_argument("--db", default=DEFAULT_DB, help=f"SQLite 数据库路径，默认 {DEFAULT_DB}")
    sub = parser.add_subparsers(dest="command", required=True)

    sub.add_parser("init", help="初始化独立数据库")

    p = sub.add_parser("import-ticket", help="导入一张结构化投注记录 JSON")
    p.add_argument("file")

    p = sub.add_parser("import-draw", help="导入一期官方开奖 JSON")
    p.add_argument("file")

    p = sub.add_parser("sync", help="从官方接口同步开奖数据")
    p.add_argument("game", choices=["ssq", "dlt"])
    p.add_argument("--count", type=int, default=30)

    p = sub.add_parser("settle", help="兑奖指定期号的所有已录入票")
    p.add_argument("game", choices=["ssq", "dlt"])
    p.add_argument("issue")

    sub.add_parser("settle-all", help="兑奖全部已有开奖数据的待处理票")

    p = sub.add_parser("recommend", help="生成并保存结构分散的随机组合")
    p.add_argument("game", choices=["ssq", "dlt"])
    p.add_argument("issue")
    p.add_argument("--count", type=int, default=5)
    p.add_argument("--seed", type=int)

    p = sub.add_parser("weekly-report", help="生成某周周报；传入该周任意一天")
    p.add_argument("date")
    p.add_argument("--output")

    p = sub.add_parser("add-adjustment", help="录入派奖或临时活动奖金调整")
    p.add_argument("ticket_id", type=int)
    p.add_argument("amount_yuan", type=int)
    p.add_argument("--category", default="promotion")
    p.add_argument("--source-url")
    p.add_argument("--note")
    p.add_argument(
        "--confirmed",
        action="store_true",
        help="已在官方页面人工核对；仅官方域名可标记为已确认",
    )

    sub.add_parser("status", help="查看数据库状态和待处理项目")

    p = sub.add_parser("backup", help="备份 SQLite 数据库")
    p.add_argument("--output")

    sub.add_parser("doctor", help="运行数据库完整性检查")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    conn = connect(args.db)
    init_db(conn)

    try:
        if args.command == "init":
            print(f"数据库已初始化：{Path(args.db).resolve()}")
        elif args.command == "import-ticket":
            ticket_id = import_ticket_file(conn, args.file)
            print(f"投注记录已导入，ticket_id={ticket_id}")
        elif args.command == "import-draw":
            draw_id = import_draw_file(conn, args.file)
            print(f"开奖数据已导入，draw_id={draw_id}")
        elif args.command == "sync":
            rows = fetch_ssq(args.count) if args.game == "ssq" else fetch_dlt(args.count)
            imported = []
            for payload in sorted(rows, key=lambda x: str(x["issue"])):
                raw = payload.pop("_raw", None)
                payload["raw_source_item"] = raw
                imported.append(upsert_draw_data(conn, payload, fetched=True))
            print(f"已从官方接口同步 {len(imported)} 期 {args.game.upper()} 开奖数据")
        elif args.command == "settle":
            _print_json(settle_issue(conn, args.game, args.issue))
        elif args.command == "settle-all":
            _print_json(settle_all(conn))
        elif args.command == "recommend":
            result = generate_recommendations(
                conn,
                args.game,
                args.issue,
                count=args.count,
                seed=args.seed,
            )
            _print_json(result)
            print("\n说明：这些组合只做随机分散，不代表可提高中奖概率。")
        elif args.command == "weekly-report":
            output = args.output or default_report_path(args.date)
            text = generate_weekly_report(conn, args.date, output)
            print(text)
            print(f"\n周报已保存：{Path(output).resolve()}")
        elif args.command == "add-adjustment":
            adjustment_id = add_ticket_adjustment(
                conn,
                args.ticket_id,
                args.amount_yuan,
                category=args.category,
                source_url=args.source_url,
                note=args.note,
                confirmed=args.confirmed,
            )
            print(f"奖金调整已保存，adjustment_id={adjustment_id}")
        elif args.command == "status":
            _print_json(database_status(conn))
        elif args.command == "backup":
            stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
            output = args.output or default_backup_path(stamp)
            path = backup_database(conn, output)
            print(f"备份已创建：{path.resolve()}")
        elif args.command == "doctor":
            result = integrity_check(conn)
            print(f"SQLite integrity_check: {result}")
            return 0 if result == "ok" else 2
        else:
            raise RuntimeError(args.command)
        return 0
    except Exception as exc:
        print(f"错误：{exc}", file=sys.stderr)
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    raise SystemExit(main())
