import unittest
from unittest.mock import patch

from tradingagents.dataflows.bubble_risk import compute_bubble_risk, format_bubble_risk_markdown


class BubbleRiskTests(unittest.TestCase):
    @patch(
        "tradingagents.dataflows.bubble_risk.load_sector_forecast",
        return_value={"半导体": {"category": "FOMO_DISTRIBUTION"}},
    )
    @patch("tradingagents.dataflows.bubble_risk.sector_turnover_share", return_value=0.05)
    @patch("tradingagents.dataflows.bubble_risk.lookup_industry_flow", return_value=None)
    @patch("tradingagents.dataflows.bubble_risk._main_flow_3d_yuan", return_value=-2e8)
    @patch("tradingagents.dataflows.bubble_risk.get_ticker_sector_name", return_value="半导体")
    def test_high_score_with_distribution(self, *_mocks):
        payload = {
            "national_holder": {
                "events": [{"holder_type": "大基金", "direction": "reduce", "title": "减持"}]
            }
        }
        result = compute_bubble_risk(
            "688126",
            "2026-06-02",
            {"results_dir": "results"},
            events_payload=payload,
            pe_ttm=50.0,
        )
        self.assertGreaterEqual(result.score, 38)
        self.assertTrue(result.blacklist)
        md = format_bubble_risk_markdown(result)
        self.assertIn("泡沫", md)


if __name__ == "__main__":
    unittest.main()
