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
        self.assertEqual(result["penny_stocks"][0]["target_gain_multiple"], 10)
        self.assertEqual(result["penny_stocks"][0]["target_price_usd"], 12.5)
        self.assertEqual(result["cryptocurrencies"][0]["target_gain_multiple"], 1000)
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

    def test_adds_observed_low_liquidity_risk_for_relaxed_stock_screen(self):
        self.stocks[0].update({"volume_shares": 1_000, "approx_dollar_volume": 1_250})

        result = research.validate_rankings(self.response, self.stocks, self.crypto)

        self.assertEqual(len(result["penny_stocks"][0]["risks"]), 3)
        self.assertIn("Low observed trading activity", result["penny_stocks"][0]["risks"][-1])

    def test_flags_stock_when_volume_is_unavailable(self):
        self.stocks[0].update({"volume_shares": None, "approx_dollar_volume": None})

        result = research.validate_rankings(self.response, self.stocks, self.crypto)

        self.assertIn("Trading volume is not available", result["penny_stocks"][0]["risks"][-1])

    def test_adds_observed_low_liquidity_risk_for_crypto(self):
        self.crypto[0]["volume_24h_usd"] = 10_000

        result = research.validate_rankings(self.response, self.stocks, self.crypto)

        self.assertIn("Low observed 24-hour trading volume", result["cryptocurrencies"][0]["risks"][-1])

    def test_builds_results_when_fewer_than_ten_candidates_qualify(self):
        crypto = [{"id": "coin-0", "market_cap_usd": 1_000, "volume_24h_usd": 100}]
        result = research.build_rule_based_rankings(self.stocks[:2], crypto)

        self.assertEqual(len(result["penny_stocks"]), 2)
        self.assertEqual(len(result["cryptocurrencies"]), 1)

    def test_builds_empty_lists_when_no_candidates_qualify(self):
        result = research.build_rule_based_rankings([], [])

        self.assertEqual(result["penny_stocks"], [])
        self.assertEqual(result["cryptocurrencies"], [])


class StockCandidateTests(unittest.TestCase):
    def test_accepts_missing_volume_from_both_nasdaq_response_shapes(self):
        rows = [
            {"symbol": f"STK{i}", "name": f"Stock {i}", "lastsale": "$1.25", "ipoDate": "2026-12-20"}
            for i in range(9)
        ]
        rows.extend(
            [
                {"symbol": "STK9", "name": "Stock 9", "lastsale": "$1.25", "volume": "1,000", "ipoDate": "2026-12-20"},
                {"symbol": "ZERO", "lastsale": "$1.00", "volume": "0", "ipoDate": "2026-12-20"},
                {"symbol": "OVER", "lastsale": "$5.01", "volume": "1,000,000", "ipoDate": "2026-12-20"},
            ]
        )
        ipo_rows = [
            {"proposedTickerSymbol": f"STK{i}", "pricedDate": "12/20/2026"}
            for i in range(10)
        ]
        payloads = [
            {"data": {"priced": ipo_rows}},
            *[{"data": {"priced": []}} for _ in range(6)],
            {"data": {"table": {"rows": rows}}},
            {"data": {"rows": []}},
            {"data": {"rows": []}},
        ]

        with patch.object(research, "fetch_json", side_effect=payloads):
            candidates = research.get_stock_candidates(
                research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)
            )

        self.assertEqual(len(candidates), 10)
        self.assertEqual(sum(item["volume_shares"] is None for item in candidates), 9)
        self.assertEqual(sum(item["approx_dollar_volume"] == 1_250 for item in candidates), 1)
        self.assertTrue(all(item["issue_date"] == "2026-12-20" for item in candidates))
        self.assertTrue(all(item["target_gain_multiple"] == 10 for item in candidates))

    def test_accepts_stocks_at_six_calendar_months_and_reads_the_full_ipo_window(self):
        market_as_of = research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)
        ipo_row = {"proposedTickerSymbol": "SIXMO", "pricedDate": "06/30/2026"}
        months = ("2026-12", "2026-11", "2026-10", "2026-09", "2026-08", "2026-07", "2026-06")
        payloads = [
            {"data": {"priced": [ipo_row] if month == "2026-06" else []}}
            for month in months
        ] + [
            {"data": {"rows": [{"symbol": "SIXMO", "lastsale": "$1.25"}]}},
            {"data": {"rows": []}},
            {"data": {"rows": []}},
        ]

        with patch.object(research, "fetch_json", side_effect=payloads) as fetch_json:
            candidates = research.get_stock_candidates(market_as_of)

        self.assertEqual([item["ticker"] for item in candidates], ["SIXMO"])
        self.assertEqual(candidates[0]["issue_date"], "2026-06-30")
        self.assertEqual(
            [call.args[0].split("date=")[-1] for call in fetch_json.call_args_list[:7]],
            list(months),
        )

    def test_excludes_stocks_older_than_six_months(self):
        market_as_of = research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)

        self.assertTrue(
            research.stock_issuance_is_within_window(
                research.datetime(2026, 6, 30).date(), market_as_of
            )
        )
        self.assertFalse(
            research.stock_issuance_is_within_window(
                research.datetime(2026, 6, 29).date(), market_as_of
            )
        )

    def test_returns_empty_list_if_no_recent_penny_stocks_qualify(self):
        payloads = [{"data": {"priced": []}}] * 7 + [{"data": {"rows": []}}] * 3

        with patch.object(research, "fetch_json", side_effect=payloads):
            candidates = research.get_stock_candidates(
                research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)
            )

        self.assertEqual(candidates, [])


