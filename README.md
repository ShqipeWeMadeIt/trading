# Trading research

Independent, reproducible quantitative research into gold (XAUUSD) trading strategies. The initial benchmark is a transparent one-window range breakout, not a reconstruction of any vendor's proprietary software. No live trading, broker credentials, account access, or profit promises.

## Quick start (Python 3.11+; no third-party packages)

```powershell
python -m unittest discover -s tests -v
python -m trading_lab data/synthetic_fixture.csv --source synthetic --range-end 07:30 --session-end 08:30
```

The fixture contains invented prices used only to exercise the simulation. Its output is NOT market evidence. To use historical data, supply a normalized UTC OHLC CSV; see [data contract](docs/DATA.md). The CLI prints JSON with input hash, configuration, trades and results. Write reports locally, not to the public repository if they contain restricted data.

## Track

- [x] Establish research and simulator safety rules.
- [x] Implement and test a deterministic baseline with synthetic fixtures.
- [ ] Acquire authorized historical XAUUSD data and document provenance.
- [ ] Model bid/ask tick execution, broker contract units, spreads, commissions, margin and financing.
- [ ] Define preregistered walk-forward splits and compare alternative approaches against benchmarks.
- [ ] Validate an independently implemented MQL5 EA in Strategy Tester and a demo account.

See the [research protocol](docs/RESEARCH_PROTOCOL.md), [vendor public-claims notes](research/oneggbot-public-claims.md), [data contract](docs/DATA.md) and [agent rules](AGENTS.md). 

## Current limitations

The simulator is deliberately simplified: 15-minute midpoint OHLC, fixed cost estimates, no tick-level execution, no leverage/margin modeling, no overnight financing, one trade per complete UTC window. Incomplete sessions are excluded retrospectively; this may bias a historical sample. Entirely absent dates are not counted. Drawdown uses sampled equity and is not true tick-level drawdown. Intrabar exit time is recorded as the bar open timestamp, not an exact execution time. Parameters are illustrative, not recommendations. No real-world profitability has been established.
