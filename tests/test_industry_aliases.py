import unittest

from tradingagents.dataflows.industry_aliases import (
    DANG_BOARD_TO_EM_INDUSTRY,
    lookup_industry_row,
    resolve_dang_board_to_em,
)


class IndustryAliasTests(unittest.TestCase):
    EM = {
        "元件",
        "电网设备",
        "软件开发",
        "白酒",
        "半导体",
        "通信设备",
        "银行",
    }

    def test_explicit_alias(self):
        self.assertEqual(resolve_dang_board_to_em("元器件", self.EM), "元件")
        self.assertEqual(resolve_dang_board_to_em("软件服务", self.EM), "软件开发")
        self.assertEqual(resolve_dang_board_to_em("白酒", self.EM), "白酒")

    def test_exact_match(self):
        self.assertEqual(resolve_dang_board_to_em("半导体", self.EM), "半导体")

    def test_lookup_index(self):
        index = {
            "元件": {"industry": "元件", "main_net_inflow_yi": 1.2},
        }
        row = lookup_industry_row("元器件", index)
        self.assertIsNotNone(row)
        self.assertEqual(row["industry"], "元件")

    def test_mapping_table_has_top_misses(self):
        for dang in ("元器件", "电气设备", "化工原料", "汽车配件", "专用机械"):
            self.assertIn(dang, DANG_BOARD_TO_EM_INDUSTRY)


if __name__ == "__main__":
    unittest.main()
