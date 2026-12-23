# Weekly Penny-Stock and Crypto Research Dashboard

This repository builds a public GitHub Pages dashboard with a rule-based weekly research watchlist: 10 penny-stock candidates (share price at or below $5) and 10 cryptocurrencies. The report includes observed market metrics, concise rationales, risks, source links, and its generation time. It does not call a paid AI service or require an API key.

## Setup

1. In **Settings → Pages**, set the build and deployment source to **GitHub Actions**.
2. Run **Actions → Weekly investment research → Run workflow** once to generate and publish the first report. Later reports run on the schedule below.

The workflow runs at **00:00 UTC every Tuesday**, which is **7:00 p.m. Monday Eastern Standard Time (EST, UTC−5)**. It intentionally stays at 7 p.m. EST year-round; during daylight saving time it runs at 8 p.m. Eastern Daylight Time.

## Research method and limitations

- Penny-stock candidates come from the Nasdaq screener for Nasdaq, NYSE, and AMEX listings. The screen requires a price of $5 or less and does not filter out candidates when volume is low or omitted by the feed. Ranking prioritizes reported daily dollar volume, then market capitalization; when volume is absent, it uses market capitalization. Missing volume is shown as unavailable and flagged as a liquidity risk; it is never estimated.
- Cryptocurrency candidates come from CoinGecko's top 250 by market capitalization; stablecoins, wrapped/bridged assets, and assets with zero or missing 24-hour volume are excluded. The rule-based ranking prioritizes market capitalization, with reported volume as a tie-breaker. Low-volume picks get an explicit liquidity risk.
- The rule-based ranker uses only supplied market metrics to order candidates and generate templated rationales/risks. The workflow rejects unknown symbols, duplicate picks, and reports without exactly 10 picks per category. It does not retrieve or verify news, filings, or full financial statements. The relaxed volume screens can include highly illiquid assets; the 10 picks are research candidates, not personalized buy advice.
- Market-data APIs may delay, limit, or change their responses. A failed data request fails the run rather than publishing fabricated or stale-as-new data; the Pages site retains the last successful report and shows its original timestamp.
- The site is public and the results are educational research, not personalized financial advice or a guarantee of performance. The workflow does not place trades.

The generated report is deployed as a Pages artifact and is not committed back to the source branch.

Run the local validation tests with `python -m unittest discover -s tests`.
