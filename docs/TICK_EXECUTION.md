# Tick execution benchmark

This is a research simulator, not a brokerage integration or a reconstruction of a commercial EA. Defaults are illustrative, not broker specifications or trading recommendations. Use only a development dataset for engineering tests.

## Reproduce the January pilot locally

After normalizing the archive using [DATA.md](DATA.md), run (PowerShell):

```powershell
New-Item -ItemType Directory -Force reports
python -m trading_lab.tick_execution data/normalized/xauusd-2016-01/ticks.csv.gz --source "HistData XAUUSD January 2016" --revision "$(git rev-parse HEAD)" > reports/tick-smoke-2016-01.json
```

The pilot smoke test processed all 1,936,187 ticks, matched the normalized input hash against the ingestion manifest, and checked trade-report arithmetic. This is not a performance result. The report contains quote-derived trades: keep it in the ignored reports directory. Record the actual revision and source, not a placeholder, for formal experiments. CLI accepts plain CSV or gzip CSV.

## Signals and execution

- One range-breakout attempt per UTC weekday, using observed midpoints. The range is formed from 15-minute buckets between 07:00 and 08:00 UTC by default. A confirmed breakout uses the last midpoint of a completed post-range bar, only when the first tick of the following bucket arrives. No entry at or after 15:00 UTC.
- Require all earlier session buckets to have appeared before considering entry. This is a causal bar-presence rule, not a guarantee of complete ticks; no future information is used to delete a trade. After entry, trade remains exposed over a gap.
- Long market entries pay ask plus adverse slippage; short market entries receive bid minus adverse slippage. Stop exits trigger on executable bid (long) or ask (short); fill at the current quote with adverse slippage, so stops can gap. Target limits fill at the specified target without assuming positive gap improvement. An already-crossed stop can execute on the entry quote. At cutoff, close by market order at the first available quote, potentially on a later date. A missing terminal exit quote leaves an explicitly marked open position rather than inventing a fill.
- Spread is already included in executable bid/ask; never charge it twice. A configurable spread multiplier widens the spread symmetrically around the original midpoint. Market slippage is an adverse price-unit adjustment. Commission is per lot per side, booked on entry and exit.
- Quantity = lots × units per lot. Default quantity is one illustrative price unit (0.01 lots × 100 units/lot); P&L is in quote-currency units. Require quote-currency cash at least equal to entry notional plus both commissions before entry, for either side. This is a cash-backing research rule, not a broker margin model. It does not cap short losses, guarantee solvency, or reproduce actual contract rules.

The programmatic engine accepts the original [comparison signals](SIGNAL_CONTROLS.md). Default CLI behavior remains the range breakout. Reports include signal rule, seed, attempt count and elapsed observed position exposure. Candidate controls have synthetic tests only.

## Risk reporting and outstanding work

Report includes fills, net realized P&L, marked equity (hypothetical market liquidation including slippage and exit fee), maximum marked-equity and closed-balance drawdown, rejected cash-backed entries, pre-entry gaps, and unresolved positions. Cash reflects entry fees even on unresolved trades. Marked drawdown is limited to observed quotes; there may be unobserved, more adverse prices. Gaps over 60 seconds include market closures, and entirely absent dates are assessed separately by the ingestion manifest.

No actual leverage/margin/stop-out, financing, broker lot-step constraints, tick-size rounding, trading-calendar reconciliation, partial fills, market depth, order latency, or independent execution reconciliation. Static slippage and limit fill assumptions are approximations, not measured broker execution distributions. Delayed exits may cross daily funding boundaries but financing is not charged. Before evaluating strategies, establish multi-year coverage and independent source comparisons, model venue-specific economics and freeze evaluation splits/metrics. Test stressed-cost scenarios separately. Do not select parameters using held-out results.

## Published cost-arithmetic checkpoint (2026-12-21)

For an illustrative venue comparison only (not selection of a broker/account or a claim that the historical feed matches that venue), [IC Markets EU's commodity KID](https://cdn.icmarkets.eu/uploads/EU/KIID_ON_COMMODITIES.pdf) gives a gold spread-cost example with 5 lots, 100 underlying units per lot and a 0.09 USD price-unit spread, implying 45 USD on an unchanged quote. The [EU trading-cost page](https://www.icmarkets.eu/en/trading-pricing/trading-costs) separately lists a USD Raw Spread MetaTrader commission of 3.50 USD per lot per side for precious metals and forex. Under these assumptions the round-trip commission for the same synthetic 5-lot example is 35 USD; combined unchanged-quote spread and commission are 80 USD before slippage/financing. A synthetic simulator regression reconciles all three arithmetic values without double-charging spread. The large test balance is invented to satisfy the simulator's full-notional cash-backing rule, not a proposed account balance or order size. The simulator defaults are unchanged.

These are current published examples, not evidence of historical 2016–2025 broker fees, actual tick size/lot step, prices available for size, demo execution, or margin behavior. Do not mix specifications across legal entities/account types; the separate global/IC commodity specification sheet is not an authoritative EU account configuration. Before any formal evaluation, capture the intended demo symbol properties using the [MQL5 symbol property reference](https://www.mql5.com/en/docs/constants/environment_state/marketinfoconstants): contract size, volume min/max/step, tick size/value, currency and stop distances, calculation mode and session schedule; confirm actual commission, margin/stop-out terms, rollover mode/rates and applicable time zone. Published cost arithmetic is reconciled, but independent platform fill reconciliation has not occurred. Retain the data/strategy gates.
