# Historical data contract

## Required normalized input

CSV columns: `timestamp,open,high,low,close`. Timestamp is the bar open in ISO 8601 UTC, with explicit `+00:00` or `Z`, on a 15-minute grid. Prices must be finite and positive, OHLC consistent, rows strictly increasing without duplicates. Baseline assumes midpoint prices; do not silently relabel bid/last bars as mid. Obtain mid prices from synchronized bid/ask ticks or use a correctly revised execution model. The simulator skips incomplete *observed* sessions and counts them, but cannot detect entirely absent days; assess calendar coverage independently first. Store source, symbol, quote currency, units, price type, timeframe, date range, timezone conversion, download date, licensing and raw/normalized SHA-256 separately. Retain the immutable raw file locally.

## Acquisition and normalization

### HistData (verified sample)

Official download: https://www.histdata.com/download-free-forex-historical-data/

Format documentation: https://www.histdata.com/f-a-q/

Select XAUUSD, Generic ASCII tick data (bid and ask), and an individual month. HistData documents timestamps in fixed EST (UTC−05:00, without daylight saving). The monthly archive boundaries consequently differ from UTC month boundaries. Review applicable permissions before acquisition/use; public free access does not imply a redistribution license. Keep archives and derived market data private. No account or API key is needed.

One-month acquisition helper (or download via the official website):

```powershell
python -m trading_lab.acquire_histdata --year 2016 --month 1 --out data/raw/histdata-xauusd-2016-01.zip --confirm-local-research
python -m trading_lab.ingest data/raw/histdata-xauusd-2016-01.zip --format histdata-tick --source "HistData XAUUSD January 2016 Generic ASCII tick archive" --rights-note "Public free download; local research only; redistribution rights not established" --start 2016-01-01 --end 2016-02-01 --out data/normalized/xauusd-2016-01
```

Preserve the downloader JSON (source URL, download time and hash) locally. For existing UTC bid/ask exports use `--format utc-tick` with CSV columns `timestamp,bid,ask`, explicitly UTC. Multiple input files must be in chronological order; include adjacent source months if needed to cover UTC boundaries. Outputs are `ticks.csv.gz`, `mid_m15.csv`, and `manifest.json`. The latter records hashes, rows, deduplication, gaps, spread summary and missing weekday/default-session coverage. The ingest command rejects non-finite, crossed, non-positive and out-of-order quotes. It does not repair or invent missing data, infer trading calendars, or certify broker-specific executable prices. One quote per bar is not proof of complete coverage.

### Real-data pilot checkpoint

A January 2016 archive was retrieved through the official form and ingested for UTC 2016-01-01 through 2016-02-01 (exclusive). The downloader form parser was separately checked against the saved official page; the automated download helper itself has not yet been end-to-end tested against the live host.

- Raw ZIP: 9,441,860 bytes; SHA-256 `a77664b7e39206afbe70e1a6083f6de97f37b7ed3324ea408eafabb6735055a1`.
- Raw rows: 1,952,567; 16,380 outside the UTC interval; 1,936,187 retained ticks; 1,831 midpoint bars.
- 20 of 21 weekdays meet the default-session bar-presence check; January 1 is absent. This is not a verified broker holiday calendar or completeness claim.
- 198 inter-tick gaps exceed 60 seconds, including closures. Review gaps against an independent source and trading calendar before performance analysis.
- The sample was subsequently used for an engineering smoke test of the tick simulator, not for strategy selection or performance evaluation. No source prices or vendor market-data files are published.

### Additional sources to evaluate

- MetaTrader 5: Market Watch → Symbols → Bars or Ticks → select XAUUSD and period → Request → Export. Use a demo environment for acquisition if needed, not live funds. Check broker-specific symbol suffixes and history availability. Official manual: https://www.metatrader5.com/en/terminal/help/trading/market_watch
- MetaTrader Python integration: `copy_rates_range` returns OHLC, volume and spread; verify UTC and chart history limits. Reference: https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py
- MetaTrader chart data may be bid or last prices, not mid: https://www.metatrader5.com/en/terminal/help/charts_analysis/charts

Prefer several years of lawful, timestamped gold bid/ask tick data, and verify terms before use/redistribution. A second independent source helps detect broker-specific artifacts. Only the pilot archive has been acquired and structurally validated. Redistribution permission and multi-year completeness are not established. Do not publish broker exports or account information in this public repository.
