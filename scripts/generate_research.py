#!/usr/bin/env python3
"""Build an evidence-linked weekly research watchlist from public market data."""

import json
import re
import sys
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import Request, urlopen


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "docs" / "recommendations.json"
NASDAQ_URL = "https://api.nasdaq.com/api/screener/stocks"
COINGECKO_URL = (
    "https://api.coingecko.com/api/v3/coins/markets"
    "?vs_currency=usd&order=market_cap_desc&per_page=250&page=1"
    "&sparkline=false&price_change_percentage=24h%2C7d"
)
COINGECKO_NEW_COINS_URL = "https://api.coingecko.com/api/v3/coins/list/new"
NASDAQ_IPO_CALENDAR_URL = "https://api.nasdaq.com/api/ipo/calendar"
RECENT_ISSUANCE_DAYS = 30
PENNY_STOCK_TARGET_MULTIPLE = 100
CRYPTO_TARGET_MULTIPLE = 1000
EXCLUDED_CRYPTO_SYMBOLS = {
    "usdt", "usdc", "usde", "dai", "fdusd", "usdd", "tusd", "usdp",
    "busd", "frax", "pyusd", "usds", "susd", "ust", "ustc",
}
LOW_STOCK_SHARE_VOLUME = 50_000
LOW_STOCK_DOLLAR_VOLUME = 250_000
LOW_CRYPTO_DOLLAR_VOLUME = 2_000_000


def fetch_json(url, headers=None):
    request_headers = {
        "User-Agent": "WeeklyResearchDashboard/1.0 (public market-data research)",
        "Accept": "application/json",
    }
    if headers:
        request_headers.update(headers)
    for attempt in range(3):
        try:
            request = Request(url, headers=request_headers)
            with urlopen(request, timeout=30) as response:
                return json.load(response)
        except HTTPError as error:
            if attempt == 2 or (error.code != 429 and error.code < 500):
                raise RuntimeError(f"Data request failed ({error.code}): {url}") from error
        except (URLError, TimeoutError) as error:
            if attempt == 2:
                raise RuntimeError(f"Could not retrieve data from {url}: {error}") from error
        time.sleep(2**attempt)
    raise RuntimeError(f"Could not retrieve data from {url}")


def number(value):
    if value is None:
        return None
    raw = str(value).strip().replace(",", "").replace("$", "").replace("%", "")
    multiplier = 1
    if raw[-1:].upper() in {"K", "M", "B", "T"}:
        multiplier = {"K": 1e3, "M": 1e6, "B": 1e9, "T": 1e12}[raw[-1].upper()]
        raw = raw[:-1]
    try:
        result = float(raw) * multiplier
        return result if result == result and abs(result) != float("inf") else None
    except (ValueError, TypeError):
        return None


def parse_issue_date(value):
    if not isinstance(value, str):
        return None
    value = value.strip()
    if not value:
        return None
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00")).date()
    except ValueError:
        pass
    for date_format in ("%Y-%m-%d", "%m/%d/%Y", "%m-%d-%Y", "%B %d, %Y", "%b %d, %Y"):
        try:
            return datetime.strptime(value, date_format).date()
        except ValueError:
            continue
    return None


def issuance_is_within_window(issue_date, market_as_of):
    if issue_date is None:
        return False
    if market_as_of.tzinfo is not None:
        market_date = market_as_of.date()
    else:
        market_date = market_as_of.date()
    return market_date - timedelta(days=RECENT_ISSUANCE_DAYS) <= issue_date <= market_date


