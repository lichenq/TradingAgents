#!/usr/bin/env python3
"""
TradingAgents Sector Rotation Forecast — industry-board main-force fund flow.

Uses DangInvest sector summary (change %, turnover) + EastMoney industry fund flow
(akshare via fetch_industry_fund_flow.py). No per-stock leader穿透.
"""

from __future__ import annotations

import json
import os
import sys
import urllib.parse
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from typing import Any, Dict, List, Optional

HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36",
}

BOARDS_SUMMARY_URL = "https://dang-invest.com/api/market/boards/summary"


def _http_get_json(url: str, params: dict = None, timeout: int = 15) -> Optional[dict]:
    env_backup = {}
    for key in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
        if key in os.environ:
            env_backup[key] = os.environ[key]
            del os.environ[key]
    os.environ["NO_PROXY"] = "*"

    query_str = ""
    if params:
        query_str = "?" + urllib.parse.urlencode(params)
    full_url = url + query_str

    try:
        req = urllib.request.Request(full_url, headers=HEADERS)
        proxy_support = urllib.request.ProxyHandler({})
        opener = urllib.request.build_opener(proxy_support)
        with opener.open(req, timeout=timeout) as response:
            return json.loads(response.read().decode("utf-8"))
    except Exception:
        pass
    finally:
        for k, v in env_backup.items():
            os.environ[k] = v
    return None


def get_top_sectors(limit: int = 15) -> List[dict]:
    payload = _http_get_json(
        BOARDS_SUMMARY_URL,
        {"mode": "industry", "limit": limit, "sort": "market_cap_desc"},
    )
    if payload and payload.get("rc") == 0 or payload and "data" in payload:
        data_block = payload.get("data") or {}
        if isinstance(data_block, dict):
            return data_block.get("items") or []
        if isinstance(data_block, list):
            return data_block
    return []


