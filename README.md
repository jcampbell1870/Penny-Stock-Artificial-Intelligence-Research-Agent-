# Weekly Penny-Stock and Crypto Research Dashboard

This repository builds a public GitHub Pages dashboard with a rule-based weekly research watchlist of up to 10 penny stocks (share price at or below $5, first traded within six months) and up to 10 newly listed cryptocurrencies (first observed within 30 days). Categories may contain fewer than 10 or no candidates when fewer qualify. The dashboard reports a 10x target multiple for penny stocks and a 1000x target multiple for cryptocurrencies. The report includes observed market metrics, concise rationales, risks, source links, and its generation time. It does not call a paid AI service or require an API key.

## Setup

1. In **Settings → Pages**, set the build and deployment source to **GitHub Actions**.
2. Run **Actions → Weekly investment research → Run workflow** once to generate and publish the first report. Later reports run on the schedule below.

The workflow runs at **00:00 UTC every Tuesday**, which is **7:00 p.m. Monday Eastern Standard Time (EST, UTC−5)**. It intentionally stays at 7 p.m. EST year-round; during daylight saving time it runs at 8 p.m. Eastern Daylight Time.

## Research method and limitations

- Penny-stock candidates come from the Nasdaq screener for Nasdaq, NYSE, and AMEX listings. The screen requires a verified IPO/trading date within six calendar months of the weekly update and a price of $5 or less. Ranking prioritizes reported daily dollar volume, then market capitalization; when volume is absent, it uses market capitalization. The aspirational target is 10x the current price, shown as a target multiple and target price, not a forecast or guarantee. Missing volume is shown as unavailable and flagged as a liquidity risk; it is never estimated.
- Cryptocurrency candidates come from CoinPaprika's public ticker feed and must have a first-data date within 30 days of the weekly update. This is a market-data/listing-age proxy, not proof of on-chain token creation. Stablecoins, wrapped/bridged assets, and assets with zero or missing 24-hour volume are excluded. The rule-based ranking prioritizes market capitalization, with reported volume as a tie-breaker. The aspirational target is 1000x the current price, shown as a target multiple and target price, not a forecast or guarantee. Low-volume picks get an explicit liquidity risk.
- The rule-based ranker uses only supplied market metrics and verified issuance dates to order candidates and generate templated rationales/risks. The workflow rejects unknown symbols, duplicate picks, and candidates outside their category's issuance window. It does not retrieve or verify news, filings, or full financial statements. The relaxed volume screens can include highly illiquid assets; the candidates are research leads, not personalized buy advice.
- Market-data APIs may delay, limit, or change their responses. A failed data request fails the run rather than publishing fabricated or stale-as-new data; the Pages site retains the last successful report and shows its original timestamp.
- The site is public and the results are educational research, not personalized financial advice or a guarantee of performance. Dates reflect provider-reported first trade/data observation, not necessarily legal issuance or on-chain creation. The workflow does not place trades.

The generated report is deployed as a Pages artifact and is not committed back to the source branch.

Run the local validation tests with `python -m unittest discover -s tests`.