def get_recent_ipo_symbols(market_as_of):
    start = (market_as_of - timedelta(days=RECENT_ISSUANCE_DAYS)).strftime("%Y-%m-%d")
    end = market_as_of.strftime("%Y-%m-%d")
    url = f"{NASDAQ_IPO_CALENDAR_URL}?fromdate={start}&todate={end}"
    payload = fetch_json(
        url,
        {
            "User-Agent": "Mozilla/5.0 weekly-research",
            "Origin": "https://www.nasdaq.com",
            "Referer": "https://www.nasdaq.com/",
        },
    )
    recent = {}
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        return recent
    rows = []
    for key in ("priced", "recent", "rows", "upcoming"):
        value = data.get(key)
        if isinstance(value, list):
            rows.extend(value)
        elif isinstance(value, dict):
            nested_rows = value.get("rows")
            if isinstance(nested_rows, list):
                rows.extend(nested_rows)
    for row in rows:
        if not isinstance(row, dict):
            continue
        symbol = row.get("symbol") or row.get("ticker")
        if not isinstance(symbol, str):
            continue
        ticker = re.sub(r"[^A-Z0-9.-]", "", symbol.strip().upper())
        if not ticker:
            continue
        issue_date = None
        for key in ("pricedDate", "pricingDate", "ipoDate", "date", "pricedate"):
            issue_date = parse_issue_date(row.get(key))
            if issue_date is not None:
                break
        if issuance_is_within_window(issue_date, market_as_of):
            recent[ticker] = issue_date.isoformat()
    return recent


def stock_rows(payload, exchange):
    data = payload.get("data") if isinstance(payload, dict) else None
    if not isinstance(data, dict):
        raise RuntimeError(f"Unexpected Nasdaq response for {exchange}")
    rows = data.get("rows")
    if not isinstance(rows, list):
        table = data.get("table")
        rows = table.get("rows") if isinstance(table, dict) else None
    if not isinstance(rows, list):
        raise RuntimeError(f"Unexpected Nasdaq response for {exchange}")
    return rows


def get_stock_candidates(market_as_of=None):
    market_as_of = market_as_of or datetime.now(timezone.utc)
    recent_ipo_symbols = get_recent_ipo_symbols(market_as_of)
    candidates = {}
    diagnostics = {
        "rows": 0,
        "rows_with_price": 0,
        "rows_with_positive_volume": 0,
        "rows_priced_at_or_below_5": 0,
        "rows_with_recent_ipo_date": 0,
    }
    row_fields = set()
    for exchange in ("nasdaq", "nyse", "amex"):
        url = f"{NASDAQ_URL}?tableonly=true&limit=5000&exchange={exchange}"
        payload = fetch_json(
            url,
            {
                "User-Agent": "Mozilla/5.0 weekly-research",
                "Origin": "https://www.nasdaq.com",
                "Referer": "https://www.nasdaq.com/",
            },
        )
        rows = stock_rows(payload, exchange)
        for row in rows:
            if not isinstance(row, dict):
                continue
            diagnostics["rows"] += 1
            row_fields.update(row)
            symbol = (row.get("symbol") or "").strip().upper()
            price = number(row.get("lastsale"))
            volume = number(row.get("volume"))
            if price is not None and price > 0:
                diagnostics["rows_with_price"] += 1
            if volume is not None and volume > 0:
                diagnostics["rows_with_positive_volume"] += 1
            if price is not None and 0 < price <= 5:
                diagnostics["rows_priced_at_or_below_5"] += 1
            if not symbol or price is None:
                continue
            if not 0 < price <= 5:
                continue
            ticker = re.sub(r"[^A-Z0-9.-]", "", symbol)
            if not ticker:
                continue
            issue_date = None
            for key in (
                "ipoDate",
                "ipoDateStr",
                "ipo_date",
                "firstTradeDate",
                "firstTradeDateStr",
                "first_trading_date",
                "pricingDate",
            ):
                issue_date = parse_issue_date(row.get(key))
                if issue_date is not None:
                    break
            if issue_date is None and ticker in recent_ipo_symbols:
                issue_date = parse_issue_date(recent_ipo_symbols[ticker])
            if not issuance_is_within_window(issue_date, market_as_of):
                continue
            diagnostics["rows_with_recent_ipo_date"] += 1
            candidates[ticker] = {
                "ticker": ticker,
                "name": (row.get("name") or ticker).strip(),
                "exchange": exchange.upper(),
                "price_usd": round(price, 6),
                "issue_date": issue_date.isoformat(),
                "target_gain_multiple": PENNY_STOCK_TARGET_MULTIPLE,
                "target_price_usd": round(price * PENNY_STOCK_TARGET_MULTIPLE, 6),
                "volume_shares": int(volume) if volume is not None and volume >= 0 else None,
                "approx_dollar_volume": round(price * volume, 2) if volume is not None and volume >= 0 else None,
                "market_cap_usd": number(row.get("marketCap")),
                "daily_change_percent": number(row.get("pctchange")),
                "sector": row.get("sector") or None,
                "source": "Nasdaq screener",
                "source_url": f"https://www.nasdaq.com/market-activity/stocks/{quote(ticker.lower())}",
            }
    ranked = sorted(
        candidates.values(),
        key=lambda item: (item["approx_dollar_volume"] or 0, item["market_cap_usd"] or 0),
        reverse=True,
    )
    if len(ranked) < 10:
        raise RuntimeError(
            f"Only {len(ranked)} penny stocks issued within {RECENT_ISSUANCE_DAYS} days and "
            f"priced at $5 or less were available; need at least 10 "
            f"(Nasdaq rows={diagnostics['rows']}, priced={diagnostics['rows_with_price']}, "
            f"positive_volume={diagnostics['rows_with_positive_volume']}, "
            f"price_at_or_below_5={diagnostics['rows_priced_at_or_below_5']}, "
            f"recent_ipo={diagnostics['rows_with_recent_ipo_date']}, "
            f"fields={','.join(sorted(row_fields))})"
        )
    return ranked[:100]


