# Trading research

Independent, reproducible quantitative research into gold (XAUUSD) trading strategies. The initial benchmark is a transparent one-window range breakout, not a reconstruction of any vendor's proprietary software. No live trading, broker credentials, account access, or profit promises.

## Quick start (Python 3.11+; no third-party packages)

```powershell
python -m unittest discover -s tests -v
python -m trading_lab data/synthetic_fixture.csv --source synthetic --range-end 07:30 --session-end 08:30
```

The fixture contains invented prices used only to exercise the simulation. Its output is NOT market evidence. To use historical data, supply a normalized UTC OHLC CSV; see [data contract](docs/DATA.md). The CLI prints JSON with input hash, configuration, trades and results. Write reports locally, not to the public repository if they contain restricted data.

## Historical data

The [optional Windows MT5 demo reader and smoke test](docs/MT5_READONLY.md) inspect current contract terms and bounded quote history for execution reconciliation. The offline simulator uses its existing inputs.

The local-only ingestion pipeline normalizes bid/ask tick archives to UTC and produces midpoint bars and a provenance/coverage manifest. See the [acquisition instructions and sample validation](docs/DATA.md). No market data files are committed.

## Track

- [x] Establish research and simulator safety rules.
- [x] Implement and test a deterministic baseline with synthetic fixtures.
- [x] Implement historical XAUUSD acquisition and validation; verify one real training-month archive.
- [x] Audit the 2016–2025 monthly catalog and implement a local multi-year coverage audit.
- [x] Implement restartable, bounded monthly and multi-year acquisition (serial downloads, parallel local normalization) with provenance checks; opt-in hash-bound exact duplicate-block remediation.
- [x] Implement a tested diagnostic for comparing independently acquired midpoint datasets (independent bid/ask reference acquisition pending); corroborate sampled 2023 source gaps using publicly offered Forexite minute archives.
- [x] Implement read-only quote-density, spread and interior-gap diagnostic; flag March 2018 discontinuity for independent review.
- [x] Acquire and verify file integrity of all 120 monthly XAUUSD datasets (2016–2025; local only).
- [ ] Independently reconcile the multi-year dataset, usage terms and calendar, including the systematic 2023 gaps.
- [x] Implement tested bid/ask tick execution, cash-backed quantity mapping, spread stress, slippage and commission.
- [x] Reconcile a published gold spread-cost example and commission arithmetic using a synthetic execution regression.
- [x] Add an opt-in synthetic-tested venue approximation for lot/tick grids, minimum stop distance, fixed entry-margin, stop-out, and explicit dated financing.
- [ ] Reconcile actual demo execution and verify venue-specific historical contract constraints, margin/stop-out and financing.
- [x] Document prospective chronological evaluation partitions and candidate evaluation rules; generate reproducible file identities with a performance-blind partition inventory.
- [x] Implement synthetic-tested trend, no-trade and seeded randomized signal controls ([details](docs/SIGNAL_CONTROLS.md)).
- [ ] Finalize preregistration after data/execution gates, then compare alternative approaches against benchmarks.
- [ ] Validate an independently implemented MQL5 EA in Strategy Tester and a demo account.

See the [prospective evaluation plan](docs/EVALUATION_PLAN.md), [research protocol](docs/RESEARCH_PROTOCOL.md), [vendor public-claims notes](research/oneggbot-public-claims.md), [data contract](docs/DATA.md) and [agent rules](AGENTS.md). 

## Tick execution

A separate streaming tick simulator retains the same transparent benchmark signals while executing on bid/ask quotes. See [execution model and reproducible commands](docs/TICK_EXECUTION.md). No live integration or verified profitability.

## Current limitations

The original OHLC simulator is deliberately simplified: 15-minute midpoint OHLC, fixed cost estimates, no tick-level execution, no leverage/margin modeling, no overnight financing, one trade per complete UTC window. Incomplete sessions are excluded retrospectively; this may bias a historical sample. Entirely absent dates are not counted. Drawdown uses sampled equity and is not true tick-level drawdown. Intrabar exit time is recorded as the bar open timestamp, not an exact execution time. Parameters are illustrative, not recommendations. The separate tick benchmark improves execution fidelity but lacks venue-specific margin, financing and execution reconciliation. No real-world profitability has been established.

See the [Strategy Tester v0.1 synthetic replay](docs/TESTER_EA.md) for compilation, execution and trace comparison.

The [first development benchmark draft](docs/DEVELOPMENT_PREREGISTRATION.md) records the remaining data and execution gates, fixed fold protocol and conditional run commands.
