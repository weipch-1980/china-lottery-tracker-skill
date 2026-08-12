from __future__ import annotations

import json
import random
import sqlite3
from collections import Counter
from datetime import datetime, timezone
from statistics import quantiles
from typing import Any

from .rules import normalize_game, normalize_issue
from .service import json_dumps

STRATEGY_VERSION = "diversified_random_v1"


def _max_run(numbers: list[int]) -> int:
    best = current = 1
    for prev, cur in zip(numbers, numbers[1:]):
        if cur == prev + 1:
            current += 1
            best = max(best, current)
        else:
            current = 1
    return best


def _thirds_covered(numbers: list[int], maximum: int) -> int:
    cut1 = maximum / 3
    cut2 = maximum * 2 / 3
    buckets = {
        0 if x <= cut1 else 1 if x <= cut2 else 2
        for x in numbers
    }
    return len(buckets)


def _history(conn: sqlite3.Connection, game: str) -> tuple[list[list[int]], list[list[int]], list[set[int]]]:
    draws = conn.execute(
        """
        SELECT zone1_json, zone2_json FROM draws
        WHERE game = ? ORDER BY issue DESC LIMIT 300
        """,
        (game,),
    ).fetchall()
    z1_history = [json.loads(row["zone1_json"]) for row in draws]
    z2_history = [json.loads(row["zone2_json"]) for row in draws]

    bet_rows = conn.execute(
        """
        SELECT b.selection_json
        FROM bets b JOIN tickets t ON t.id = b.ticket_id
        WHERE t.game = ?
        """,
        (game,),
    ).fetchall()
    user_sets: list[set[int]] = []
    for row in bet_rows:
        selection = json.loads(row["selection_json"])
        if selection.get("zone1"):
            user_sets.append(set(selection["zone1"]))
        elif selection.get("zone1_dan") or selection.get("zone1_tuo"):
            user_sets.append(set(selection.get("zone1_dan", [])) | set(selection.get("zone1_tuo", [])))
    return z1_history, z2_history, user_sets


def _sum_bounds(history: list[list[int]], fallback: tuple[int, int]) -> tuple[float, float]:
    sums = sorted(sum(row) for row in history)
    if len(sums) < 20:
        return fallback
    qs = quantiles(sums, n=10, method="inclusive")
    return qs[0], qs[8]


def _score_candidate(
    z1: list[int],
    z2: list[int],
    *,
    game: str,
    z1_history: list[list[int]],
    z2_history: list[list[int]],
    user_sets: list[set[int]],
    already: list[tuple[list[int], list[int]]],
    rng: random.Random,
) -> tuple[float, dict[str, Any]]:
    maximum = 33 if game == "ssq" else 35
    choose = 6 if game == "ssq" else 5
    odd = sum(x % 2 for x in z1)
    preferred_odd = {2, 3, 4} if choose == 6 else {2, 3}
    score = 100.0

    odd_penalty = 0 if odd in preferred_odd else 8
    score -= odd_penalty

    coverage = _thirds_covered(z1, maximum)
    coverage_penalty = 0 if coverage == 3 else 7 if coverage == 2 else 20
    score -= coverage_penalty

    run = _max_run(z1)
    run_penalty = 0 if run <= 2 else 7 * (run - 2)
    score -= run_penalty

    fallback = (45, 155) if game == "ssq" else (35, 145)
    low, high = _sum_bounds(z1_history, fallback)
    total = sum(z1)
    sum_penalty = 0 if low <= total <= high else min(20, abs(total - (low if total < low else high)) / 2)
    score -= sum_penalty

    user_overlap = max((len(set(z1) & old) for old in user_sets), default=0)
    if user_overlap == choose:
        score -= 100
    elif user_overlap >= choose - 1:
        score -= 18
    elif user_overlap >= choose - 2:
        score -= 6

    mutual_overlap = 0
    zone2_repeat = 0
    for old_z1, old_z2 in already:
        mutual_overlap = max(mutual_overlap, len(set(z1) & set(old_z1)))
        zone2_repeat = max(zone2_repeat, len(set(z2) & set(old_z2)))
    if mutual_overlap >= choose - 1:
        score -= 25
    elif mutual_overlap >= choose - 2:
        score -= 8
    score -= zone2_repeat * 4

    # 仅做冷热分散：偏好不过度集中在历史最热或最冷的一端，不用于声称可预测。
    frequency = Counter(x for row in z1_history[:120] for x in row)
    if frequency:
        values = [frequency.get(x, 0) for x in z1]
        spread = max(values) - min(values)
        score -= max(0, spread - 12) * 0.3
    else:
        spread = 0

    score += rng.random() * 2.0
    features = {
        "sum": total,
        "odd_count": odd,
        "thirds_covered": coverage,
        "max_consecutive_run": run,
        "max_overlap_with_user_history": user_overlap,
        "max_overlap_with_other_recommendations": mutual_overlap,
        "historical_frequency_spread": spread,
        "note": "结构分散评分，不代表提高中奖概率",
    }
    return score, features