def get_crypto_candidates(market_as_of=None):
    market_as_of = market_as_of or datetime.now(timezone.utc)
    new_payload = fetch_json(COINGECKO_NEW_COINS_URL)
    if not isinstance(new_payload, list):
        raise RuntimeError("Unexpected CoinGecko new-coins response")

    recent_ids = []
    recent_dates = {}
    for item in new_payload:
        if not isinstance(item, dict) or not item.get("id"):
            continue
        issue_date = parse_issue_date(item.get("activated_at"))
        if issuance_is_within_window(issue_date, market_as_of):
            coin_id = item["id"]
            recent_ids.append(coin_id)
            recent_dates[coin_id] = issue_date.isoformat()
    if not recent_ids:
        raise RuntimeError(
            f"No cryptocurrencies issued within {RECENT_ISSUANCE_DAYS} days were returned "
            "by CoinGecko"
        )

    market_url = (
        "https://api.coingecko.com/api/v3/coins/markets"
        f"?vs_currency=usd&ids={quote(','.join(recent_ids), safe=',')}"
        "&order=market_cap_desc&per_page=250&page=1"
        "&sparkline=false&price_change_percentage=24h%2C7d"
    )
    payload = fetch_json(market_url)
    if not isinstance(payload, list):
        raise RuntimeError("Unexpected CoinGecko market response")
    candidates = []
    for item in payload:
        symbol = (item.get("symbol") or "").lower()
        name = (item.get("name") or "").lower()
        if symbol in EXCLUDED_CRYPTO_SYMBOLS or any(
            word in name for word in ("wrapped", "bridged", "staked")
        ):
            continue
        price = number(item.get("current_price"))
        market_cap = number(item.get("market_cap"))
        volume = number(item.get("total_volume"))
        if (
            not item.get("id")
            or price is None
            or price <= 0
            or market_cap is None
            or market_cap <= 0
            or volume is None
            or volume <= 0
        ):
            continue
        candidates.append(
            {
                "id": item["id"],
                "name": item.get("name"),
                "symbol": (item.get("symbol") or "").upper(),
                "price_usd": price,
                "issue_date": recent_dates[item["id"]],
                "target_gain_multiple": CRYPTO_TARGET_MULTIPLE,
                "target_price_usd": round(price * CRYPTO_TARGET_MULTIPLE, 6),
                "market_cap_usd": market_cap,
                "volume_24h_usd": volume,
                "change_24h_percent": number(item.get("price_change_percentage_24h")),
                "change_7d_percent": number(item.get("price_change_percentage_7d_in_currency")),
                "source": "CoinGecko",
                "source_url": f"https://www.coingecko.com/en/coins/{quote(item['id'])}",
            }
        )
    candidates.sort(key=lambda item: item["market_cap_usd"], reverse=True)
    if len(candidates) < 10:
        raise RuntimeError(
            f"Only {len(candidates)} cryptocurrencies had reported positive volume; need at least 10"
        )
    return candidates[:150]


