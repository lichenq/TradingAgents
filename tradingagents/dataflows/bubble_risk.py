"""Composite bubble / distribution risk score for sectors and tickers."""

from __future__ import annotations

import json
import logging
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Tuple

from tradingagents.dataflows.sector_boards import (
    get_ticker_sector_name,
    load_sector_forecast,
    sector_turnover_share,
)
from tradingagents.dataflows.fund_flow import fetch_raw_fund_flow
from tradingagents.dataflows.national_holder import (
    parse_from_events_payload,
    summarize_national_holder,
)
from tradingagents.dataflows.sector_industry_fund_flow import lookup_industry_flow
from tradingagents.market import normalize_a_share_code

logger = logging.getLogger(__name__)

DISTRIBUTION_CATEGORIES = frozenset(
    {"FOMO_DISTRIBUTION", "SYSTEMIC_LIQUIDATION", "PANIC_EXIT"}
)


@dataclass
class BubbleRiskResult:
    score: float
    level: str  # low | medium | high | critical
    factors: Dict[str, float]
    sector_name: str
    sector_category: str
    blacklist: bool

    def to_dict(self) -> Dict[str, Any]:
        return {
            "score": round(self.score, 2),
            "level": self.level,
            "factors": {k: round(v, 3) for k, v in self.factors.items()},
            "sector_name": self.sector_name,
            "sector_category": self.sector_category,
            "blacklist": self.blacklist,
        }


def _main_flow_3d_yuan(ticker: str) -> Optional[float]:
    raw = fetch_raw_fund_flow(ticker)
    if not raw:
        return None
    klines = raw.get("klines") or []
    total = 0.0
    count = 0
    for line in klines[-3:]:
        parts = str(line).split(",")
        if len(parts) < 2:
            continue
        try:
            total += float(parts[1])
            count += 1
        except ValueError:
            continue
    return total if count else None


def _sector_forecast_entry(forecast: Dict[str, Any], sector_name: str) -> Tuple[str, str]:
    if not forecast or not sector_name:
        return "", "NORMAL"
    for key, val in forecast.items():
        if not isinstance(val, dict):
            continue
        if key == sector_name or key in sector_name or sector_name in key:
            return key, str(val.get("category") or "NORMAL")
    return sector_name, "NORMAL"


def compute_bubble_risk(
    ticker: str,
    trade_date: str,
    config: dict,
    *,
    events_payload: Optional[Dict[str, Any]] = None,
    pe_ttm: Optional[float] = None,
) -> BubbleRiskResult:
    """
    Weighted score 0-100 (higher = more bubble/distribution risk).

    w1 sector main outflow rank (industry API)
    w2 turnover share crowding
    w3 national fund cluster (reduction + high PE)
    w4 sector rotation category (FOMO / liquidation)
    w5 stock 3d main outflow
    """
    sector_name = get_ticker_sector_name(ticker) or ""
    results_dir = config.get("results_dir") or "results"
    forecast = load_sector_forecast(trade_date, results_dir)
    _fc_key, sector_category = _sector_forecast_entry(forecast, sector_name)

    factors: Dict[str, float] = {}

    # Industry-level main flow
    ind_row = lookup_industry_flow(sector_name) if sector_name else None
    if ind_row is not None:
        main_yi = float(ind_row.get("main_net_inflow_yi") or 0.0)
        if main_yi < -3.0:
            factors["industry_main_outflow"] = 25.0
        elif main_yi < -1.0:
            factors["industry_main_outflow"] = 15.0
        elif main_yi > 2.0:
            factors["industry_main_inflow"] = -10.0

    # Turnover crowding (>=4% share ~ high heat)
    share = sector_turnover_share(sector_name)
    if share >= 0.06:
        factors["turnover_crowding"] = 20.0
    elif share >= 0.04:
        factors["turnover_crowding"] = 12.0

    # Sector rotation category
    if sector_category in DISTRIBUTION_CATEGORIES:
        factors["sector_distribution"] = 30.0
    elif sector_category in ("ADV_ACCUMULATION", "QUIET_ACCUMULATION"):
        factors["sector_accumulation"] = -8.0
    elif sector_category == "MOM_INFLOW":
        factors["sector_momentum"] = -5.0

    # National holder + PE
    if events_payload is None:
        from tradingagents.dataflows.a_share_runner import run_script

        code6 = normalize_a_share_code(ticker)
        ok, _raw, events_payload = run_script(
            "fetch_stock_events.py",
            ["--code", code6, "--limit", "20", "--json"],
            timeout=55,
        )
        if not ok:
            events_payload = {}

    nh_events = parse_from_events_payload(events_payload or {})
    nh_sum = summarize_national_holder(nh_events)
    if nh_sum.get("reduction_count", 0) > 0:
        factors["national_reduction"] = 12.0
        if pe_ttm is not None and pe_ttm > 40:
            factors["national_reduction_high_pe"] = 15.0

    # Stock 3d main outflow
    flow3 = _main_flow_3d_yuan(ticker)
    if flow3 is not None:
        if flow3 < -5e8:
            factors["stock_main_outflow_3d"] = 18.0
        elif flow3 < -1e8:
            factors["stock_main_outflow_3d"] = 10.0
        elif flow3 > 2e8:
            factors["stock_main_inflow_3d"] = -6.0

    score = max(0.0, min(100.0, sum(factors.values())))
    if score >= 55:
        level = "critical"
    elif score >= 38:
        level = "high"
    elif score >= 22:
        level = "medium"
    else:
        level = "low"

    blacklist = (
        sector_category in DISTRIBUTION_CATEGORIES
        or score >= 50
        or (factors.get("sector_distribution", 0) >= 25 and factors.get("national_reduction", 0) > 0)
    )

    return BubbleRiskResult(
        score=score,
        level=level,
        factors=factors,
        sector_name=sector_name,
        sector_category=sector_category,
        blacklist=blacklist,
    )


def format_bubble_risk_markdown(result: BubbleRiskResult) -> str:
    lines = [
        "### 泡沫/派发风险评分（量化合成）",
        "",
        f"- **综合得分**: **{result.score:.1f} / 100**（{result.level}）",
        f"- **所属行业**: {result.sector_name or '未知'}",
        f"- **板块轮动分类**: {result.sector_category}",
        f"- **推荐黑名单门禁**: {'是' if result.blacklist else '否'}",
    ]
    if result.factors:
        lines.append("- **因子贡献**:")
        for k, v in sorted(result.factors.items(), key=lambda x: -x[1]):
            lines.append(f"  - `{k}`: {v:+.1f}")
    lines.append("")
    lines.append(
        "> 得分 ≥50 或板块为「拉高诱多派发/主力大举出逃」时，选股管道应降权或剔除该板块成分。"
    )
    return "\n".join(lines)


def load_sector_blacklist(
    trade_date: str,
    config: dict,
    *,
    min_score: float = 50.0,
) -> List[str]:
    """Sector names that should be filtered in recommend --board auto."""
    forecast = load_sector_forecast(trade_date, config.get("results_dir") or "results")
    blocked: List[str] = []
    for name, val in forecast.items():
        if not isinstance(val, dict):
            continue
        cat = str(val.get("category") or "")
        if cat in DISTRIBUTION_CATEGORIES:
            blocked.append(name)
    return list(dict.fromkeys(blocked))
