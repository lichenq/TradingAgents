# tradingagents/agents/utils/market_regime.py
"""Market regime detection — re-exports sector_boards helpers for agent prompts."""

from __future__ import annotations

import logging
from typing import Any, Dict

from tradingagents.dataflows.config import get_config
from tradingagents.dataflows.sector_boards import (
    fetch_boards_summary_raw,
    get_ticker_sector_name,
    load_sector_forecast,
    resolve_sector_alias,
    sector_forecast_category,
)

logger = logging.getLogger(__name__)

# Back-compat re-exports
__all__ = [
    "detect_market_regime",
    "fetch_boards_summary_raw",
    "get_regime_prompt_instructions",
    "get_ticker_sector_name",
]


def _sector_forecast_category(ticker: str, trade_date: str) -> str:
    return sector_forecast_category(ticker, trade_date)


def detect_market_regime(ticker: str, trade_date: str) -> str:
    """通过量化资金流占比与板块轮动预测，动态识别题材环境"""
    config = get_config()

    manual_override = (config.get("position_context_regime") or "").strip().lower()
    if manual_override in ("aggressive", "high_heat"):
        return "HIGH_HEAT_REGIME"
    if manual_override in ("conservative", "defensive"):
        return "DEFENSIVE_REGIME"

    market_profile = (config.get("market_profile") or "us").strip().lower()
    if market_profile not in ("cn", "a", "a_share", "china"):
        return "NORMAL_REGIME"

    raw_sector = get_ticker_sector_name(ticker)
    if not raw_sector:
        return "NORMAL_REGIME"

    sector_name = resolve_sector_alias(raw_sector)
    results_dir = config.get("results_dir") or "results"
    forecast_data = load_sector_forecast(trade_date, results_dir)

    if forecast_data:
        target_fc = None
        for key, val in forecast_data.items():
            if key == sector_name or key in sector_name or sector_name in key:
                target_fc = val
                break
        if target_fc:
            category = target_fc.get("category")
            if category in ("SYSTEMIC_LIQUIDATION", "PANIC_EXIT", "FOMO_DISTRIBUTION"):
                return "DEFENSIVE_REGIME"
            if category in ("ADV_ACCUMULATION", "MOM_INFLOW"):
                return "HIGH_HEAT_REGIME"

    boards = fetch_boards_summary_raw()
    if not boards:
        return "NORMAL_REGIME"

    total_turnover = 0.0
    target_board = None
    for b in boards:
        total_turnover += float(b.get("totalTurnoverYuan") or 0.0)
        if b.get("groupLabel") == sector_name:
            target_board = b
    if not target_board:
        for b in boards:
            label = b.get("groupLabel")
            if label and (label in sector_name or sector_name in label):
                target_board = b
                sector_name = label
                break
    if not target_board:
        return "NORMAL_REGIME"

    sector_chg = float(target_board.get("changePct") or 0.0)
    sector_turnover = float(target_board.get("totalTurnoverYuan") or 0.0)
    turnover_share = sector_turnover / total_turnover if total_turnover > 0 else 0.0

    sorted_by_chg = sorted(
        [b for b in boards if b.get("changePct") is not None],
        key=lambda x: float(x["changePct"]),
        reverse=True,
    )
    top_5_sectors = {b["groupLabel"] for b in sorted_by_chg[:5]}
    is_liquidity_core = turnover_share >= 0.04
    is_momentum_leader = sector_name in top_5_sectors or sector_chg >= 2.0

    if is_liquidity_core or is_momentum_leader:
        return "HIGH_HEAT_REGIME"
    return "DEFENSIVE_REGIME"


def get_regime_prompt_instructions(
    regime: str,
    *,
    ticker: str = "",
    trade_date: str = "",
) -> str:
    distribution_override = ""
    if ticker and trade_date and regime == "HIGH_HEAT_REGIME":
        cat = _sector_forecast_category(ticker, trade_date)
        if cat in ("FOMO_DISTRIBUTION", "SYSTEMIC_LIQUIDATION", "PANIC_EXIT"):
            distribution_override = (
                "\n> **阶段冲突提示**：板块成交额占比偏高，但轮动预测为派发/出逃（"
                f"`{cat}`）。此时 **HIGH_HEAT 不成立**，按防御与派发纪律执行，禁止因「热门」而追高。\n"
            )
            regime = "DEFENSIVE_REGIME"

    if regime == "HIGH_HEAT_REGIME":
        return f"""
=========================================
【当前市场环境：高热度/强资金流题材环境 — 动量阶段】
1. 【偏好倾向】该标的所属行业为当前市场核心资金主战场，流动性充沛；**主力持续净流入**时具有赚钱效应。
2. 【进取型决策弹性】在**板块轮动分类为 MOM_INFLOW / 逆向吸筹**且未见价量背离时，允许对高成长题材给予 30x–60x TTM PE 的合理溢价容忍。重点考察订单转化与资金承接；缩量回踩可支持 Buy/Overweight。
3. 【阶段切换 — 必须识别】若硬数据出现「价涨但主力净流出」或板块分类为 **FOMO_DISTRIBUTION**，则立即从动量阶段切换为**派发阶段**，停止追高。
4. 【防爆安全底线 — 必须坚守】
   - 估值熔断：TTM PE > 80× 且净利增速 < 50% → 一票否决 Underweight/Sell。
   - 严重超买：偏离 30 日均线 > 25% → 禁止建仓。
   - 强制止损：交易计划须含 8%–10% 硬止损。
=========================================
{distribution_override}"""
    if regime == "DEFENSIVE_REGIME":
        return """
=========================================
【当前市场环境：防御型/冷门题材环境】
1. 【偏好倾向】该标的所属板块当前流动性匮乏、缺乏共识。
2. 【保守型决策弹性】系统在评估时必须执行最严苛的“绝对安全边际”审核，死守 TTM PE < 15x、PB 接近 1.0 倍及持续正向经营现金流等防守硬指标。
3. 【防爆安全底线 — 必须坚守】
   - 宁缺毋滥：在没有超级订单、大股东增持或业绩绝对反转证据前，评级上限严格压死在 Hold（不开仓观望），坚决拒绝在非主流板块左侧接飞刀、买入价值陷阱。
=========================================
"""
    return ""
