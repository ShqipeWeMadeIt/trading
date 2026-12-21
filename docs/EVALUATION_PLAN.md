# Evaluation plan v0.1 — not released for performance testing

**Status:** prospective plan, frozen as a proposal on 2026-12-20, before inspecting any candidate strategy performance. Data review and execution reconciliation are still blocking formal preregistration. The January 2016 engineering smoke test did execute the benchmark; its performance was not used for selecting rules or parameters. Amend this document only for documented, performance-blind data or engineering reasons before the formal freeze. Once the final test is opened, no version change can turn it back into an untouched test.

## Data interval and chronology

Use XAUUSD bid/ask tick data, UTC, with an intended ten-year interval **2016-01-01 to 2026-01-01 (end exclusive)**. The source catalog lists all 120 monthly links but listing is not a data-quality guarantee. Proposed chronological dates:

| Partition | UTC start inclusive | UTC end exclusive | Use |
| --- | --- | --- | --- |
| Development | 2016-01-01 | 2021-01-01 | Engineering, candidate development, walk-forward folds |
| Validation | 2021-01-01 | 2024-01-01 | One fixed shortlist comparison, selection by predetermined rule |
| Final test | 2024-01-01 | 2026-01-01 | One locked candidate; no changes or retuning |

2026 data is outside these splits and is not used to select the dates or parameters. No strategy performance may be calculated on validation/final dates before the respective gates. Coverage and quality analysis may inspect timestamps, archive counts and aggregate quality metrics on every partition, not trading results.

Development folds use the preceding two calendar years for fitting and the following calendar year for evaluation: train 2016–2017 / evaluate 2018; train 2017–2018 / evaluate 2019; train 2018–2019 / evaluate 2020. Do not select a rule from a fold's evaluation observations. Aggregate all fold results before defining a fixed shortlist for validation. Never fit a strategy using later dates. Close positions at partition boundaries with available quotes under an explicitly recorded policy; unresolved positions make that run ineligible for selection until investigated.

## Readiness gates

1. Download permitted archives through the official source; normalize one UTC month per dataset folder. Include the preceding source month where necessary because the provider uses fixed UTC−05:00.
2. Run the coverage audit for the full ten-year interval. Every month must be present, hashes must match and every expected default-session bar must be present or explicitly reviewed. A documented, independent calendar must classify all weekdays (full, closed, partial). Do not label missing days as holidays without evidence. [Preliminary broker holiday notices](CALENDAR_REVIEW.md) corroborate some proposed explanations but do not constitute the required verified calendar. Partial sessions, major gaps and abrupt tick-density changes must be reconciled, including how the engine treats them. In particular, the [quote-density diagnostic](DATA.md#quote-density-and-session-gap-diagnostic) locates the March 2018 discontinuity in the acquired raw archive; it must still be independently reviewed before any performance experiment. Also reconcile the December 2018 spread-distribution change, May 2019 partial-session gap, and reviewed October 2019, 2020 and 2021 exact repeated-block remediation; file integrity does not certify these source characteristics.
3. Independently compare another lawful bid/ask data source (use the [midpoint diagnostic](DATA.md#independent-source-comparison-diagnostic) as a preliminary review, not certification) and actual venue specifications (contract units, tick/lot steps, commissions, financing, margin, time zone and sessions). Reconcile sampled fills against independently calculated or platform results and specify latency and liquidity assumptions. This is a separate manual gate; the audit does not certify it.
4. Commit a performance-blind preregistration: exact dataset hashes, calendar hash, code revision, strategies, bounded parameter grid, all random seeds, cost scenarios, risk/exposure limits, metrics and acceptance thresholds. No formal run until this version is frozen.

## Candidate and comparison policy

Start with the unmodified range breakout as a benchmark, no-trade as a zero-cost zero-exposure control, a simple trend rule, and randomized direction/timing controls with comparable trade frequency/exposure. The initial [comparison signals](SIGNAL_CONTROLS.md) have synthetic integration tests. Confirm independent execution and the exposure-comparison policy before specifying the final grid; the timing control is not inherently frequency- or exposure-matched. No martingale, recovery doubling, or adding leverage to rescue weak returns. Keep size/cash and costs comparable, and account for differences in time exposed. Limit the number of candidate configurations before the formal freeze; log every run, invalid result, rejected configuration and code/data change. Keep the final test inaccessible to the development runner.

Prespecified candidate research criteria (proposed, not investment recommendations): positive net aggregate results in validation, positive net results in at least two of three development evaluation folds, at least 100 closed trades in validation, nonnegative net result under 1.5× observed spread and 2× base slippage and commission, and marked-equity drawdown no greater than 20% under the benchmark's cash-backed assumptions. Require uncertainty assessment with a time-block bootstrap of dated net results (block length, repetitions, seed, multiplicity correction fixed before formal runs). Do not proceed if lower confidence bound is nonpositive, or if coverage/execution gates fail. Thresholds are deliberately restrictive research filters, not guarantees; if no candidate qualifies, preserve the null result.

Select the single qualifying candidate by highest validation net P&L under the equal sizing/cost assumptions; break ties by lower marked-equity drawdown, then lexicographic configuration ID. Freeze the chosen config, revision and input hashes before evaluating final test. Apply the same trade-count, stress, risk and uncertainty requirements to final test once; a failure is reported, not optimized away. No extrapolation to dollars/euros of expected income.

Local reports only: include daily net changes, profit factor if defined, win rate, expectancy, realized/marked P&L, maximum drawdown, exposure, losses, cost stress, confidence bounds and all excluded/incomplete data. Report the no-trade control and all failed candidate results alongside any winner. A passing historical experiment is still not evidence of live profitability; additional independent demo testing remains required. Live trading is out of scope.
