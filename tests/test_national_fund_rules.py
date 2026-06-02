import unittest
from unittest.mock import patch

from tradingagents.agents.utils.national_fund_rules import (
    TIER_L1,
    TIER_L3,
    evaluate_national_fund_tier,
)
from tradingagents.dataflows.bubble_risk import BubbleRiskResult


class NationalFundRulesTests(unittest.TestCase):
    def test_l1_only_reduction(self):
        payload = {
            "national_holder": {
                "events": [
                    {
                        "holder_type": "大基金",
                        "direction": "reduce",
                        "title": "减持计划",
                        "is_planned_exit": True,
                    }
                ]
            }
        }
        tier, _ = evaluate_national_fund_tier(
            "688126",
            pe_ttm=25.0,
            events_payload=payload,
            sector_category="NORMAL",
        )
        self.assertEqual(tier, TIER_L1)

    @patch("tradingagents.agents.utils.national_fund_rules._main_flow_3d_negative", return_value=True)
    def test_l3_veto(self, _mock_flow):
        payload = {
            "national_holder": {
                "events": [{"holder_type": "大基金", "direction": "reduce", "title": "减持"}]
            }
        }
        bubble = BubbleRiskResult(
            score=60,
            level="critical",
            factors={},
            sector_name="半导体",
            sector_category="FOMO_DISTRIBUTION",
            blacklist=True,
        )
        tier, detail = evaluate_national_fund_tier(
            "688126",
            pe_ttm=55.0,
            events_payload=payload,
            bubble=bubble,
            sector_category="FOMO_DISTRIBUTION",
        )
        self.assertEqual(tier, TIER_L3)
        self.assertIn("L3", detail)


if __name__ == "__main__":
    unittest.main()
