from __future__ import annotations

import json
import urllib.parse
import urllib.request
from typing import Any

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131 Safari/537.36"
)

SSQ_API = "https://www.cwl.gov.cn/cwl_admin/front/cwlkj/search/kjxx/findDrawNotice"
DLT_API = "https://webapi.sporttery.cn/gateway/lottery/getHistoryPageListV1.qry"


def _to_int(value: Any) -> int | None:
    if value is None:
        return None
    text = str(value).replace(",", "").replace("元", "").strip()
    if not text or text in {"-", "--", "None"}:
        return None
    try:
        return int(float(text))
    except ValueError:
        return None


def _get_json(url: str, params: dict[str, Any], referer: str) -> dict[str, Any]:
    query = urllib.parse.urlencode(params)
    request = urllib.request.Request(
        f"{url}?{query}",
        headers={
            "User-Agent": USER_AGENT,
            "Referer": referer,
            "Accept": "application/json,text/plain,*/*",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            raw = response.read()
    except Exception as exc:
        raise RuntimeError(
            "官方接口访问失败。可稍后重试，或从官网核对后使用 examples 中的开奖 JSON 手工导入。"
        ) from exc
    try:
        return json.loads(raw.decode("utf-8-sig"))
    except Exception as exc:
        raise RuntimeError("官方接口返回的内容不是有效 JSON") from exc


def _tier_from_text(value: Any) -> str | None:
    text = str(value or "").strip()
    names = {
        "一等奖": "1", "二等奖": "2", "三等奖": "3", "四等奖": "4",
        "五等奖": "5", "六等奖": "6", "七等奖": "7", "八等奖": "8",
        "九等奖": "9", "福运奖": "FY",
    }
    if text in names:
        return names[text]
    for name, tier in names.items():
        if name in text:
            return tier
    digits = "".join(ch for ch in text if ch.isdigit())
    return str(int(digits)) if digits else None


def fetch_ssq(count: int = 30) -> list[dict[str, Any]]:
    data = _get_json(
        SSQ_API,
        {
            "name": "ssq",
            "issueCount": count,
            "issueStart": "",
            "issueEnd": "",
            "dayStart": "",
            "dayEnd": "",
            "pageNo": 1,
            "pageSize": count,
            "week": "",
            "systemType": "PC",
        },
        "https://www.cwl.gov.cn/ygkj/ssq/kjgg/",
    )
    rows = data.get("result") or data.get("value") or []
    if isinstance(rows, dict):
        rows = rows.get("list") or rows.get("result") or []
    result = []
    for item in rows:
        red = [int(x) for x in str(item.get("red", "")).replace(" ", ",").split(",") if x]
        blue = [int(x) for x in str(item.get("blue", "")).replace(" ", ",").split(",") if x]
        prizes = []
        promotion_rows = []
        for prize in item.get("prizegrades") or item.get("prizeGrades") or []:
            label = str(
                prize.get("prizeName")
                or prize.get("type")
                or prize.get("grade")
                or ""
            )
            if any(word in label for word in ("派奖", "特别", "普惠", "活动")):
                promotion_rows.append(prize)
                continue
            tier = _tier_from_text(label)
            if not tier:
                promotion_rows.append(prize)
                continue
            prizes.append(
                {
                    "tier": tier,
                    "tier_name": prize.get("prizeName") or prize.get("type"),
                    "base_amount_yuan": _to_int(
                        prize.get("typemoney")
                        or prize.get("money")
                        or prize.get("stakeAmount")
                    ),
                    "winner_count": _to_int(
                        prize.get("typenum")
                        or prize.get("num")
                        or prize.get("stakeCount")
                    ),
                    "exact": True,
                }
            )
        result.append(
            {
                "game": "ssq",
                "issue": item.get("code") or item.get("issue"),
                "draw_date": str(item.get("date") or item.get("drawTime"))[:10],
                "zone1": red,
                "zone2": blue,
                "sales_yuan": _to_int(item.get("sales") or item.get("salesVolume")),
                "pool_after_yuan": _to_int(
                    item.get("poolmoney") or item.get("poolMoney") or item.get("poolBalance")
                ),
                "prizes": prizes,
                "rule_state": {
                    "promotion_review_required": bool(promotion_rows)
                },
                "promotion_rows": promotion_rows,
                "source_url": SSQ_API,
                "_raw": item,
            }
        )
    if not result:
        raise RuntimeError("双色球官方接口未返回开奖列表")
    return result


def fetch_dlt(count: int = 30) -> list[dict[str, Any]]:
    data = _get_json(
        DLT_API,
        {
            "gameNo": "85",
            "provinceId": "0",
            "pageSize": count,
            "isVerify": "1",
            "pageNo": "1",
            "termLimits": count,
        },
        "https://www.lottery.gov.cn/dlt/",
    )
    value = data.get("value") or {}
    rows = value.get("list") if isinstance(value, dict) else []
    result = []
    for item in rows or []:
        numbers = [
            int(x) for x in str(item.get("lotteryDrawResult", "")).replace(",", " ").split()
        ]
        prizes = []
        promotion_rows = []
        raw_prizes = item.get("prizeLevelList") or item.get("prizeLevels") or []
        for prize in raw_prizes:
            label = (
                prize.get("prizeLevelName")
                or prize.get("prizeLevel")
                or prize.get("awardLevel")
            )
            tier = _tier_from_text(label)
            if not tier:
                continue
            label_text = str(label)
            group = str(prize.get("group") or "")
            is_promotion = (
                any(word in label_text for word in ("派奖", "特别", "活动"))
                or (bool(group) and not group.endswith(("1", "2")))
            )
            if is_promotion:
                promotion_rows.append(prize)
                continue
            is_additional = (
                "追加" in label_text
                or bool(prize.get("isAdditional"))
                or (tier in {"1", "2"} and group.endswith("2"))
            )
            amount = _to_int(
                prize.get("stakeAmount")
                or prize.get("prizeAmount")
                or prize.get("money")
            )
            normalized = next((p for p in prizes if p["tier"] == tier), None)
            if not normalized:
                normalized = {
                    "tier": tier,
                    "tier_name": label_text,
                    "base_amount_yuan": None,
                    "additional_amount_yuan": None,
                    "winner_count": None,
                    "exact": True,
                }
                prizes.append(normalized)
            if is_additional:
                normalized["additional_amount_yuan"] = amount
            else:
                normalized["base_amount_yuan"] = amount
                normalized["winner_count"] = _to_int(
                    prize.get("stakeCount")
                    or prize.get("winnerCount")
                    or prize.get("num")
                )
        result.append(
            {
                "game": "dlt",
                "issue": item.get("lotteryDrawNum"),
                "draw_date": str(item.get("lotteryDrawTime"))[:10],
                "zone1": numbers[:5],
                "zone2": numbers[5:7],
                "sales_yuan": _to_int(
                    item.get("totalSaleAmount") or item.get("lotteryDrawTotalSaleAmount")
                ),
                "pool_after_yuan": _to_int(
                    item.get("poolBalanceAfterdraw")
                    or item.get("poolBalanceAfterDraw")
                    or item.get("poolBalance")
                ),
                "prizes": prizes,
                "rule_state": {
                    "promotion_review_required": bool(promotion_rows)
                },
                "promotion_rows": promotion_rows,
                "source_url": DLT_API,
                "_raw": item,
            }
        )
    if not result:
        raise RuntimeError("大乐透官方接口未返回开奖列表")
    return result
