from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

SSQ_NEW_RULE_ISSUE = 2026014
SSQ_KNOWN_SPECIAL_OFF_ISSUE = 2026076
DLT_NEW_RULE_ISSUE = 26014


@dataclass(frozen=True)
class PrizeAmount:
    base: int | None
    additional: int | None
    source: str


def normalize_game(value: str) -> str:
    game = value.strip().lower()
    aliases = {
        "双色球": "ssq",
        "ssq": "ssq",
        "超级大乐透": "dlt",
        "大乐透": "dlt",
        "dlt": "dlt",
    }
    if game not in aliases:
        raise ValueError(f"不支持的游戏：{value}")
    return aliases[game]


def normalize_issue(game: str, issue: str | int) -> str:
    digits = "".join(ch for ch in str(issue) if ch.isdigit())
    if game == "ssq":
        if len(digits) == 5:
            digits = "20" + digits
        if len(digits) != 7:
            raise ValueError("双色球期号应为7位，例如 2026089")
    elif game == "dlt":
        if len(digits) == 7 and digits.startswith("20"):
            digits = digits[2:]
        if len(digits) != 5:
            raise ValueError("大乐透期号应为5位，例如 26089")
    else:
        raise ValueError(f"不支持的游戏：{game}")
    return digits


def rule_version(game: str, issue: str) -> str:
    n = int(issue)
    if game == "ssq":
        return "ssq_2026" if n >= SSQ_NEW_RULE_ISSUE else "ssq_legacy"
    if game == "dlt":
        return "dlt_2026" if n >= DLT_NEW_RULE_ISSUE else "dlt_2019"
    raise ValueError(game)


def tier_name(game: str, tier: str) -> str:
    if tier == "FY":
        return "福运奖"
    names = {
        "1": "一等奖",
        "2": "二等奖",
        "3": "三等奖",
        "4": "四等奖",
        "5": "五等奖",
        "6": "六等奖",
        "7": "七等奖",
        "8": "八等奖",
        "9": "九等奖",
    }
    return names.get(tier, tier)


def ssq_match(red_hits: int, blue_hit: int, special_active: bool | None) -> str | None:
    if red_hits == 6 and blue_hit == 1:
        return "1"
    if red_hits == 6 and blue_hit == 0:
        return "2"
    if red_hits == 5 and blue_hit == 1:
        return "3"
    if red_hits == 5 or (red_hits == 4 and blue_hit == 1):
        return "4"
    if red_hits == 4 or (red_hits == 3 and blue_hit == 1):
        return "5"
    if blue_hit == 1:
        return "6"
    if special_active is True and red_hits == 3:
        return "FY"
    return None


def dlt_match(front_hits: int, back_hits: int, version: str) -> str | None:
    if version == "dlt_2026":
        mapping = {
            (5, 2): "1",
            (5, 1): "2",
            (5, 0): "3",
            (4, 2): "3",
            (4, 1): "4",
            (4, 0): "5",
            (3, 2): "5",
            (3, 1): "6",
            (2, 2): "6",
            (3, 0): "7",
            (2, 1): "7",
            (1, 2): "7",
            (0, 2): "7",
        }
        return mapping.get((front_hits, back_hits))
    if version == "dlt_2019":
        mapping = {
            (5, 2): "1",
            (5, 1): "2",
            (5, 0): "3",
            (4, 2): "4",
            (4, 1): "5",
            (3, 2): "6",
            (4, 0): "7",
            (3, 1): "8",
            (2, 2): "8",
            (3, 0): "9",
            (2, 1): "9",
            (1, 2): "9",
            (0, 2): "9",
        }
        return mapping.get((front_hits, back_hits))
    raise ValueError(f"未知大乐透规则版本：{version}")


def fixed_prize_amount(
    game: str,
    tier: str,
    version: str,
    rule_state: dict,
) -> PrizeAmount:
    if game == "ssq":
        amounts = {"3": 3000, "4": 200, "5": 10, "6": 5, "FY": 5}
        return PrizeAmount(amounts.get(tier), None, "rule_fixed")

    if game == "dlt" and version == "dlt_2019":
        amounts = {
            "3": 10000,
            "4": 3000,
            "5": 300,
            "6": 200,
            "7": 100,
            "8": 15,
            "9": 5,
        }
        return PrizeAmount(amounts.get(tier), None, "rule_fixed")

    if game == "dlt" and version == "dlt_2026":
        boosted = rule_state.get("boosted_fixed_prizes")
        if boosted is None:
            return PrizeAmount(None, None, "state_unknown")
        normal = {"3": 5000, "4": 300, "5": 150, "6": 15, "7": 5}
        high = {"3": 6666, "4": 380, "5": 200, "6": 18, "7": 7}
        return PrizeAmount((high if boosted else normal).get(tier), None, "rule_fixed")

    return PrizeAmount(None, None, "floating_or_unknown")


def validate_numbers(numbers: Iterable[int], low: int, high: int, label: str) -> list[int]:
    result = sorted(int(x) for x in numbers)
    if not result:
        raise ValueError(f"{label}不能为空")
    if len(set(result)) != len(result):
        raise ValueError(f"{label}存在重复号码")
    if result[0] < low or result[-1] > high:
        raise ValueError(f"{label}号码范围必须为 {low}-{high}")
    return result
