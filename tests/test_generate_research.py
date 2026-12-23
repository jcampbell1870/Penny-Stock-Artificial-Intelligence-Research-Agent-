import importlib.util
import unittest
from pathlib import Path


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "generate_research.py"
SPEC = importlib.util.spec_from_file_location("generate_research", SCRIPT)
research = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(research)


class ValidateRankingsTests(unittest.TestCase):
    def setUp(self):
        self.stocks = [{"ticker": f"STK{i}", "price_usd": 1.25} for i in range(10)]
        self.crypto = [{"id": f"coin-{i}", "symbol": f"C{i}"} for i in range(10)]
        self.response = {
            "penny_stocks": [
                {"ticker": item["ticker"], "thesis": "Supported by the supplied metrics.", "risks": ["Volatile.", "Liquidity can change."]}
                for item in self.stocks
            ],
            "cryptocurrencies": [
                {"id": item["id"], "thesis": "Supported by the supplied metrics.", "risks": ["Volatile.", "Liquidity can change."]}
                for item in self.crypto
            ],
        }

    def test_merges_exactly_ten_picks_with_source_market_data(self):
        result = research.validate_rankings(self.response, self.stocks, self.crypto)

        self.assertEqual(len(result["penny_stocks"]), 10)
        self.assertEqual(len(result["cryptocurrencies"]), 10)
        self.assertEqual(result["penny_stocks"][0]["price_usd"], 1.25)
        self.assertEqual(result["cryptocurrencies"][0]["label"], "Buy candidate")

    def test_rejects_short_or_unknown_lists(self):
        self.response["penny_stocks"] = self.response["penny_stocks"][:-1]
        with self.assertRaises(RuntimeError):
            research.validate_rankings(self.response, self.stocks, self.crypto)

        self.response["penny_stocks"] = [
            {"ticker": "NOT-SCREENED", "thesis": "Reason.", "risks": ["Risk one.", "Risk two."]}
        ] + [
            {"ticker": item["ticker"], "thesis": "Reason.", "risks": ["Risk one.", "Risk two."]}
            for item in self.stocks[1:]
        ]
        with self.assertRaises(RuntimeError):
            research.validate_rankings(self.response, self.stocks, self.crypto)


if __name__ == "__main__":
    unittest.main()