def _build_industry_flow_index(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    from tradingagents.dataflows.sector_industry_fund_flow import build_industry_flow_index

    return build_industry_flow_index(rows)


def _lookup_industry_row(group_key: str, index: Dict[str, Dict[str, Any]]) -> Optional[Dict[str, Any]]:
    from tradingagents.dataflows.industry_aliases import lookup_industry_row

    return lookup_industry_row(group_key, index)


def analyze_sector_rotation(
    sector: dict,
    industry_index: Dict[str, Dict[str, Any]],
    *,
    trade_date: str,
) -> dict:
    """Classify sector using industry main-force flow + board summary only."""
    group_key = sector.get("groupKey") or sector.get("groupLabel") or ""
    if not group_key:
        return {}

    ind_row = _lookup_industry_row(group_key, industry_index)
    if ind_row is None:
        return {}

    main_flow_t0_yi = float(ind_row.get("main_net_inflow_yi") or 0.0)
    # Industry API is T0 snapshot; use same scale for 3d rules with relaxed thresholds
    main_flow_3d_yi = main_flow_t0_yi

    sector_change_pct = float(sector.get("changePct") or ind_row.get("change_pct") or 0.0)
    sector_turnover_yi = float(sector.get("totalTurnoverYuan") or 0.0) / 1e8

    rank = ind_row.get("rank")
    em_industry = str(ind_row.get("industry") or "")
    from tradingagents.dataflows.industry_aliases import resolve_dang_board_to_em

    mapped = resolve_dang_board_to_em(group_key, [em_industry]) if em_industry else group_key
    details = [
        f"东财行业={em_industry}" + (f"（映射自 {group_key}）" if mapped != group_key and mapped != em_industry else ""),
        f"行业口径T0主力={main_flow_t0_yi:+.2f}亿",
        f"东财行业主力排名={rank if rank is not None else 'N/A'}",
    ]

    t0_inflow_density = (main_flow_t0_yi / sector_turnover_yi) if sector_turnover_yi > 0 else 0.0

    category = "NORMAL"
    probability = "Medium"
    confidence_score = 50.0
    action_advice = "Hold & Watch"

    if main_flow_t0_yi > 1.5 and sector_change_pct < -2.0:
        category = "ADV_ACCUMULATION"
        probability = "Very High"
        confidence_score = 90.0
        action_advice = "Strong Buy Candidate (Perfect Pullback Low-Risk Entry)"
    elif main_flow_t0_yi > 2.0 and sector_change_pct >= 0:
        category = "MOM_INFLOW"
        probability = "High"
        confidence_score = 80.0
        action_advice = "Overweight (Follow Strong Main Force Inflow)"
    elif main_flow_t0_yi < -3.0 and sector_change_pct > 1.0:
        category = "FOMO_DISTRIBUTION"
        probability = "Very Low (Danger)"
        confidence_score = 15.0
        action_advice = "Strong Avoid / Profit Taking (High Trap Risk)"
    elif main_flow_t0_yi < -4.0:
        category = "SYSTEMIC_LIQUIDATION"
        probability = "Extremely Low"
        confidence_score = 5.0
        action_advice = "Sell / Avoid (Capital Flight - Do not catch the knife)"
    elif abs(main_flow_t0_yi) < 0.5 and abs(sector_change_pct) < 1.5:
        category = "QUIET_ACCUMULATION"
        probability = "High (Medium-Term)"
        confidence_score = 70.0
        action_advice = "Accumulate (Patience Play - Invisible Institutional Buying)"
    elif main_flow_t0_yi < -1.0 and sector_change_pct < -2.0:
        category = "PANIC_EXIT"
        probability = "Low"
        confidence_score = 25.0
        action_advice = "Avoid (Wait for Selling Pressure to Dry Up)"

    return {
        "sector_name": group_key,
        "change_pct": sector_change_pct,
        "turnover_yi": sector_turnover_yi,
        "main_flow_t0_yi": main_flow_t0_yi,
        "main_flow_3d_yi": main_flow_3d_yi,
        "t0_inflow_density": t0_inflow_density,
        "category": category,
        "probability": probability,
        "confidence": confidence_score,
        "action_advice": action_advice,
        "details": details,
        "trade_date": trade_date,
    }


def generate_rotation_report(results: List[dict]) -> str:
    if not results:
        return "### 行业轮动预测报告\n\n*未获取到足够的板块资金流向数据进行研判。*"

    sorted_results = sorted(results, key=lambda x: x.get("confidence", 50.0), reverse=True)
    trade_date = results[0]["trade_date"] if results else datetime.now().strftime("%Y-%m-%d")

    lines = [
        "# TradingAgents 板块主力资金「下一步」概率推断报告",
        f"- **分析交易日**: `{trade_date}`",
        f"- **量化数据底盘**: DangInvest 行业板块概览 + 东财行业主力净流入（无个股龙头穿透）",
        f"- **生成时间**: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        "",
        "---",
        "",
        "## 主力资金下一步选择：黄金轮动红绿榜",
        "",
        "| 优先级 | 板块名称 | 涨跌幅 | 成交额(亿) | T0主力净额(亿) | 旋转特征分类 | 概率等级 | 核心战术行动建议 |",
        "| :---: | :--- | :---: | :---: | :---: | :--- | :---: | :--- |",
    ]

    for i, r in enumerate(sorted_results):
        chg_sign = "+" if r["change_pct"] >= 0 else ""
        t0_sign = "+" if r["main_flow_t0_yi"] >= 0 else ""
        category_cn = {
            "ADV_ACCUMULATION": "逆向砸盘吸筹 (黄金坑)",
            "MOM_INFLOW": "强趋势资金流入 (主攻)",
            "QUIET_ACCUMULATION": "底部静悄悄建仓",
            "NORMAL": "正常资金震荡",
            "FOMO_DISTRIBUTION": "拉高诱多派发 (陷阱)",
            "PANIC_EXIT": "恐慌多杀多离场",
            "SYSTEMIC_LIQUIDATION": "主力大举出逃",
        }.get(r["category"], r["category"])

        lines.append(
            f"| {i+1} | **{r['sector_name']}** | {chg_sign}{r['change_pct']:.2f}% | "
            f"{r['turnover_yi']:.1f} | {t0_sign}{r['main_flow_t0_yi']:.2f} | {category_cn} | "
            f"**{r['probability']}** | *{r['action_advice']}* |"
        )

    lines.extend([
        "",
        "---",
        "",
        "## 行业口径资金细节",
    ])

    for r in sorted_results:
        lines.append(f"### {r['sector_name']}")
        lines.append(
            f"- 板块总览: 涨跌幅 `{r['change_pct']:+.2f}%`，成交 `{r['turnover_yi']:.2f} 亿`，"
            f"T0主力 `{r['main_flow_t0_yi']:+.2f} 亿`"
        )
        for det in r.get("details") or []:
            lines.append(f"  - {det}")
        lines.append("")

    lines.extend([
        "## 落地使用",
        "1. `recommend --board auto` 会过滤本报告中标记为派发/出逃的板块。",
        "2. 单股 `analyze` 的 `market_regime` 会读取本报告 JSON/SQLite 缓存。",
        "3. 本版仅行业主力 T0 快照，不含龙头 3 日序列；大跌抄底请结合单股 `fund_flow` 预取。",
    ])

    return "\n".join(lines)


def _build_forecast_json(results: List[dict]) -> dict:
    update_time = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    forecast = {}
    for r in results:
        forecast[r["sector_name"]] = {
            "category": r["category"],
            "probability": r["probability"],
            "confidence": r["confidence"],
            "action_advice": r["action_advice"],
            "main_flow_t0_yi": r["main_flow_t0_yi"],
            "main_flow_3d_yi": r["main_flow_3d_yi"],
            "t0_inflow_density": r["t0_inflow_density"],
            "update_time": update_time,
        }
    return forecast


def _write_json_atomic(path: str, data: dict) -> None:
    parent = os.path.dirname(path)
    if parent:
        os.makedirs(parent, exist_ok=True)
    tmp_path = f"{path}.tmp"
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    os.replace(tmp_path, path)


def main() -> None:
    print("正在执行行业板块主力轮动推断（行业口径，无龙头穿透）...", file=sys.stderr)

    trade_date = datetime.now().strftime("%Y-%m-%d")

    sectors = get_top_sectors(limit=15)
    if not sectors:
        print("错误：无法获取行业板块 summary。请检查网络或 DangInvest 接口。", file=sys.stderr)
        sys.exit(1)

    sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..")))
    from tradingagents.dataflows.sector_industry_fund_flow import (
        build_industry_flow_index,
        fetch_industry_fund_flow_rows,
    )

    print("正在拉取东财全行业主力净流入...", file=sys.stderr)
    industry_rows = fetch_industry_fund_flow_rows(limit=0)
    if not industry_rows:
        print("错误：行业主力资金数据为空。请检查 a-share-data / akshare。", file=sys.stderr)
        sys.exit(1)

    industry_index = _build_industry_flow_index(industry_rows)
    print(
        f"已获取 {len(sectors)} 个板块、{len(industry_index)} 个行业资金流条目，开始分类...",
        file=sys.stderr,
    )

    results: List[dict] = []
    with ThreadPoolExecutor(max_workers=8) as executor:
        futures = {
            executor.submit(analyze_sector_rotation, sec, industry_index, trade_date=trade_date): sec
            for sec in sectors
        }
        for future in as_completed(futures):
            sec = futures[future]
            try:
                res = future.result()
                if res:
                    results.append(res)
                    print(
                        f"  ✓ {res['sector_name']}: {res['category']} "
                        f"(T0主力 {res['main_flow_t0_yi']:+.2f}亿)",
                        file=sys.stderr,
                    )
            except Exception as e:
                label = sec.get("groupLabel", "未知")
                print(f"  ✗ {label}: {e}", file=sys.stderr)

    if not results:
        print("错误：未匹配到任何板块的行业资金流（板块名与东财行业名可能不一致）。", file=sys.stderr)
        sys.exit(1)

    report = generate_rotation_report(results)
    print(report)

    json_path = "results/recommendations/sector_rotation_forecast.json"
    forecast_data = _build_forecast_json(results)
    try:
        _write_json_atomic(json_path, forecast_data)
        print(f"  ✓ JSON 已写入 {json_path}", file=sys.stderr)
    except Exception as e:
        print(f"  ✗ 写入 JSON 失败: {e}", file=sys.stderr)

    try:
        results_dir = os.environ.get("TRADINGAGENTS_RESULTS_DIR", "results")
        from tradingagents.graph.storage import save_sector_rotation

        save_sector_rotation(
            results_dir,
            trade_date,
            report,
            json.dumps(forecast_data, ensure_ascii=False, indent=2),
        )
        print(f"  ✓ 已同步 SQLite，trade_date={trade_date}", file=sys.stderr)
    except Exception as e:
        print(f"  ✗ 同步数据库失败: {e}", file=sys.stderr)


if __name__ == "__main__":
    main()
