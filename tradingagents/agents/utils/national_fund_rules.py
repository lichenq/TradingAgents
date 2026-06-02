"""Three-tier national-fund + bubble risk rating constraints for agents."""

from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

from tradingagents.dataflows.bubble_risk import DISTRIBUTION_CATEGORIES, BubbleRiskResult
from tradingagents.dataflows.fund_flow import fetch_raw_fund_flow
from tradingagents.dataflows.national_holder import (
    parse_from_events_payload,
    summarize_national_holder,
)
from tradingagents.market import normalize_a_share_code

TIER_L1 = "L1"
TIER_L2 = "L2"
TIER_L3 = "L3"
TIER_NONE = "NONE"


def _main_flow_3d_negative(ticker: str) -> bool:
    raw = fetch_raw_fund_flow(ticker)
    if not raw:
        return False
    klines = raw.get("klines") or []
    total = 0.0
    for line in klines[-3:]:
        parts = str(line).split(",")
        if len(parts) < 2:
            continue
        try:
            total += float(parts[1])
        except ValueError:
            continue
    return total < 0


def evaluate_national_fund_tier(
    ticker: str,
    *,
    pe_ttm: Optional[float] = None,
    events_payload: Optional[Dict[str, Any]] = None,
    bubble: Optional[BubbleRiskResult] = None,
    sector_category: str = "",
) -> Tuple[str, str]:
    """
    Returns (tier, instruction_markdown).
    tier in L1/L2/L3/NONE
    """
    if events_payload is None:
        events_payload = {}

    nh = summarize_national_holder(parse_from_events_payload(events_payload))
    has_reduction = nh.get("reduction_count", 0) > 0
    if not has_reduction:
        return TIER_NONE, ""

    high_pe = pe_ttm is not None and pe_ttm > 40
    main_out = _main_flow_3d_negative(ticker)
    cat = sector_category or (bubble.sector_category if bubble else "")
    dist_sector = cat in DISTRIBUTION_CATEGORIES

    if has_reduction and high_pe and dist_sector:
        return (
            TIER_L3,
            (
                "【国家队持股 L3 否决】该股近期有国家队/大基金减持披露，"
                f"TTM PE {pe_ttm:.1f}× > 40，且所属板块轮动分类为 `{cat}`（派发/出逃）。"
                "禁止新建仓，评级上限 **Underweight**，倾向 **Sell**。"
            ),
        )

    if has_reduction and high_pe and main_out:
        return (
            TIER_L2,
            (
                "【国家队持股 L2 警戒】该股有国家队/大基金减持 + TTM PE > 40× + 近3日主力净流出。"
                "评级上限 **Hold**，禁止给出 Buy/Overweight。"
            ),
        )

    return (
        TIER_L1,
        (
            "【国家队持股 L1 观察】近期有国家队/大基金减持披露（多为计划内退出），"
            "未触发 L2/L3 条件。须在辩论中引用具体公告，**不得**仅因减持一词机械降级。"
        ),
    )


def tier_prompt_block(tier: str, detail: str) -> str:
    if tier == TIER_NONE or not detail:
        return ""
    return f"\n=========================================\n{detail}\n=========================================\n"
