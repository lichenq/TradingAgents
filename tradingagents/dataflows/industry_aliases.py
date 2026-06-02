"""Map DangInvest / legacy board labels to EastMoney (akshare) industry names."""

from __future__ import annotations

from typing import Collection, Dict, Optional, Set

# DangInvest groupLabel -> EastMoney akshare 行业 (stock_fund_flow_industry)
DANG_BOARD_TO_EM_INDUSTRY: Dict[str, str] = {
    # --- 高频 / top 市值板块 ---
    "元器件": "元件",
    "电气设备": "电网设备",
    "石油开采": "油气开采及服务",
    "专用机械": "专用设备",
    "化工原料": "化学原料",
    "软件服务": "软件开发",
    "电信运营": "通信服务",
    "汽车配件": "汽车零部件",
    "白酒": "白酒",
    "煤炭开采": "煤炭开采加工",
    "化学制药": "化学制药",
    "家用电器": "白色家电",
    "汽车整车": "汽车整车",
    "IT设备": "计算机设备",
    "医疗保健": "医疗服务",
    "建筑工程": "建筑装饰",
    "新型电力": "电力",
    "生物制药": "生物制品",
    "火力发电": "电力",
    "水力发电": "电力",
    "铜": "工业金属",
    "铝": "工业金属",
    "铅锌": "工业金属",
    "航空": "军工装备",
    "机械基件": "通用设备",
    "电器仪表": "自动化设备",
    "食品": "食品加工制造",
    "互联网": "软件开发",
    "农药化肥": "农化制品",
    "石油加工": "石油加工贸易",
    "中成药": "中药",
    "环境保护": "环境治理",
    "玻璃": "非金属材料",
    "仓储物流": "物流",
    "水运": "港口航运",
    "化纤": "化学纤维",
    "普钢": "钢铁",
    "特种钢": "钢铁",
    "钢加工": "钢铁",
    "运输设备": "轨交设备",
    "船舶": "港口航运",
    "农业综合": "种植业与林业",
    "塑料": "塑料制品",
    "港口": "港口航运",
    "黄金": "贵金属",
    "矿物制品": "非金属材料",
    "陶瓷": "非金属材料",
    "空运": "机场航运",
    "机场": "机场航运",
    "服饰": "服装家纺",
    "广告包装": "包装印刷",
    "铁路": "公路铁路运输",
    "路桥": "公路铁路运输",
    "公路": "公路铁路运输",
    "公共交通": "公路铁路运输",
    "全国地产": "房地产",
    "区域地产": "房地产",
    "园区开发": "房地产",
    "房产服务": "房地产",
    "供气供热": "燃气",
    "影视音像": "影视院线",
    "出版业": "文化传媒",
    "乳制品": "饮料制造",
    "软饮料": "饮料制造",
    "啤酒": "饮料制造",
    "红黄酒": "饮料制造",
    "饲料": "农产品加工",
    "染料涂料": "化学制品",
    "日用化工": "化学制品",
    "其他建材": "建筑材料",
    "水泥": "建筑材料",
    "化工机械": "专用设备",
    "机床制造": "通用设备",
    "纺织机械": "专用设备",
    "轻工机械": "专用设备",
    "农用机械": "专用设备",
    "摩托车": "汽车零部件",
    "纺织": "纺织制造",
    "装修装饰": "建筑装饰",
    "旅游服务": "旅游及酒店",
    "旅游景点": "旅游及酒店",
    "酒店餐饮": "旅游及酒店",
    "商贸代理": "贸易",
    "石油贸易": "贸易",
    "批发业": "贸易",
    "水务": "环境治理",
    "种植业": "种植业与林业",
    "林业": "种植业与林业",
    "橡胶": "橡胶制品",
    "百货": "零售",
    "超市连锁": "零售",
    "商品城": "零售",
    "其他商业": "零售",
    "电器连锁": "零售",
    "综合类": "综合",
    "焦炭加工": "煤炭开采加工",
    "汽车服务": "汽车服务及其他",
    "渔业": "养殖业",
    "文教休闲": "教育",
    # --- 与 sector_boards / cn_valuation 一致的别名 ---
    "券商信托": "证券",
    "通讯行业": "通信设备",
    "通信行业": "通信设备",
    "消费电子": "元件",
    "电机": "电机",
}

# 东财个股行业名 -> Dang 板块名（analyze 侧 ticker 行业字段）
TICKER_INDUSTRY_ALIASES: Dict[str, str] = {
    "券商信托": "证券",
    "通讯行业": "通信设备",
    "通信行业": "通信设备",
    "消费电子": "元器件",
    "电机": "电气设备",
}


def resolve_dang_board_to_em(
    board_label: str,
    available: Collection[str],
) -> Optional[str]:
    """Resolve a DangInvest board label to an EastMoney industry name present in *available*."""
    label = (board_label or "").strip()
    if not label:
        return None

    avail: Set[str] = {str(x).strip() for x in available if x}
    if not avail:
        return None

    if label in avail:
        return label

    mapped = DANG_BOARD_TO_EM_INDUSTRY.get(label)
    if mapped and mapped in avail:
        return mapped

    if mapped:
        hit = _fuzzy_pick(mapped, avail)
        if hit:
            return hit

    ticker_style = TICKER_INDUSTRY_ALIASES.get(label)
    if ticker_style:
        em = DANG_BOARD_TO_EM_INDUSTRY.get(ticker_style) or ticker_style
        if em in avail:
            return em
        hit = _fuzzy_pick(em, avail)
        if hit:
            return hit

    return _fuzzy_pick(label, avail)


def _fuzzy_pick(query: str, available: Set[str]) -> Optional[str]:
    if not query:
        return None
    if query in available:
        return query

    exact_ci = [n for n in available if n.lower() == query.lower()]
    if len(exact_ci) == 1:
        return exact_ci[0]

    contains = [n for n in available if query in n or n in query]
    if contains:
        return max(contains, key=len)

    stripped = query.rstrip("业")
    if stripped and stripped != query:
        contains2 = [n for n in available if stripped in n or n.startswith(stripped)]
        if contains2:
            return max(contains2, key=len)

    return None


def lookup_industry_row(
    board_label: str,
    index: Dict[str, dict],
) -> Optional[dict]:
    """Lookup industry fund-flow row by DangInvest board label."""
    if not index:
        return None
    em_name = resolve_dang_board_to_em(board_label, index.keys())
    if em_name:
        return index.get(em_name)
    return None
