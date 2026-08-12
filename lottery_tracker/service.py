from __future__ import annotations

import hashlib
import itertools
import json
import sqlite3
from collections import Counter
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from .rules import (
    SSQ_KNOWN_SPECIAL_OFF_ISSUE,
    SSQ_NEW_RULE_ISSUE,
    dlt_match,
    fixed_prize_amount,
    normalize_game,
    normalize_issue,
    rule_version,
    ssq_match,
    tier_name,
    validate_numbers,
)

UTC = timezone.utc
OFFICIAL_DOMAINS = ("cwl.gov.cn", "lottery.gov.cn", "sporttery.cn")


def now_iso() -> str:
    return datetime.now(UTC).replace(microsecond=0).isoformat()


def json_dumps(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def json_loads(value: str | None, default: Any) -> Any:
    if not value:
        return default
    return json.loads(value)


def _sha256(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _parse_int(value: Any) -> int | None:
    if value is None or value == "":
        return None
    if isinstance(value, bool):
        return int(value)
    if isinstance(value, (int, float)):
        return int(value)
    text = str(value).replace(",", "").replace("元", "").strip()
    if not text or text in {"-", "--"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _official_source_status(source_url: str | None, fetched: bool = False) -> str:
    url = (source_url or "").lower()
    if any(domain in url for domain in OFFICIAL_DOMAINS):
        return "official_fetched" if fetched else "official_manual"
    return "unverified"


def _canonical_selection(game: str, raw: dict[str, Any]) -> dict[str, list[int]]:
    if game == "ssq":
        z1 = raw.get("red", raw.get("zone1", []))
        z2 = raw.get("blue", raw.get("zone2", []))
        z1_dan = raw.get("red_dan", raw.get("zone1_dan", []))
        z1_tuo = raw.get("red_tuo", raw.get("zone1_tuo", []))
        z2_dan = []
        z2_tuo = []
        limits = (1, 33, 6, 1, 16, 1)
    else:
        z1 = raw.get("front", raw.get("zone1", []))
        z2 = raw.get("back", raw.get("zone2", []))
        z1_dan = raw.get("front_dan", raw.get("zone1_dan", []))
        z1_tuo = raw.get("front_tuo", raw.get("zone1_tuo", []))
        z2_dan = raw.get("back_dan", raw.get("zone2_dan", []))
        z2_tuo = raw.get("back_tuo", raw.get("zone2_tuo", []))
        limits = (1, 35, 5, 1, 12, 2)

    z1_low, z1_high, z1_choose, z2_low, z2_high, z2_choose = limits

    has_dan = bool(z1_dan or z1_tuo or z2_dan or z2_tuo)
    if has_dan:
        z1_dan = validate_numbers(z1_dan, z1_low, z1_high, "一区胆码") if z1_dan else []
        z1_tuo = validate_numbers(z1_tuo, z1_low, z1_high, "一区拖码") if z1_tuo else []
        z2_dan = validate_numbers(z2_dan, z2_low, z2_high, "二区胆码") if z2_dan else []
        z2_tuo = validate_numbers(z2_tuo, z2_low, z2_high, "二区拖码") if z2_tuo else []

        if set(z1_dan) & set(z1_tuo):
            raise ValueError("一区胆码和拖码不能重复")
        if set(z2_dan) & set(z2_tuo):
            raise ValueError("二区胆码和拖码不能重复")
        if len(z1_dan) >= z1_choose:
            raise ValueError("一区胆码数量必须少于单式选号数量")
        if len(z1_dan) + len(z1_tuo) < z1_choose:
            raise ValueError("一区胆码与拖码合计不足")
        if game == "ssq":
            if z2_dan or z2_tuo:
                raise ValueError("双色球不支持蓝球胆拖，请使用 blue 列表")
            z2 = validate_numbers(z2, z2_low, z2_high, "蓝球")
        else:
            if z2_dan or z2_tuo:
                if len(z2_dan) >= z2_choose:
                    raise ValueError("后区胆码数量必须少于2")
                if len(z2_dan) + len(z2_tuo) < z2_choose:
                    raise ValueError("后区胆码与拖码合计不足")
            else:
                z2 = validate_numbers(z2, z2_low, z2_high, "后区")
    else:
        z1 = validate_numbers(z1, z1_low, z1_high, "一区号码")
        z2 = validate_numbers(z2, z2_low, z2_high, "二区号码")
        if len(z1) < z1_choose or len(z2) < z2_choose:
            raise ValueError("复式号码数量不能少于单式选号数量")

    selection = {
        "zone1": z1 if not (z1_dan or z1_tuo) else [],
        "zone2": z2 if not (z2_dan or z2_tuo) else [],
        "zone1_dan": z1_dan,
        "zone1_tuo": z1_tuo,
        "zone2_dan": z2_dan,
        "zone2_tuo": z2_tuo,
    }
    return selection


def _zone_combinations(
    all_numbers: list[int],
    dan: list[int],
    tuo: list[int],
    choose: int,
) -> Iterable[tuple[int, ...]]:
    if dan or tuo:
        remaining = choose - len(dan)
        for combo in itertools.combinations(tuo, remaining):
            yield tuple(sorted((*dan, *combo)))
    else:
        yield from itertools.combinations(all_numbers, choose)


def expand_selection(game: str, selection: dict[str, list[int]]) -> Iterable[tuple[tuple[int, ...], tuple[int, ...]]]:
    z1_choose, z2_choose = (6, 1) if game == "ssq" else (5, 2)
    z1_combos = list(
        _zone_combinations(
            selection["zone1"],
            selection["zone1_dan"],
            selection["zone1_tuo"],
            z1_choose,
        )
    )
    z2_combos = list(
        _zone_combinations(
            selection["zone2"],
            selection["zone2_dan"],
            selection["zone2_tuo"],
            z2_choose,
        )
    )
    for z1 in z1_combos:
        for z2 in z2_combos:
            yield z1, z2


def atomic_count(game: str, selection: dict[str, list[int]]) -> int:
    return sum(1 for _ in expand_selection(game, selection))


def import_ticket_data(
    conn: sqlite3.Connection,
    payload: dict[str, Any],
    *,
    source_path: str | None = None,
    source_bytes: bytes | None = None,
) -> int:
    raw_bytes = source_bytes if source_bytes is not None else json_dumps(payload).encode("utf-8")
    digest = _sha256(raw_bytes)
    existing = conn.execute("SELECT id FROM imports WHERE sha256 = ?", (digest,)).fetchone()
    if existing:
        raise ValueError(f"该文件已导入，import_id={existing['id']}")

    game = normalize_game(str(payload["game"]))
    issue = normalize_issue(game, payload["issue"])
    purchase_date = date.fromisoformat(str(payload["purchase_date"])).isoformat()
    multiplier = int(payload.get("multiplier", 1))
    if not 1 <= multiplier <= 99:
        raise ValueError("倍数必须为1-99")
    additional = bool(payload.get("additional", False))
    if game == "ssq" and additional:
        raise ValueError("双色球没有追加投注")
    bets_raw = payload.get("bets")
    if not isinstance(bets_raw, list) or not bets_raw:
        raise ValueError("bets 必须是非空列表")

    selections: list[tuple[dict[str, list[int]], int]] = []
    total_atomic = 0
    for raw in bets_raw:
        selection = _canonical_selection(game, raw)
        count = atomic_count(game, selection)
        selections.append((selection, count))
        total_atomic += count

    unit_cost = 2 + (1 if game == "dlt" and additional else 0)
    computed_cost = total_atomic * unit_cost * multiplier
    supplied_cost = payload.get("ticket_cost_yuan", payload.get("ticket_cost"))
    if supplied_cost is not None and int(supplied_cost) != computed_cost:
        raise ValueError(
            f"票面金额不一致：按号码计算为 {computed_cost} 元，输入为 {supplied_cost} 元"
        )
    max_cost = 30000 if game == "dlt" and additional else 20000
    if computed_cost > max_cost:
        raise ValueError(f"单张票金额 {computed_cost} 元超过规则上限 {max_cost} 元")

    with conn:
        cur = conn.execute(
            """
            INSERT INTO imports(kind, source_path, sha256, imported_at, raw_json)
            VALUES('ticket', ?, ?, ?, ?)
            """,
            (source_path, digest, now_iso(), json_dumps(payload)),
        )
        import_id = int(cur.lastrowid)
        cur = conn.execute(
            """
            INSERT INTO tickets(
                game, issue, purchase_date, ticket_ref, multiplier, additional,
                computed_cost_yuan, source_import_id, source_note, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                game,
                issue,
                purchase_date,
                payload.get("ticket_ref"),
                multiplier,
                int(additional),
                computed_cost,
                import_id,
                payload.get("source_note"),
                now_iso(),
            ),
        )
        ticket_id = int(cur.lastrowid)
        for line_no, (selection, count) in enumerate(selections, 1):
            conn.execute(
                """
                INSERT INTO bets(ticket_id, line_no, selection_json, atomic_count)
                VALUES(?, ?, ?, ?)
                """,
                (ticket_id, line_no, json_dumps(selection), count),
            )
    return ticket_id


def import_ticket_file(conn: sqlite3.Connection, path: str | Path) -> int:
    p = Path(path)
    raw = p.read_bytes()
    payload = json.loads(raw.decode("utf-8-sig"))
    return import_ticket_data(conn, payload, source_path=str(p), source_bytes=raw)


def _normalize_prize_tier(game: str, value: Any) -> str:
    text = str(value).strip()
    mapping = {
        "一等奖": "1", "二等": "2", "二等奖": "2", "三等奖": "3",
        "四等奖": "4", "五等奖": "5", "六等奖": "6", "七等奖": "7",
        "八等奖": "8", "九等奖": "9", "福运奖": "FY", "福运": "FY",
    }
    if text in mapping:
        return mapping[text]
    if text.upper() in {"FY", "FUYUN"}:
        return "FY"
    match = re_digits(text)
    if match:
        return str(int(match))
    raise ValueError(f"无法识别奖级：{value}")


def re_digits(text: str) -> str | None:
    digits = "".join(ch for ch in text if ch.isdigit())
    return digits or None


def derive_rule_state(
    conn: sqlite3.Connection,
    game: str,
    issue: str,
    pool_after_yuan: int | None,
    prizes: list[dict[str, Any]],
    explicit: dict[str, Any] | None = None,
) -> dict[str, Any]:
    state = dict(explicit or {})
    version = rule_version(game, issue)
    state["rule_version"] = version

    previous = conn.execute(
        """
        SELECT issue, pool_after_yuan, rule_state_json
        FROM draws
        WHERE game = ? AND issue < ?
        ORDER BY issue DESC LIMIT 1
        """,
        (game, issue),
    ).fetchone()

    if game == "ssq":
        if "special_active" in state:
            state.setdefault("state_source", "explicit")
            return state
        n = int(issue)
        tiers = {str(p.get("tier", "")).upper() for p in prizes}
        if "FY" in tiers or any(str(p.get("tier_name", "")) == "福运奖" for p in prizes):
            state.update(special_active=True, state_source="official_prize_tier")
        elif n < SSQ_NEW_RULE_ISSUE:
            state.update(special_active=False, state_source="rule_boundary")
        elif n == SSQ_NEW_RULE_ISSUE:
            state.update(special_active=True, state_source="known_transition")
        elif n == SSQ_KNOWN_SPECIAL_OFF_ISSUE:
            state.update(special_active=False, state_source="known_transition")
        elif previous:
            prev_state = json_loads(previous["rule_state_json"], {})
            active = prev_state.get("special_active")
            prev_pool = previous["pool_after_yuan"]
            if active is True and prev_pool is not None and prev_pool < 300_000_000:
                active = False
            elif active is False and prev_pool is not None and prev_pool >= 1_500_000_000:
                active = True
            state.update(special_active=active, state_source="previous_draw_state")
        else:
            state.update(special_active=None, state_source="insufficient_history")
        return state

    if game == "dlt":
        if version == "dlt_2019":
            state.update(boosted_fixed_prizes=False, state_source="legacy_rule")
            return state
        if "boosted_fixed_prizes" in state:
            state.setdefault("state_source", "explicit")
            return state

        prize_amounts = {
            str(p.get("tier")): _parse_int(p.get("base_amount_yuan", p.get("base_amount")))
            for p in prizes
        }
        if prize_amounts.get("3") in {5000, 6666}:
            boosted = prize_amounts["3"] == 6666
            state.update(boosted_fixed_prizes=boosted, state_source="official_prize_amount")
        elif previous and previous["pool_after_yuan"] is not None:
            state.update(
                boosted_fixed_prizes=previous["pool_after_yuan"] >= 800_000_000,
                state_source="previous_draw_pool",
            )
        else:
            state.update(boosted_fixed_prizes=None, state_source="insufficient_history")
        return state

    raise ValueError(game)


def upsert_draw_data(
    conn: sqlite3.Connection,
    payload: dict[str, Any],
    *,
    fetched: bool = False,
    source_path: str | None = None,
    source_bytes: bytes | None = None,
) -> int:
    game = normalize_game(str(payload["game"]))
    issue = normalize_issue(game, payload["issue"])
    draw_date = date.fromisoformat(str(payload["draw_date"])[:10]).isoformat()

    zone1_raw = payload.get("zone1", payload.get("red", payload.get("front")))
    zone2_raw = payload.get("zone2", payload.get("blue", payload.get("back")))
    if game == "ssq":
        zone1 = validate_numbers(zone1_raw, 1, 33, "红球")
        zone2 = validate_numbers(zone2_raw, 1, 16, "蓝球")
        if len(zone1) != 6 or len(zone2) != 1:
            raise ValueError("双色球开奖结果必须为6个红球+1个蓝球")
    else:
        zone1 = validate_numbers(zone1_raw, 1, 35, "前区")
        zone2 = validate_numbers(zone2_raw, 1, 12, "后区")
        if len(zone1) != 5 or len(zone2) != 2:
            raise ValueError("大乐透开奖结果必须为5个前区+2个后区")

    prizes = payload.get("prizes", [])
    normalized_by_tier: dict[str, dict[str, Any]] = {}
    for raw in prizes:
        tier = _normalize_prize_tier(game, raw.get("tier", raw.get("tier_name")))
        candidate = {
            "tier": tier,
            "tier_name": raw.get("tier_name") or tier_name(game, tier),
            "base_amount_yuan": _parse_int(
                raw.get("base_amount_yuan", raw.get("base_amount"))
            ),
            "additional_amount_yuan": _parse_int(
                raw.get("additional_amount_yuan", raw.get("additional_amount"))
            ),
            "winner_count": _parse_int(raw.get("winner_count", raw.get("winners"))),
            "exact": int(bool(raw.get("exact", True))),
            "raw": raw,
        }
        existing = normalized_by_tier.get(tier)
        if existing:
            for key in (
                "base_amount_yuan",
                "additional_amount_yuan",
                "winner_count",
            ):
                old_value = existing.get(key)
                new_value = candidate.get(key)
                if old_value is not None and new_value is not None and old_value != new_value:
                    raise ValueError(
                        f"同一奖级 {tier} 出现冲突值：{key}={old_value}/{new_value}；"
                        "可能混入派奖行，请单独作为调整项处理"
                    )
                if old_value is None and new_value is not None:
                    existing[key] = new_value
            existing["raw"] = {"merged": [existing["raw"], raw]}
        else:
            normalized_by_tier[tier] = candidate
    normalized_prizes = list(normalized_by_tier.values())

    pool_after = _parse_int(payload.get("pool_after_yuan", payload.get("pool_after")))
    state = derive_rule_state(
        conn,
        game,
        issue,
        pool_after,
        normalized_prizes,
        payload.get("rule_state"),
    )
    source_url = payload.get("source_url")
    # 只有程序实际从白名单官方域名抓取时，才标记 official_fetched。
    # 手工 JSON 即使填写该字段，也只会标记为 official_manual 或 unverified。
    verification = _official_source_status(source_url, fetched=fetched)
    raw_json = json_dumps(payload)

    raw_bytes = source_bytes if source_bytes is not None else raw_json.encode("utf-8")
    digest = _sha256(raw_bytes)

    with conn:
        existing_import = conn.execute(
            "SELECT id FROM imports WHERE sha256 = ?", (digest,)
        ).fetchone()
        if not existing_import:
            conn.execute(
                """
                INSERT INTO imports(kind, source_path, sha256, imported_at, raw_json)
                VALUES('draw', ?, ?, ?, ?)
                """,
                (source_path, digest, now_iso(), raw_json),
            )

        conn.execute(
            """
            INSERT INTO draws(
                game, issue, draw_date, zone1_json, zone2_json, sales_yuan,
                pool_after_yuan, rule_state_json, source_url, verification_status,
                raw_json, fetched_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(game, issue) DO UPDATE SET
                draw_date = excluded.draw_date,
                zone1_json = excluded.zone1_json,
                zone2_json = excluded.zone2_json,
                sales_yuan = excluded.sales_yuan,
                pool_after_yuan = excluded.pool_after_yuan,
                rule_state_json = excluded.rule_state_json,
                source_url = excluded.source_url,
                verification_status = excluded.verification_status,
                raw_json = excluded.raw_json,
                fetched_at = excluded.fetched_at
            """,
            (
                game,
                issue,
                draw_date,
                json_dumps(zone1),
                json_dumps(zone2),
                _parse_int(payload.get("sales_yuan", payload.get("sales"))),
                pool_after,
                json_dumps(state),
                source_url,
                verification,
                raw_json,
                now_iso(),
            ),
        )
        draw_id = int(
            conn.execute(
                "SELECT id FROM draws WHERE game = ? AND issue = ?", (game, issue)
            ).fetchone()["id"]
        )
        conn.execute("DELETE FROM draw_prizes WHERE draw_id = ?", (draw_id,))
        for prize in normalized_prizes:
            conn.execute(
                """
                INSERT INTO draw_prizes(
                    draw_id, tier, tier_name, base_amount_yuan,
                    additional_amount_yuan, winner_count, exact, raw_json
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    draw_id,
                    prize["tier"],
                    prize["tier_name"],
                    prize["base_amount_yuan"],
                    prize["additional_amount_yuan"],
                    prize["winner_count"],
                    prize["exact"],
                    json_dumps(prize["raw"]),
                ),
            )
    return draw_id


def import_draw_file(conn: sqlite3.Connection, path: str | Path) -> int:
    p = Path(path)
    raw = p.read_bytes()
    payload = json.loads(raw.decode("utf-8-sig"))
    return upsert_draw_data(
        conn, payload, fetched=False, source_path=str(p), source_bytes=raw
    )


def _resolve_amount(
    conn: sqlite3.Connection,
    draw: sqlite3.Row,
    tier: str,
    ticket_additional: bool,
) -> tuple[int | None, int | None, str]:
    official = conn.execute(
        """
        SELECT base_amount_yuan, additional_amount_yuan, exact
        FROM draw_prizes WHERE draw_id = ? AND tier = ?
        """,
        (draw["id"], tier),
    ).fetchone()
    if official and official["base_amount_yuan"] is not None:
        base = int(official["base_amount_yuan"])
        additional = official["additional_amount_yuan"]
        if ticket_additional and draw["game"] == "dlt" and tier in {"1", "2"}:
            if additional is None:
                additional = base * 80 // 100
            additional = int(additional)
        else:
            additional = 0
        return base, additional, "official_draw_prize"

    state = json_loads(draw["rule_state_json"], {})
    fixed = fixed_prize_amount(
        draw["game"], tier, rule_version(draw["game"], draw["issue"]), state
    )
    base = fixed.base
    additional = 0
    if (
        ticket_additional
        and draw["game"] == "dlt"
        and tier in {"1", "2"}
        and base is not None
    ):
        additional = base * 80 // 100
    return base, additional, fixed.source


def settle_issue(conn: sqlite3.Connection, game_value: str, issue_value: str | int) -> dict[str, Any]:
    game = normalize_game(game_value)
    issue = normalize_issue(game, issue_value)
    draw = conn.execute(
        "SELECT * FROM draws WHERE game = ? AND issue = ?", (game, issue)
    ).fetchone()
    if not draw:
        conn.execute(
            "UPDATE tickets SET settlement_status = 'pending_draw' WHERE game = ? AND issue = ?",
            (game, issue),
        )
        conn.commit()
        raise ValueError(f"尚无 {game.upper()} 第{issue}期官方开奖数据")

    draw_zone1 = set(json.loads(draw["zone1_json"]))
    draw_zone2 = set(json.loads(draw["zone2_json"]))
    state = json_loads(draw["rule_state_json"], {})
    version = rule_version(game, issue)
    tickets = conn.execute(
        "SELECT * FROM tickets WHERE game = ? AND issue = ? ORDER BY id", (game, issue)
    ).fetchall()

    summary = {
        "game": game,
        "issue": issue,
        "ticket_count": len(tickets),
        "total_prize_yuan": 0,
        "known_total_prize_yuan": 0,
        "pending_tickets": 0,
        "tickets": [],
    }

    with conn:
        for ticket in tickets:
            bets = conn.execute(
                "SELECT * FROM bets WHERE ticket_id = ? ORDER BY line_no", (ticket["id"],)
            ).fetchall()
            ticket_total = 0
            pending_amount = False
            pending_rule_state = False
            ticket_tiers: Counter[str] = Counter()
            conn.execute(
                """
                DELETE FROM settlements
                WHERE bet_id IN (SELECT id FROM bets WHERE ticket_id = ?)
                  AND draw_id = ?
                """,
                (ticket["id"], draw["id"]),
            )

            for bet in bets:
                selection = json_loads(bet["selection_json"], {})
                counts: Counter[str] = Counter()
                for z1, z2 in expand_selection(game, selection):
                    hit1 = len(set(z1) & draw_zone1)
                    hit2 = len(set(z2) & draw_zone2)
                    if game == "ssq":
                        special_active = state.get("special_active")
                        if hit1 == 3 and hit2 == 0 and special_active is None:
                            counts["FY?"] += 1
                            continue
                        tier = ssq_match(hit1, hit2, special_active)
                    else:
                        tier = dlt_match(hit1, hit2, version)
                    if tier:
                        counts[tier] += 1

                for tier, wins in sorted(counts.items(), key=lambda item: (item[0] in {"FY", "FY?"}, item[0])):
                    if tier == "FY?":
                        stored_tier = "FY"
                        base, additional, amount_source = 5, 0, "special_state_unknown"
                        total = None
                        status = "pending_rule_state"
                        pending_rule_state = True
                    else:
                        stored_tier = tier
                        base, additional, amount_source = _resolve_amount(
                            conn, draw, tier, bool(ticket["additional"])
                        )
                        total = None
                        if base is not None:
                            total = wins * int(ticket["multiplier"]) * (base + (additional or 0))
                            ticket_total += total
                        else:
                            pending_amount = True

                        if base is None:
                            status = "pending_amount"
                        elif draw["verification_status"] == "official_fetched":
                            status = "exact"
                        else:
                            status = "provisional"

                    conn.execute(
                        """
                        INSERT INTO settlements(
                            bet_id, draw_id, tier, tier_name, atomic_wins, multiplier,
                            base_amount_per_unit_yuan, additional_amount_per_unit_yuan,
                            total_amount_yuan, status, details_json, settled_at
                        ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                        """,
                        (
                            bet["id"],
                            draw["id"],
                            stored_tier,
                            tier_name(game, stored_tier),
                            wins,
                            ticket["multiplier"],
                            base,
                            additional,
                            total,
                            status,
                            json_dumps(
                                {
                                    "amount_source": amount_source,
                                    "rule_version": version,
                                    "rule_state": state,
                                    "draw_verification": draw["verification_status"],
                                }
                            ),
                            now_iso(),
                        ),
                    )
                    ticket_tiers[stored_tier + ("?" if tier == "FY?" else "")] += wins * int(ticket["multiplier"])

            adjustment_rows = conn.execute(
                """
                SELECT category, amount_yuan, verification_status, source_url, note
                FROM ticket_adjustments
                WHERE ticket_id = ? AND (draw_id IS NULL OR draw_id = ?)
                ORDER BY id
                """,
                (ticket["id"], draw["id"]),
            ).fetchall()
            adjustments_total = sum(int(row["amount_yuan"]) for row in adjustment_rows)
            has_unverified_adjustment = any(
                row["verification_status"] != "official_confirmed"
                for row in adjustment_rows
            )
            ticket_total += adjustments_total

            if pending_rule_state:
                ticket_status = "pending_rule_state"
                total_value = None
                summary["pending_tickets"] += 1
            elif pending_amount:
                ticket_status = "pending_amount"
                total_value = None
                summary["pending_tickets"] += 1
            elif (
                draw["verification_status"] == "official_fetched"
                and not has_unverified_adjustment
            ):
                ticket_status = "complete"
                total_value = ticket_total
            else:
                ticket_status = "unverified_draw"
                total_value = ticket_total

            conn.execute(
                """
                UPDATE tickets
                SET settlement_status = ?, total_prize_yuan = ?, settled_at = ?
                WHERE id = ?
                """,
                (ticket_status, total_value, now_iso(), ticket["id"]),
            )
            summary["known_total_prize_yuan"] += ticket_total
            summary["tickets"].append(
                {
                    "ticket_id": ticket["id"],
                    "status": ticket_status,
                    "prize_yuan": total_value,
                    "tiers": dict(ticket_tiers),
                    "adjustments": [dict(row) for row in adjustment_rows],
                }
            )
    summary["total_prize_yuan"] = (
        None if summary["pending_tickets"] else summary["known_total_prize_yuan"]
    )
    return summary


def settle_all(conn: sqlite3.Connection) -> list[dict[str, Any]]:
    rows = conn.execute(
        """
        SELECT DISTINCT t.game, t.issue
        FROM tickets t
        JOIN draws d ON d.game = t.game AND d.issue = t.issue
        WHERE t.settlement_status <> 'complete'
        ORDER BY t.game, t.issue
        """
    ).fetchall()
    return [settle_issue(conn, row["game"], row["issue"]) for row in rows]



def add_ticket_adjustment(
    conn: sqlite3.Connection,
    ticket_id: int,
    amount_yuan: int,
    *,
    category: str = "promotion",
    source_url: str | None = None,
    note: str | None = None,
    confirmed: bool = False,
) -> int:
    ticket = conn.execute(
        "SELECT id, game, issue FROM tickets WHERE id = ?", (int(ticket_id),)
    ).fetchone()
    if not ticket:
        raise ValueError(f"不存在 ticket_id={ticket_id}")
    if int(amount_yuan) == 0:
        raise ValueError("调整金额不能为0")
    draw = conn.execute(
        "SELECT id FROM draws WHERE game = ? AND issue = ?",
        (ticket["game"], ticket["issue"]),
    ).fetchone()
    is_official = any(
        domain in (source_url or "").lower() for domain in OFFICIAL_DOMAINS
    )
    verification = (
        "official_confirmed" if confirmed and is_official else "unverified"
    )
    with conn:
        cur = conn.execute(
            """
            INSERT INTO ticket_adjustments(
                ticket_id, draw_id, category, amount_yuan, source_url,
                verification_status, note, created_at
            ) VALUES(?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                int(ticket_id),
                int(draw["id"]) if draw else None,
                category,
                int(amount_yuan),
                source_url,
                verification,
                note,
                now_iso(),
            ),
        )
        adjustment_id = int(cur.lastrowid)
    if draw:
        settle_issue(conn, ticket["game"], ticket["issue"])
    return adjustment_id


def database_status(conn: sqlite3.Connection) -> dict[str, Any]:
    counts = {}
    for table in (
        "draws", "tickets", "bets", "settlements",
        "ticket_adjustments", "recommendations"
    ):
        counts[table] = int(conn.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    pending = int(
        conn.execute(
            "SELECT COUNT(*) FROM tickets WHERE settlement_status <> 'complete'"
        ).fetchone()[0]
    )
    unresolved = conn.execute(
        """
        SELECT game, issue, settlement_status, COUNT(*) AS count
        FROM tickets
        WHERE settlement_status <> 'complete'
        GROUP BY game, issue, settlement_status
        ORDER BY game, issue
        """
    ).fetchall()
    return {
        "counts": counts,
        "pending_tickets": pending,
        "unresolved": [dict(row) for row in unresolved],
    }


def backup_database(conn: sqlite3.Connection, destination: str | Path) -> Path:
    dest = Path(destination)
    dest.parent.mkdir(parents=True, exist_ok=True)
    target = sqlite3.connect(dest)
    try:
        conn.backup(target)
    finally:
        target.close()
    return dest