class CryptoCandidateTests(unittest.TestCase):
    def test_accepts_recent_coins_with_positive_volume(self):
        coins = [
            {
                "id": f"coin-{i}",
                "name": f"Coin {i}",
                "symbol": f"c{i}",
                "first_data_at": "2026-12-20T00:00:00Z",
                "quotes": {
                    "USD": {
                        "price": 1,
                        "market_cap": 1_000_000,
                        "volume_24h": 10_000,
                        "percent_change_24h": 2,
                        "percent_change_7d": 3,
                    }
                },
            }
            for i in range(10)
        ]
        coins.extend(
            [
                {
                    "id": "no-volume",
                    "name": "No Volume",
                    "symbol": "novol",
                    "first_data_at": "2026-12-20T00:00:00Z",
                    "quotes": {"USD": {"price": 1, "market_cap": 1_000_000, "volume_24h": 0}},
                },
                {
                    "id": "usd-coin",
                    "name": "USD Coin",
                    "symbol": "usdc",
                    "first_data_at": "2026-12-20T00:00:00Z",
                    "quotes": {"USD": {"price": 1, "market_cap": 1_000_000, "volume_24h": 10_000}},
                },
                {
                    "id": "old-coin",
                    "name": "Old Coin",
                    "symbol": "old",
                    "first_data_at": "2026-11-01T00:00:00Z",
                    "quotes": {"USD": {"price": 1, "market_cap": 1_000_000, "volume_24h": 10_000}},
                },
            ]
        )

        with patch.object(research, "fetch_json", return_value=coins):
            candidates = research.get_crypto_candidates(
                research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)
            )

        self.assertEqual(len(candidates), 10)
        self.assertTrue(all(item["volume_24h_usd"] == 10_000 for item in candidates))
        self.assertTrue(all(item["target_gain_multiple"] == 1000 for item in candidates))
        self.assertTrue(all(item["source"] == "CoinPaprika" for item in candidates))

    def test_returns_empty_list_if_no_coins_have_recent_first_data_date(self):
        coins = [
            {
                "id": "old-coin",
                "symbol": "old",
                "name": "Old Coin",
                "first_data_at": "2026-11-01T00:00:00Z",
                "quotes": {"USD": {"price": 1, "market_cap": 1_000_000, "volume_24h": 10_000}},
            }
        ]

        with patch.object(research, "fetch_json", return_value=coins):
            candidates = research.get_crypto_candidates(
                research.datetime(2026, 12, 30, tzinfo=research.timezone.utc)
            )

        self.assertEqual(candidates, [])


class RuleBasedRankingTests(unittest.TestCase):
    def test_returns_exactly_ten_in_metric_order_without_an_external_model(self):
        stocks = [
            {
                "ticker": f"STK{i}",
                "price_usd": 1,
                "market_cap_usd": 1_000 - i,
                "volume_shares": None,
                "approx_dollar_volume": None,
            }
            for i in range(12)
        ]
        crypto = [
            {
                "id": f"coin-{i}",
                "name": f"Coin {i}",
                "market_cap_usd": 2_000 - i,
                "volume_24h_usd": 500_000 - i,
            }
            for i in range(12)
        ]

        result = research.build_rule_based_rankings(stocks, crypto)

        self.assertEqual(len(result["penny_stocks"]), 10)
        self.assertEqual(len(result["cryptocurrencies"]), 10)
        self.assertEqual(result["penny_stocks"][0]["ticker"], "STK0")
        self.assertEqual(result["cryptocurrencies"][0]["id"], "coin-0")
        self.assertIn("rule-based screen", result["penny_stocks"][0]["thesis"])
        self.assertTrue(
            all(
                any("10x target price" in risk for risk in item["risks"])
                for item in result["penny_stocks"]
            )
        )
        self.assertTrue(
            all(
                any("Trading volume is not available" in risk for risk in item["risks"])
                for item in result["penny_stocks"]
            )
        )


if __name__ == "__main__":
    unittest.main()
