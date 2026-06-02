"""Inject pre-fetched market hard data into debate / decision prompts."""

from __future__ import annotations

import json

from tradingagents.agents.utils.market_regime import detect_market_regime, get_regime_prompt_instructions
from tradingagents.agents.utils.national_fund_rules import evaluate_national_fund_tier, tier_prompt_block
from tradingagents.dataflows.cn_prefetch import get_prefetched
from tradingagents.dataflows.national_holder import summarize_national_holder
from tradingagents.market import normalize_a_share_code

CN_VERIFIED_DATA_RULES = """
【行情硬数据与风险偏好纪律 — 必须遵守】
1. 辩论与投资决策中出现的**股价、市盈率、市净率、同业 PE 对比**只能引用下方「行情硬数据」块中的数字。
2. **禁止**用模型记忆、估算或未在硬数据块出现的口径填写 PE/PB。
3. **禁止**将净利润同比增速（如 +30.50%）当作市盈率（如 30 倍）；增速用 %，市盈率用 ×。
4. 若存在「投资者持仓」块，讨论盈亏、成本与加减仓须引用该块数字，**禁止**编造持仓成本 or 股数。
5. 【国家队/大基金持股 — 三级纪律】（须结合下方硬数据块中的「国家队持股变动」与「泡沫/派发风险」）：
   - **L1 观察**：仅有国家队/大基金减持披露（多为计划内退出）→ **不得**机械降级，须在辩论中引用公告原文。
   - **L2 警戒**：减持 + TTM PE > 40× + 个股近 3 日主力净流出 → 评级上限 **Hold**，禁止 Buy/Overweight。
   - **L3 否决**：减持 + PE > 40× + 所属板块为「拉高诱多派发 / 主力大举出逃 / 恐慌离场」→ 禁止新建仓，上限 **Underweight**，倾向 **Sell**。
6. 【板块资金阶段语义】：高成交占比 ≠ 可无脑追高。若板块处于 **动量流入（MOM_INFLOW）** 可容忍合理溢价；若已出现 **价涨量增但主力净流出（FOMO_DISTRIBUTION）**，则高热度环境让位于派发预警，严格执行减仓/不建仓纪律。
7. 【季节性气候异常防御偏好】：若检测到当前处于 5 月 - 6 月（迎峰度夏前夕），且气象部门发布强拉尼娜/厄尔尼诺等温度异常预警，允许对电力（特别是火电/高分红公用事业）及煤炭开采等高股息防御性资产给予估值溢价，并支持作为大资金流切换的主攻对冲方向，评级可适度放宽至 Buy/Overweight。
8. 所有智能体（多空研究员、交易员、风险控制和投资组合经理）必须仔细阅读并执行下方「当前市场环境」所指导的交易偏好倾向及防爆红线。
"""


def append_verified_market_facts(base_prompt: str, state: dict) -> str:
    block = (state.get("verified_market_facts") or "").strip()
    if not block:
        return base_prompt

    # 动态检测当前题材环境
    ticker = state.get("company_of_interest") or ""
    trade_date = state.get("trade_date") or ""

    regime = detect_market_regime(ticker, trade_date)
    regime_instructions = get_regime_prompt_instructions(regime, ticker=ticker, trade_date=trade_date)

    tier_block = ""
    if ticker:
        code6 = normalize_a_share_code(ticker)
        pe_ttm = _pe_from_prefetch(code6)
        events_payload = _events_json_from_prefetch(code6)
        bubble_json = get_prefetched(f"bubble_risk_json:{code6}")
        sector_category = ""
        if bubble_json:
            try:
                sector_category = json.loads(bubble_json).get("sector_category") or ""
            except json.JSONDecodeError:
                pass
        tier, detail = evaluate_national_fund_tier(
            ticker,
            pe_ttm=pe_ttm,
            events_payload=events_payload,
            sector_category=sector_category,
        )
        tier_block = tier_prompt_block(tier, detail)

    # 将动态检测到的题材偏好与底线规则一并拼接注入
    parts = [base_prompt.rstrip(), CN_VERIFIED_DATA_RULES, regime_instructions, tier_block, block]
    return "\n\n".join(p for p in parts if p and str(p).strip()) + "\n"


def _pe_from_prefetch(code6: str):
    raw = get_prefetched(f"valuation_json:{code6}")
    if not raw:
        return None
    try:
        payload = json.loads(raw)
        pe = (payload.get("primary") or {}).get("pe_ttm")
        return float(pe) if pe is not None else None
    except (json.JSONDecodeError, TypeError, ValueError):
        return None


def _events_json_from_prefetch(code6: str) -> dict:
    raw = get_prefetched(f"events_json:{code6}")
    if raw:
        try:
            return json.loads(raw)
        except json.JSONDecodeError:
            pass
    events_md = get_prefetched(f"events:{code6}") or ""
    nh = summarize_national_holder([])
    if "大基金" in events_md or "国家集成电路" in events_md:
        return {"holder_change_buyback": {"items": [{"新闻标题": events_md[:500]}]}}
    return {}