def generate_recommendations(
    conn: sqlite3.Connection,
    game_value: str,
    target_issue_value: str | int,
    *,
    count: int = 5,
    seed: int | None = None,
    candidate_pool: int = 4000,
) -> list[dict[str, Any]]:
    game = normalize_game(game_value)
    target_issue = normalize_issue(game, target_issue_value)
    if count < 1 or count > 20:
        raise ValueError("推荐组数必须为1-20")
    if seed is None:
        seed = random.SystemRandom().randrange(1, 2**63)
    rng = random.Random(seed)

    z1_history, z2_history, user_sets = _history(conn, game)
    z1_max, z1_choose, z2_max, z2_choose = (
        (33, 6, 16, 1) if game == "ssq" else (35, 5, 12, 2)
    )

    selected: list[tuple[list[int], list[int], float, dict[str, Any]]] = []
    seen: set[tuple[tuple[int, ...], tuple[int, ...]]] = set()
    for _ in range(count):
        best = None
        for _ in range(candidate_pool):
            z1 = sorted(rng.sample(range(1, z1_max + 1), z1_choose))
            z2 = sorted(rng.sample(range(1, z2_max + 1), z2_choose))
            key = (tuple(z1), tuple(z2))
            if key in seen:
                continue
            score, features = _score_candidate(
                z1,
                z2,
                game=game,
                z1_history=z1_history,
                z2_history=z2_history,
                user_sets=user_sets,
                already=[(x[0], x[1]) for x in selected],
                rng=rng,
            )
            if best is None or score > best[2]:
                best = (z1, z2, score, features)
        if best is None:
            raise RuntimeError("无法生成足够多的不同号码")
        selected.append(best)
        seen.add((tuple(best[0]), tuple(best[1])))

    now = datetime.now(timezone.utc).replace(microsecond=0).isoformat()
    with conn:
        conn.execute(
            """
            DELETE FROM recommendations
            WHERE game = ? AND target_issue = ? AND strategy_version = ?
            """,
            (game, target_issue, STRATEGY_VERSION),
        )
        for rank, (z1, z2, score, features) in enumerate(selected, 1):
            conn.execute(
                """
                INSERT INTO recommendations(
                    game, target_issue, generated_at, strategy_version, seed,
                    rank_no, zone1_json, zone2_json, score, features_json
                ) VALUES(?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    game,
                    target_issue,
                    now,
                    STRATEGY_VERSION,
                    seed,
                    rank,
                    json_dumps(z1),
                    json_dumps(z2),
                    score,
                    json_dumps(features),
                ),
            )

    return [
        {
            "rank": rank,
            "zone1": z1,
            "zone2": z2,
            "score": round(score, 2),
            "features": features,
            "seed": seed,
            "strategy_version": STRATEGY_VERSION,
        }
        for rank, (z1, z2, score, features) in enumerate(selected, 1)
    ]
