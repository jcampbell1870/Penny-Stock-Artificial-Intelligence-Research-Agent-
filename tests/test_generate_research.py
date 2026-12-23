import importlib.util
import unittest
from pathlib import Path
from unittest.mock import patch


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


class StockCandidateTests(unittest.TestCase):
    def test_reads_rows_from_current_nasdaq_table_response(self):
        rows = [
            {"symbol": f"STK{i}", "lastsale": "$1.00", "volume": "300,000"}
            for i in range(10)
        ]
        with patch.object(research, "fetch_json", return_value={"data": {"table": {"rows": rows}}}):
            candidates = research.get_stock_candidates()

        self.assertEqual(len(candidates), 10)
        self.assertEqual(candidates[0]["ticker"], "STK0")


if __name__ == "__main__":
    unittest.main()