def build_rule_based_rankings(stocks, crypto):
    ranked_stocks = sorted(
        stocks,
        key=lambda item: (
            -(item.get("approx_dollar_volume") or 0),
            -(item.get("market_cap_usd") or 0),
            item["ticker"],
        ),
    )[:10]
    ranked_crypto = sorted(
        crypto,
        key=lambda item: (
            -item["market_cap_usd"],
            -item["volume_24h_usd"],
            item["id"],
        ),
    )[:10]

    raw = {"penny_stocks": [], "cryptocurrencies": []}
    for stock in ranked_stocks:
        market_cap = stock.get("market_cap_usd")
        dollar_volume = stock.get("approx_dollar_volume")
        if dollar_volume is None and market_cap is not None:
            thesis = (
                "The rule-based screen orders this candidate by its reported "
                f"market capitalization of ${market_cap:,.0f} among stocks issued within "
                f"{RECENT_ISSUANCE_DAYS} days and priced at $5 or less."
            )
        elif dollar_volume is not None:
            thesis = (
                f"This candidate is ordered by reported daily dollar volume "
                f"(${dollar_volume:,.0f}), with market capitalization used as a tie-breaker."
            )
        else:
            thesis = (
                "This candidate met the recent-IPO and Nasdaq price screens, but the source did not "
                "provide volume or market capitalization for further comparison."
            )
        risks = [
            "Penny-stock prices can be highly volatile and may lose most or all of their value.",
            "This screen does not evaluate news, filings, or full financial statements.",
            "A 100x target price is an aspirational target multiple, not a forecast or guarantee.",
        ]
        if stock.get("volume_shares") is None or dollar_volume is None:
            risks.append(
                "Trading volume is not available from the current Nasdaq response, so liquidity and "
                "execution risk cannot be assessed from this report."
            )
        raw["penny_stocks"].append(
            {"ticker": stock["ticker"], "thesis": thesis, "risks": risks}
        )

    for coin in ranked_crypto:
        raw["cryptocurrencies"].append(
            {
                "id": coin["id"],
                "thesis": (
                    f"This rule-based ranking prioritizes reported market capitalization "
                    f"(${coin['market_cap_usd']:,.0f}), using reported 24-hour volume "
                    f"(${coin['volume_24h_usd']:,.0f}) as a tie-breaker. The candidate was "
                    f"issued within {RECENT_ISSUANCE_DAYS} days."
                ),
                "risks": [
                    "Crypto assets are highly volatile and may lose most or all of their value.",
                    "Market capitalization and 24-hour volume do not capture protocol, custody, "
                    "regulatory, or concentration risks.",
                    "A 1000x target price is an aspirational target multiple, not a forecast or guarantee.",
                ],
            }
        )
    return validate_rankings(raw, stocks, crypto)


