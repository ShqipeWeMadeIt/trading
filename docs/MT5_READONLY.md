# Read-only MT5 demo verification on Windows

Use a dedicated Windows terminal whose only saved account is a demo. Start it manually, confirm demo status and connection, keep Algo Trading off and external Python trading disabled, and display the intended symbol in Market Watch. Use a single reader in a single process and keep the terminal on that account throughout. The native bridge may launch a terminal and reuse its last account during initialization, before Python can inspect account mode. Always specify the dedicated executable. [Initialization semantics](https://www.mql5.com/en/docs/python_metatrader5/mt5initialize_py)

The adapter is an original implementation. Its optional binary dependency is installed separately from PyPI (release metadata lists MIT). Review the terminal and venue data terms separately. Keep the executable path, terminal build, venue, account information, raw prices and any local observations private. Use ignored `local/` or `reports/` for evidence. [Pinned package](https://pypi.org/project/MetaTrader5/5.0.6231/)

## Smoke test

From the repository root on 64-bit Windows with the existing Python 3.13 virtual environment, run the following during an active quote session. Use a recent engineering interval outside the evaluation partitions. This example needs enough terminal M15 history to cover the preceding two days. If the terminal uses a symbol suffix, substitute its exact name.

```powershell
.\.venv\Scripts\python --version
.\.venv\Scripts\python -m pip show MetaTrader5
$env:MT5_DEMO_TERMINAL = Read-Host 'Dedicated demo terminal executable path'
w32tm /query /status
@'
import os
from datetime import UTC, datetime, timedelta
from trading_lab.mt5_readonly import demo_reader

with demo_reader(os.environ["MT5_DEMO_TERMINAL"]) as reader:
    symbol = "XAUUSD"
    assert symbol in reader.symbols(), "Check exact symbol in Market Watch"
    print("Current specification", reader.contract(symbol))
    quote = reader.quote(symbol)
    print({k: quote[k] for k in ("time_msc", "utc_before", "utc_after", "age_ms")})
    end = datetime.now(UTC).replace(microsecond=0)
    for kind, span in [("m15", timedelta(days=2)), ("ticks", timedelta(minutes=5))]:
        rows, manifest = reader.history(symbol, kind, end-span, end)
        print(manifest)
'@ | .\.venv\Scripts\python -
```

An accepted quote is 0 through 30 seconds old at receipt, with a host UTC bracket no longer than 30 seconds. A future quote, stale quote or backward host-clock step stops the smoke test. Record failures. During a closure an old last quote is expected. The owner's earlier sample retrieved 100 M15 candles and 9,895 historical quotes. Those counts describe one sample and are unsuitable as pass thresholds.

## Windows UTC versus MT5 timestamps

MT5 documents UTC for requests and tick times. Python's naive datetimes and terminal chart labels can introduce local-clock interpretations. Compare raw epoch integers before comparing formatted displays. The reader checks that seconds agree with the millisecond field, preserves both fields and applies zero offset. Signed age is Windows UTC at receipt minus tick epoch. [MT5 tick history and UTC conventions](https://www.mql5.com/en/docs/python_metatrader5/mt5copyticksrange_py)

For a discrepancy, record the failing bracket and signed age locally. Check the Windows time source, last successful synchronization and host time against an independent UTC reference. Repeat during active trading as quotes advance, then on another active symbol. Compare matching bid/ask updates and their native epoch fields in a short history sample, distinguishing quote arrival from M15 bar open. Record terminal build, session and broker server-clock convention privately. A changing age with a stationary tick suggests inactivity. A persistent difference across advancing ticks warrants checking the venue clock and any display conversion with the broker. The previous sample supplied no paired host/tick epochs or synchronization record, so its offset and cause remain unresolved. Quarantine mismatched samples from cross-source alignment.

### Observed Windows smoke test, 2026-12-22 UTC

Python 3.13.13 and bridge 5.0.6231 attached to the running demo terminal. Discovery and contract checks passed. Two XAUUSD observations had signed ages of -7,196,118 and -7,198,269 ms; the raw tick time advanced between them. EURUSD also failed (-7,190,664 ms). All three quote reads were rejected. Windows reported NTP synchronization; two stripchart samples against time.windows.com were within one second. Neither display formatting nor a stationary last tick explains the raw XAUUSD comparison. These measurements do not establish the venue's clock convention or its historical behavior.

Independent history probes returned 176 closed M15 bars over two days and 705 tick observations for 15:55-16:00 UTC as requested. The five-minute interval immediately before the current host clock returned no observations. These are diagnostic counts only. Clock alignment and the fresh-quote smoke gate remain open.

### Follow-up clock comparison

Six alternating guarded XAUUSD/EURUSD reads around 23:31 UTC all failed with tick epochs 7,198.549 to 7,198.943 seconds ahead of host UTC. Both symbols advanced. Two Windows time-service samples differed by approximately 1.015 seconds. Raw epochs and the host brackets were retained locally. A separate native demo-only clock probe showed XAUUSD tick seconds within one second of TimeCurrent() on three samples. TimeTradeServer() initially agreed with TimeGMT() just after startup, then exceeded it by 7,200 seconds on the next two samples. The raw quote timeline tracks the terminal's last-quote/server clock in this sample. This observation does not establish a UTC conversion, seasonal rule or applicability to historical data. Windows and native reads were taken in separate sampling windows. Broker confirmation and independent dated alignment remain open. The freshness guard still rejects the observations.

Historical tick and candle manifests explicitly carry `provider="mt5"`, `clock_alignment_status="unverified"`, `cross_source_alignment_allowed=false` and `epoch_adjustment_ms=0`. Preserve these fields and the MT5 source label in any derivative. Bounded UTC requests and a passing current-quote freshness check cannot establish the UTC alignment of historical epochs. The source comparison and development release gate reject identified MT5 history, including legacy MT5 labels without status fields. There is currently no supported MT5 historical clock certification path. A generic CSV stripped of provenance cannot establish its provider or verify its clock.

## Historical results and limits

Requests use whole-second UTC half-open intervals. Tick reads request at most 50,001 bid/ask updates forward from the start. Rows at or beyond the end are excluded and the extra row detects intervals exceeding 50,000 observations. Shorten the interval on overflow. Equal millisecond timestamps retain terminal order. Maximum interval is one hour for ticks and seven days for M15. Bar timestamps are open times and only fully elapsed bars are returned. Chart OHLC price basis needs venue confirmation before comparison with midpoint bars.

The history manifest hashes the returned list of normalized records as UTF-8 JSON with sorted keys and compact separators. It identifies the package, symbol, price type, interval and UTC retrieval time. Preserve venue/build and rights notes privately alongside the manifest. Successful retrieval establishes neither complete coverage nor accuracy of the provider's clock. Current contract terms describe the observed session only. No fills, costs or strategy outcomes are computed.

For the completed synthetic tester work and the remaining historical experiment gates see the [native validation record](NATIVE_TESTER.md).
