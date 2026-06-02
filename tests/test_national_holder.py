import unittest

from tradingagents.dataflows.national_holder import (
    format_national_holder_markdown,
    parse_national_holder_items,
    summarize_national_holder,
)


class NationalHolderTests(unittest.TestCase):
    def test_parse_reduction_event(self):
        items = [
            {
                "新闻标题": "沪硅产业：股东国家集成电路产业投资基金持股比例降至12.89%",
                "发布时间": "2026-05-28",
            }
        ]
        events = parse_national_holder_items(items)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0].direction, "reduce")
        self.assertEqual(events[0].holder_type, "大基金")
        self.assertAlmostEqual(events[0].pct_after, 12.89)

    def test_format_markdown(self):
        summary = summarize_national_holder(parse_national_holder_items([
            {"新闻标题": "大基金减持中芯国际部分股份", "发布时间": "2026-05-29"},
        ]))
        md = format_national_holder_markdown(summary)
        self.assertIn("国家队", md)
        self.assertIn("L1", md)


if __name__ == "__main__":
    unittest.main()
