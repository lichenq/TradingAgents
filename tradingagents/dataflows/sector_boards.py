"""Industry board snapshots and sector name resolution (no agents/langchain deps)."""

from __future__ import annotations

import json
import logging
import os
import urllib.request
from typing import Any, Dict, List

from tradingagents.dataflows.config import get_config
from tradingagents.market import normalize_a_share_code

logger = logging.getLogger(__name__)

_BOARDS_CACHE: List[Dict[str, Any]] = []
_SECTOR_INFO_CACHE: Dict[str, str] = {}


def fetch_boards_summary_raw() -> List[Dict[str, Any]]:
    """获取当天全市场行业板块的成交额与涨跌幅快照"""
    global _BOARDS_CACHE
    if _BOARDS_CACHE:
        return _BOARDS_CACHE

    env = os.environ.copy()
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        env.pop(key, None)
    env["NO_PROXY"] = "*"
    env["no_proxy"] = "*"

    url = "https://dang-invest.com/api/market/boards/summary?mode=industry&limit=120"
    try:
        req = urllib.request.Request(url)
        proxy_support = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_support)
        with opener.open(req, timeout=15) as response:
            payload = json.loads(response.read().decode("utf-8"))
            _BOARDS_CACHE = payload.get("data", {}).get("items", [])
            return _BOARDS_CACHE
    except Exception as e:
        logger.warning("Failed to fetch boards summary: %s", e)
        return []


def get_ticker_sector_name(ticker: str) -> str:
    global _SECTOR_INFO_CACHE
    code6 = normalize_a_share_code(ticker)
    if code6 in _SECTOR_INFO_CACHE:
        return _SECTOR_INFO_CACHE[code6]

    from tradingagents.dataflows.sector_queries import fetch_sector_payload

    try:
        payload = fetch_sector_payload(ticker)
        if payload and isinstance(payload, dict):
            ind = (payload.get("industry") or "").strip()
            if ind:
                _SECTOR_INFO_CACHE[code6] = ind
                return ind
    except Exception as e:
        logger.warning("Failed to fetch sector for %s: %s", ticker, e)
    return ""


from tradingagents.dataflows.industry_aliases import TICKER_INDUSTRY_ALIASES


def resolve_sector_alias(raw_sector: str) -> str:
    return TICKER_INDUSTRY_ALIASES.get(raw_sector, raw_sector)


def load_sector_forecast(trade_date: str, results_dir: str) -> Dict[str, Any]:
    try:
        from tradingagents.graph.storage import parse_json_safe, query_sector_rotation

        db_res = query_sector_rotation(results_dir, trade_date)
        if db_res and db_res.get("forecast_json"):
            parsed = parse_json_safe(db_res["forecast_json"])
            if isinstance(parsed, dict):
                return parsed
    except Exception as e:
        logger.warning("sector forecast sqlite: %s", e)

    path = os.path.join(results_dir, "recommendations", "sector_rotation_forecast.json")
    if os.path.isfile(path):
        try:
            from tradingagents.graph.storage import parse_json_safe

            with open(path, "r", encoding="utf-8") as f:
                parsed = parse_json_safe(f.read())
            if isinstance(parsed, dict):
                return parsed
        except Exception:
            pass
    return {}


def sector_forecast_category(ticker: str, trade_date: str) -> str:
    config = get_config()
    results_dir = config.get("results_dir") or "results"
    sector_name = resolve_sector_alias(get_ticker_sector_name(ticker))
    if not sector_name:
        return ""
    forecast = load_sector_forecast(trade_date, results_dir)
    for key, val in forecast.items():
        if not isinstance(val, dict):
            continue
        if key == sector_name or key in sector_name or sector_name in key:
            return str(val.get("category") or "")
    return ""


def sector_turnover_share(sector_name: str) -> float:
    boards = fetch_boards_summary_raw()
    if not boards or not sector_name:
        return 0.0
    total = sum(float(b.get("totalTurnoverYuan") or 0.0) for b in boards)
    if total <= 0:
        return 0.0
    for b in boards:
        label = str(b.get("groupLabel") or "")
        if label == sector_name or (label and (label in sector_name or sector_name in label)):
            return float(b.get("totalTurnoverYuan") or 0.0) / total
    return 0.0
