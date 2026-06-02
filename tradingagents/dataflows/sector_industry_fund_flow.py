"""Industry-board main-force fund flow (EastMoney via a-share-data script)."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

from tradingagents.dataflows.a_share_runner import run_script
from tradingagents.dataflows.industry_aliases import lookup_industry_row, resolve_dang_board_to_em

logger = logging.getLogger(__name__)

_INDUSTRY_CACHE: Dict[str, List[Dict[str, Any]]] = {}


def fetch_industry_fund_flow_rows(*, limit: int = 0) -> List[Dict[str, Any]]:
    """Return industry rows sorted by main inflow. limit=0 → full universe (for name lookup)."""
    cache_key = f"limit:{limit}"
    if cache_key in _INDUSTRY_CACHE:
        return _INDUSTRY_CACHE[cache_key]

    ok, raw, data = run_script(
        "fetch_industry_fund_flow.py",
        ["--limit", str(limit), "--json"],
        timeout=45,
    )
    if not ok or not isinstance(data, dict):
        logger.warning("Industry fund flow fetch failed: %s", raw[:200] if raw else "empty")
        _INDUSTRY_CACHE[cache_key] = []
        return []

    rows = data.get("items") or []
    if isinstance(rows, list):
        _INDUSTRY_CACHE[cache_key] = rows
        return rows
    _INDUSTRY_CACHE[cache_key] = []
    return []


def build_industry_flow_index(rows: List[Dict[str, Any]]) -> Dict[str, Dict[str, Any]]:
    index: Dict[str, Dict[str, Any]] = {}
    for row in rows:
        name = str(row.get("industry") or row.get("name") or "").strip()
        if name:
            index[name] = row
    return index


def lookup_industry_flow(sector_name: str) -> Optional[Dict[str, Any]]:
    """Find industry row by DangInvest board label or EastMoney industry name."""
    if not sector_name:
        return None
    rows = fetch_industry_fund_flow_rows(limit=0)
    index = build_industry_flow_index(rows)
    return lookup_industry_row(sector_name, index)


def format_industry_flow_markdown(sector_name: str) -> str:
    row = lookup_industry_flow(sector_name)
    if not row:
        return ""

    main_yi = float(row.get("main_net_inflow_yi") or 0.0)
    chg = row.get("change_pct")
    chg_s = f"{chg:+.2f}%" if chg is not None else "N/A"
    rank = row.get("rank")
    industry = row.get("industry") or sector_name
    em_resolved = resolve_dang_board_to_em(
        sector_name,
        [industry],
    ) or industry

    sign = "+" if main_yi >= 0 else ""
    lines = [
        f"### 行业板块主力资金（东财行业口径 · {industry}）",
        "",
        f"- **DangInvest/输入板块**: {sector_name}",
        f"- **东财行业映射**: {em_resolved}" + ("" if em_resolved == industry else f" → {industry}"),
        f"- **行业排名（主力净流入）**: {rank if rank is not None else 'N/A'}",
        f"- **板块涨跌幅**: {chg_s}",
        f"- **今日主力净流入**: **{sign}{main_yi:.2f} 亿元**",
        "",
        "> 板块级主力流向以本行业口径为准（sector_rotation 不再拉取个股龙头）。",
    ]
    return "\n".join(lines)


def top_inflow_industries(n: int = 5) -> List[str]:
    rows = fetch_industry_fund_flow_rows(limit=0)
    names: List[str] = []
    for row in rows[:n]:
        name = str(row.get("industry") or row.get("name") or "").strip()
        if name:
            names.append(name)
    return names
