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

A January 2016 archive was retrieved through the official form and ingested for UTC 2016-01-01 through 2016-02-01 (exclusive). The acquisition helper was subsequently verified end to end using the official site for February 2016, December 2019, and January 2020.

- Raw ZIP: 9,441,860 bytes; SHA-256 `a77664b7e39206afbe70e1a6083f6de97f37b7ed3324ea408eafabb6735055a1`.
- Raw rows: 1,952,567; 16,380 outside the UTC interval; 1,936,187 retained ticks; 1,831 midpoint bars.
- 20 of 21 weekdays meet the default-session bar-presence check; January 1 is absent. This is not a verified broker holiday calendar or completeness claim.
- 198 inter-tick gaps exceed 60 seconds, including closures. Review gaps against an independent source and trading calendar before performance analysis.
- The sample was subsequently used for an engineering smoke test of the tick simulator, not for strategy selection or performance evaluation. No source prices or vendor market-data files are published.

### Multi-year coverage audit

The intended initial dataset is UTC 2016-01-01 to 2026-01-01 (end exclusive). On 2026-12-20, the official public yearly catalog pages (for example https://www.histdata.com/download-free-forex-historical-data/?/ascii/tick-data-quotes/xauusd/2016) each listed all twelve month links for 2016–2025. All 120 links are catalog evidence, **not** verified downloadable archives or verified tick coverage. HistData describes private strategy testing as a purpose of the free data: https://www.histdata.com/about-us/ . Redistribution permission is not established.

For each month, store normalized output at `data/normalized/xauusd-YYYY-MM`. Normalize with the target source month and, where needed, the previous month's source archive so UTC boundaries are included. Keep data and download/ingestion metadata local. Acquire incrementally via the official per-month flow; do not generate concurrent bulk requests or pay for convenience without approval.

```powershell
python -m trading_lab.coverage --start 2016-01-01 --end 2026-01-01 > reports/coverage-2016-2025.json
```

This checks local file hashes against manifests, exact UTC monthly intervals, bar count and timestamp validity, absent weekdays and bar presence for the 07:00–15:00 UTC default session. It enumerates missing and invalid months and summarizes verified files per year. Tick counts come from the ingestion manifests; tick files are hash-checked rather than reparsed. It is not a market calendar, authenticity certificate, or performance gate.

An optional `--calendar local/reviewed-calendar.csv` must specify every weekday in the requested interval using columns `date,status,source`, with status `full`, `closed` or `partial`. Document independently verified source evidence for each day, investigate all full-session gaps and any unexpected trading on closed dates, and explicitly reconcile partial days. Do not invent a holiday list to make the data pass. Even a complete audit is only ready for independent review, not approved for performance analysis. See [evaluation plan](EVALUATION_PLAN.md).

Pilot audit checkpoint (2026-12-20): three UTC monthly datasets have verified normalized-file hashes and valid midpoint bars. The coverage auditor identified 117 missing months, zero invalid present months, and refused performance approval.

| UTC month | Tick count | M15 bars | Default session bars present (weekdays) |
| --- | ---: | ---: | ---: |
| 2016-01 | 1,936,187 | 1,831 | 20/21 |
| 2016-02 | 2,351,136 | 1,918 | 21/21 |
| 2020-01 | 4,020,833 | 2,008 | 22/23 |
| Total | 8,308,156 | 5,757 | 63/65 |

January 1, 2016 and the incomplete January 2020 session need calendar/source reconciliation, not automatic holiday labeling. Source data, hashes of derived outputs per month, and local audit outputs remain in the ignored local folders. Two development years are sampled, not fully covered. No validation/final holdout archive was downloaded for performance analysis.

### Restartable monthly preparation

Use the new planner to inspect the intended development interval without downloading or changing anything:

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01
```

With local research permission confirmed, acquire **at most one** missing source archive per invocation (no paid services, automatic retries, or concurrent provider requests):

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01 --download-next --confirm-local-research
```

Prepare up to three locally available UTC months per invocation, without making network requests:

```powershell
python -m trading_lab.prepare_months --start 2016-01-01 --end 2021-01-01 --normalize-ready 3 --confirm-local-research
```

Both preceding and target source-month archives must have acquisition JSON sidecars with source URL, filename, UTC acquisition time, byte count, SHA-256 and rights note. The planner distinguishes missing source files from incomplete provenance and verified normalized outputs. It verifies source hashes and expected ZIP members before ingestion; the ingestion engine independently checks the recorded hash before reading and rehashes afterward. Existing normalized months are independently audited and skipped, never silently overwritten. A UTC-month output is published atomically only after successful ingestion. Each individual completed month is preserved if a later month fails. The preparation lock prevents concurrent mutating preparation commands in the same raw root; after interruption, review the lock and any partial files before removing a stale lock. Do not edit archive sidecars to bypass failed integrity checks. An interrupted download between ZIP publication and record publication requires a manual provenance review. There is no continuous/background download scheduler.

The original January 2016 pilot predates the downloader sidecar workflow and lacks prior-month input provenance. The auditor now explicitly flags this and blocks independent-review readiness until reconciled; it will not be overwritten by this command. For HistData, the boundary check verifies that the preceding and target source archive names appear in the manifest; it is not raw content validation. A separate re-ingestion including December 2015 was performed on 2026-12-20 using the original January raw archive hash and a newly recorded December acquisition hash. The normalized tick and M15 hashes were exactly reproduced. The original January raw source URL/hash are documented in the pilot checkpoint, but its original download timestamp/sidecar was not captured; do not invent one. The original pilot folder was preserved under ignored data/reconciled/original-xauusd-2016-01; its byte-identical reconciled replacement was promoted only after the preparation batch finished and file integrity was independently rechecked. Calendar review remains outstanding. Existing month integrity is not proof of venue/calendar coverage. Keep the final test period separate from any strategy-performance program. The new timestamp parser avoids repeated strptime parsing, with equivalence checked on 10,000 real January rows and unit tests fixing timestamp semantics.

### 2016 completion checkpoint (2026-12-20)

The full calendar year 2016 has been downloaded and normalized to twelve UTC monthly datasets; January 2020 remains the additional development-period pilot. The live preparation command acquired June through December 2016 via bounded single-month invocations and locally normalized the remaining months in batches. March–May were acquired individually and processed by the same preparation command. December 2015 was retrieved and incorporated to reconcile the January UTC boundary without changing normalized data.

| UTC period | File-integrity verified months | Retained ticks | M15 bars | Default session bar-presence (weekdays) |
| --- | ---: | ---: | ---: | ---: |
| 2016 | 12/12 | 27,234,216 | 23,641 | 258/261 |
| 2020-01 | 1/1 | 4,020,833 | 2,008 | 22/23 |
| Total | 13/120 target months | 31,255,049 | 25,649 | 280/284 |

All 13 present month files passed the audit; 107 months remain missing, none of the present files were invalid, and no existing month was missing preceding-month manifest provenance. The four incomplete weekday sessions need independent calendar/gap review. The development planner identifies January 2017 as the next missing raw source month. **No performance testing is approved.** The data files, original preserved pilot, and quote-derived reports are local only; they are not stored or backed up in the public GitHub repository.

### Additional sources to evaluate

- Dukascopy publishes a historical export widget for bid/ask quotes and volume: https://www.dukascopy.com/api/data/get/historical-data-export . Its public historical export page is https://www.dukascopy.com/swiss/english/marketwatch/historical/ . Treat as a candidate independent source; a single direct XAUUSD hourly sample request returned HTTP 429 on 2026-12-20, so it was stopped without retrying. No independent XAUUSD export has been acquired or reconciled yet. Verify applicable use permissions first.
- MetaTrader 5: Market Watch → Symbols → Bars or Ticks → select XAUUSD and period → Request → Export. Use a demo environment for acquisition if needed, not live funds. Check broker-specific symbol suffixes and history availability. Official manual: https://www.metatrader5.com/en/terminal/help/trading/market_watch
- MetaTrader Python integration: `copy_rates_range` returns OHLC, volume and spread; verify UTC and chart history limits. Reference: https://www.mql5.com/en/docs/python_metatrader5/mt5copyratesrange_py
- MetaTrader chart data may be bid or last prices, not mid: https://www.metatrader5.com/en/terminal/help/charts_analysis/charts

Prefer several years of lawful, timestamped gold bid/ask tick data, and verify terms before use/redistribution. A second independent source helps detect broker-specific artifacts. Only the initial pilot months have been acquired and structurally validated; full multi-year coverage is pending. Redistribution permission and multi-year completeness are not established. Do not publish broker exports or account information in this public repository.
