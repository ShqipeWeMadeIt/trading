# Historical data contract

## Required normalized input

CSV columns: `timestamp,open,high,low,close`. Timestamp is the bar open in ISO 8601 UTC, with explicit `+00:00` or `Z`, on a 15-minute grid. Prices must be finite and positive, OHLC consistent, rows strictly increasing without duplicates. Baseline assumes midpoint prices; do not silently relabel bid/last bars as mid. Obtain mid prices from synchronized bid/ask ticks or use a correctly revised execution model. The simulator skips incomplete *observed* sessions and counts them, but cannot detect entirely absent days; assess calendar coverage independently first. Store source, symbol, quote currency, units, price type, timeframe, date range, timezone conversion, download date, licensing and raw/normalized SHA-256 separately. Retain the immutable raw file locally.

## Acquisition options to evaluate

- MetaTrader 5: Market Watch → Symbols → Bars or Ticks → select XAUUSD and period → Request → Export. Use a demo environment for acquisition if needed, not live funds. Check broker-specific symbol suffixes and history availability. Official manual: https://www.metatrader5.com/en/terminal/help/trading/market_watch
- MetaTrader Python integration: `copy_rates_range` returns OHLC, volume and spread; verify UTC and chart history limits. Reference: https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py
- MetaTrader chart data may be bid or last prices, not mid: https://www.metatrader5.com/en/terminal/help/charts_analysis/charts

Prefer several years of lawful, timestamped gold bid/ask tick data, and verify terms before use/redistribution. A second independent source helps detect broker-specific artifacts. No real data has been acquired, licensed or validated yet. Do not publish broker exports or account information in this public repository.
