# Weekly Penny-Stock and Crypto Research Dashboard

This repository builds a public GitHub Pages dashboard with an AI-ranked weekly research watchlist: 10 penny-stock candidates (share price at or below $5) and 10 cryptocurrencies. The report includes observed market metrics, concise rationales, risks, source links, and its generation time.

## Setup

1. In **Settings → Secrets and variables → Actions**, add an `OPENAI_API_KEY` repository secret. The workflow uses OpenAI's `gpt-4o-mini` API; API usage may incur charges.
2. In **Settings → Pages**, set the build and deployment source to **GitHub Actions**.
3. Run **Actions → Weekly investment research → Run workflow** once to generate and publish the first report. Later reports run on the schedule below.

The workflow runs at **00:00 UTC every Tuesday**, which is **7:00 p.m. Monday Eastern Standard Time (EST, UTC−5)**. It intentionally stays at 7 p.m. EST year-round; during daylight saving time it runs at 8 p.m. Eastern Daylight Time.

## Research method and limitations

- Penny-stock candidates come from the Nasdaq screener for Nasdaq, NYSE, and AMEX listings. The screen requires a price of $5 or less and reported positive volume; it no longer excludes lower-volume stocks when assembling a 10-pick candidate pool. Low observed volume is highlighted as an execution and price-impact risk.
- Cryptocurrency candidates come from CoinGecko's top 250 by market capitalization; stablecoins, wrapped/bridged assets, and assets with zero or missing 24-hour volume are excluded. Low-volume picks get an explicit liquidity risk.
- OpenAI ranks only the supplied candidates and writes rationales/risks from their supplied market metrics. The workflow rejects invented symbols, duplicate picks, incomplete explanations, and reports without exactly 10 picks per category. It does not retrieve or verify news, filings, or full financial statements. The relaxed volume screens can include highly illiquid assets; the 10 picks are research candidates, not personalized buy advice.
- Market-data APIs may delay, limit, or change their responses. A failed data or AI request fails the run rather than publishing a fabricated or stale-as-new report; the Pages site retains the last successful report and shows its original timestamp.
- The site is public and the results are educational research, not personalized financial advice or a guarantee of performance. The workflow does not place trades.

The generated report is deployed as a Pages artifact and is not committed back to the source branch.

Run the local validation tests with `python -m unittest discover -s tests`.
