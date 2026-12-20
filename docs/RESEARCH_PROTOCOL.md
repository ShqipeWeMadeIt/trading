# Research protocol

## Question and hypotheses

Can an independently implemented gold breakout strategy show a persistent, net-of-costs advantage over simple baselines? H0: observed profits are consistent with chance, selection or execution assumptions. H1: positive risk-adjusted and net performance persists out of sample. Neither has been established.

See [prospective evaluation plan v0.1](EVALUATION_PLAN.md) for target dates, readiness gates and safeguards. Formal preregistration remains blocked by coverage and execution reconciliation.

## Baselines and experimental stages

1. Start with one UTC range, one trade per complete session, next-bar open after a confirmed close beyond the range, fixed stop/target distance and explicit round-trip cost. The default 07:00–08:00 range, 15:00 session cutoff, distances and costs are arbitrary illustrative settings, not inferred vendor parameters. Use no recovery doubling or leveraged execution.
2. Validate simulator against independently computed cases, then reconcile fills with tick-based bid/ask data. Measure differences; add contract unit mapping, variable spread, gaps, realistic slippage, commissions, margin/stop-out, financing, calendar and timezone handling before any demo EA is considered.
3. Compare no-trade, simple trend/breakout, randomized same-frequency/holding-period signals and other prespecified baselines with equal costs and exposure. Include recovery logic only as a separate experiment, limited exposure; evaluate whether it adds value or simply raises tail risk.
4. Split data chronologically into development, validation and untouched final test. Decide date boundaries after verifying available coverage and before inspecting strategy performance. Use rolling walk-forward folds and preregister the configuration grid, metrics and acceptance thresholds. Do not use the test set for retuning. Record all tried variants, including failures, and assess multiple testing/overfitting.
5. Stress-test higher spreads/slippage, price gaps, execution delays, missing sessions, volatility regime changes and parameter perturbations. Review gross and net results, trade count, profit factor, win rate, expectancy, tail losses, equity drawdown, exposure and concentration by market regime. Assess uncertainty with time-block resampling where applicable; no guarantee.
6. Only after independent review and data validation, build an MT5 EA and test in Strategy Tester using actual tick data, then forward-test in a demo environment. Real-money trading is outside project scope.

## Reproducibility and known weaknesses

Every experiment records Git revision, source and file hashes, data interval, price type, UTC conversion, configuration, cost assumptions, results and exclusions. OHLC cannot resolve the sequence of prices inside a bar; this baseline chooses stop first if both stop and target touch. It uses next-bar open rather than same-bar fills, charges a constant spread/slippage and fees, and caps target gap fills. Drawdown estimates include adverse sampled prices but are not exact intrabar equity drawdown. Retrospective exclusion of incomplete days can select cleaner sessions and bias performance. Treat that explicitly as a limitation, not a production feature. One real training-month archive has been structurally validated and used for a tick-engine engineering smoke test; no preregistered historical performance evaluation or parameter selection has been performed. See [tick execution](TICK_EXECUTION.md) for updated assumptions. Do not use annualized or extrapolated returns from synthetic data.

Reference for MT5 testing: https://www.metatrader5.com/en/terminal/help/algotrading/testing and forward optimization: https://www.metatrader5.com/en/terminal/help/algotrading/strategy_optimization