def validate_rankings(raw, stocks, crypto):
    stock_by_ticker = {item["ticker"]: item for item in stocks}
    crypto_by_id = {item["id"]: item for item in crypto}

    def merge(items, candidates, key, label):
        if not isinstance(items, list) or len(items) != 10:
            raise RuntimeError(f"AI response must contain exactly 10 {label}")
        results = []
        seen = set()
        for rank, item in enumerate(items, start=1):
            identifier = item.get(key) if isinstance(item, dict) else None
            if identifier not in candidates or identifier in seen:
                raise RuntimeError(f"AI response contains an unknown or duplicate {label} identifier")
            thesis = item.get("thesis")
            risks = item.get("risks")
            if not isinstance(thesis, str) or not thesis.strip() or not isinstance(risks, list) or not 2 <= len(risks) <= 4:
                raise RuntimeError(f"AI response has incomplete rationale or risk data for {identifier}")
            if any(not isinstance(risk, str) or not risk.strip() for risk in risks):
                raise RuntimeError(f"AI response has invalid risk data for {identifier}")
            risks = [risk.strip() for risk in risks]
            candidate = candidates[identifier]
            share_volume = candidate.get("volume_shares")
            dollar_volume = candidate.get("approx_dollar_volume")
            crypto_volume = candidate.get("volume_24h_usd")
            liquidity_risk = None
            if key == "ticker" and share_volume is not None and dollar_volume is not None and (
                share_volume < LOW_STOCK_SHARE_VOLUME or dollar_volume < LOW_STOCK_DOLLAR_VOLUME
            ):
                liquidity_risk = (
                    f"Low observed trading activity ({share_volume:,} shares and about "
                    f"${dollar_volume:,.0f} in daily dollar volume) may make trades "
                    "harder to execute and increase price impact."
                )
            elif key == "ticker" and (share_volume is None or dollar_volume is None):
                liquidity_risk = (
                    "Trading volume is not available from the current Nasdaq response, so liquidity and "
                    "execution risk cannot be assessed from this report."
                )
            elif key == "id" and crypto_volume is not None and crypto_volume < LOW_CRYPTO_DOLLAR_VOLUME:
                liquidity_risk = (
                    f"Low observed 24-hour trading volume (${crypto_volume:,.0f}) may limit "
                    "liquidity and increase price impact."
                )
            if liquidity_risk and not any(
                "low observed trading activity" in risk.lower()
                or "low observed 24-hour trading volume" in risk.lower()
                or "trading volume is not available" in risk.lower()
                for risk in risks
            ):
                risks = risks[:3] + [liquidity_risk]
            if "target_gain_multiple" not in candidate:
                candidate = {
                    **candidate,
                    "target_gain_multiple": (
                        PENNY_STOCK_TARGET_MULTIPLE if key == "ticker" else CRYPTO_TARGET_MULTIPLE
                    ),
                    "target_price_usd": round(
                        (candidate.get("price_usd") or 0)
                        * (PENNY_STOCK_TARGET_MULTIPLE if key == "ticker" else CRYPTO_TARGET_MULTIPLE),
                        6,
                    ),
                }
            seen.add(identifier)
            results.append(
                {
                    **candidate,
                    "rank": rank,
                    "label": "Buy candidate",
                    "thesis": thesis.strip(),
                    "risks": risks,
                }
            )
        return results

    if not isinstance(raw, dict):
        raise RuntimeError("AI response must be a JSON object")
    return {
        "penny_stocks": merge(raw.get("penny_stocks"), stock_by_ticker, "ticker", "penny stocks"),
        "cryptocurrencies": merge(raw.get("cryptocurrencies"), crypto_by_id, "id", "cryptocurrencies"),
    }


def main():
    stocks = get_stock_candidates()
    crypto = get_crypto_candidates()
    data_as_of = datetime.now(timezone.utc).isoformat(timespec="seconds")
    recommendations = build_rule_based_rankings(stocks, crypto)
    output = {
        "generated_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "market_data_as_of": data_as_of,
        "data_sources": [
            {"name": "Nasdaq screener", "url": NASDAQ_URL},
            {"name": "CoinGecko markets", "url": COINGECKO_URL},
        ],
        **recommendations,
    }
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_text(json.dumps(output, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} with 10 stock and 10 cryptocurrency candidates")


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        print(f"Research generation failed: {error}", file=sys.stderr)
        sys.exit(1)
