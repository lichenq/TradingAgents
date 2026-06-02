"""Structured detection of state-backed / national industrial fund holder events."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

# Shareholder name fragments (longest first for greedy match)
NATIONAL_HOLDER_PATTERNS: List[tuple[str, str]] = [
    ("国家集成电路产业投资基金股份有限公司", "大基金"),
    ("国家集成电路产业投资基金", "大基金"),
    ("国家大基金", "大基金"),
    ("大基金", "大基金"),
    ("中国证券金融股份有限公司", "证金"),
    ("中央汇金", "汇金"),
    ("全国社会保障基金", "社保"),
    ("社保基金", "社保"),
    ("国家大基金", "大基金"),
]

REDUCTION_KW = ("减持", "减持计划", "减持进展", "持股比例降至", "持仓比例降至", "清仓")
INCREASE_KW = ("增持", "增持计划", "举牌")
PLANNED_EXIT_KW = ("减持计划", "预披露", "预先披露", "计划减持")


@dataclass
class NationalHolderEvent:
    holder_label: str
    holder_type: str
    direction: str  # reduce | increase | unknown
    is_planned_exit: bool
    title: str
    published_at: str = ""
    pct_after: Optional[float] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "holder_label": self.holder_label,
            "holder_type": self.holder_type,
            "direction": self.direction,
            "is_planned_exit": self.is_planned_exit,
            "title": self.title,
            "published_at": self.published_at,
            "pct_after": self.pct_after,
        }


def _match_holder(text: str) -> Optional[tuple[str, str]]:
    for pattern, label in NATIONAL_HOLDER_PATTERNS:
        if pattern in text:
            return pattern, label
    return None


def _parse_pct_after(text: str) -> Optional[float]:
    m = re.search(r"持股比例?(?:降至|降为|下降至)?\s*(\d+(?:\.\d+)?)\s*%", text)
    if m:
        try:
            return float(m.group(1))
        except ValueError:
            return None
    return None


def _direction_from_text(text: str) -> str:
    if any(k in text for k in REDUCTION_KW):
        return "reduce"
    if any(k in text for k in INCREASE_KW):
        return "increase"
    return "unknown"


def parse_national_holder_items(items: List[Dict[str, Any]]) -> List[NationalHolderEvent]:
    """Parse holder_change news rows into structured national-fund events."""
    events: List[NationalHolderEvent] = []
    seen_titles: set[str] = set()

    for item in items or []:
        if not isinstance(item, dict):
            continue
        title = str(
            item.get("新闻标题")
            or item.get("title")
            or item.get("标题")
            or ""
        ).strip()
        if not title or title in seen_titles:
            continue
        seen_titles.add(title)

        body = str(item.get("新闻内容") or item.get("content") or "")
        blob = f"{title} {body}"
        matched = _match_holder(blob)
        if not matched:
            continue

        _pattern, holder_type = matched
        direction = _direction_from_text(blob)
        if direction == "unknown":
            continue

        published = str(
            item.get("发布时间") or item.get("date") or item.get("时间") or ""
        )
        events.append(
            NationalHolderEvent(
                holder_label=matched[0],
                holder_type=holder_type,
                direction=direction,
                is_planned_exit=any(k in blob for k in PLANNED_EXIT_KW),
                title=title[:200],
                published_at=published,
                pct_after=_parse_pct_after(blob),
            )
        )
    return events


def parse_from_events_payload(payload: Dict[str, Any]) -> List[NationalHolderEvent]:
    """Extract national-holder events from fetch_stock_events JSON."""
    block = payload.get("national_holder")
    if isinstance(block, dict) and block.get("events"):
        raw = block["events"]
        return [
            NationalHolderEvent(
                holder_label=e.get("holder_label", ""),
                holder_type=e.get("holder_type", ""),
                direction=e.get("direction", "unknown"),
                is_planned_exit=bool(e.get("is_planned_exit")),
                title=e.get("title", ""),
                published_at=e.get("published_at", ""),
                pct_after=e.get("pct_after"),
            )
            for e in raw
            if isinstance(e, dict)
        ]

    hc = payload.get("holder_change_buyback") or {}
    items = hc.get("items") if isinstance(hc, dict) else []
    return parse_national_holder_items(items)


def summarize_national_holder(events: List[NationalHolderEvent]) -> Dict[str, Any]:
    reductions = [e for e in events if e.direction == "reduce"]
    increases = [e for e in events if e.direction == "increase"]
    return {
        "has_national_activity": bool(events),
        "reduction_count": len(reductions),
        "increase_count": len(increases),
        "latest_reduction": reductions[0].to_dict() if reductions else None,
        "latest_increase": increases[0].to_dict() if increases else None,
        "events": [e.to_dict() for e in events[:8]],
    }


def format_national_holder_markdown(summary: Dict[str, Any]) -> str:
    if not summary.get("has_national_activity"):
        return ""

    lines = [
        "### 国家队/产业资本持股变动（结构化）",
        "",
        f"- **近期国家队相关事件数**: {len(summary.get('events') or [])}",
        f"- **减持类**: {summary.get('reduction_count', 0)} 条 | **增持类**: {summary.get('increase_count', 0)} 条",
    ]
    lr = summary.get("latest_reduction")
    if lr:
        planned = "（计划内披露）" if lr.get("is_planned_exit") else ""
        pct = lr.get("pct_after")
        pct_s = f"，披露后持股约 {pct}%" if pct is not None else ""
        lines.append(
            f"- **最新减持信号**: [{lr.get('holder_type')}] {lr.get('title', '')[:80]}{pct_s}{planned}"
        )
    li = summary.get("latest_increase")
    if li:
        lines.append(f"- **最新增持信号**: [{li.get('holder_type')}] {li.get('title', '')[:80]}")

    lines.extend(
        [
            "",
            "> **分级纪律（与硬数据联动）**",
            "> - **L1 观察**：仅出现国家队/大基金减持披露（多为计划内退出）→ 不自动降级，供辩论引用。",
            "> - **L2 警戒**：减持 + TTM PE > 40× + 个股近3日主力净流出 → 评级上限 **Hold**。",
            "> - **L3 否决**：减持 + PE > 40× + 所属板块为「拉高诱多派发/主力大举出逃」→ 强制 **Underweight/Sell**。",
        ]
    )
    return "\n".join(lines)
